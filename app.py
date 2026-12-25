from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit_option_menu import option_menu

import db
from report import build_pdf

try:
    from streamlit_extras.metric_cards import style_metric_cards
except Exception:  # streamlit-extras 為選用套件
    style_metric_cards = None

# ───────────────────────── 1. 頁面基本設定 ─────────────────────────
st.set_page_config(
    page_title="心血管與代謝健康風險評估系統",
    page_icon="🫀",
    layout="wide",
)

# ───────────────────────── 2. 全域樣式 (參考 Apple Health / MDCalc / 國健署健康99 的卡片式設計) ─────────────────────────
st.markdown(
    """
<style>
.block-container {padding-top: 1.5rem; max-width: 1200px;}
.hero {
    background: linear-gradient(135deg, #0ea5e9 0%, #6366f1 55%, #a855f7 100%);
    border-radius: 20px; padding: 28px 34px; color: #fff; margin-bottom: 18px;
    box-shadow: 0 10px 30px rgba(99,102,241,.25);
}
.hero h1 {margin: 0; font-size: 2rem; color: #fff;}
.hero p {margin: 6px 0 0 0; opacity: .92; font-size: 1.02rem;}
.card {
    background: rgba(127,127,127,.08); border: 1px solid rgba(127,127,127,.18);
    border-radius: 16px; padding: 16px 18px; margin-bottom: 12px;
}
.card h4 {margin: 0 0 4px 0; font-size: .95rem; opacity: .75; font-weight: 500;}
.card .big {font-size: 1.7rem; font-weight: 700; line-height: 1.25;}
.badge {
    display: inline-block; padding: 2px 12px; border-radius: 999px;
    font-size: .8rem; font-weight: 600; color: #fff; margin-left: 6px;
}
.ok {background: #10b981;} .warn {background: #f59e0b;} .bad {background: #ef4444;} .info {background: #3b82f6;}
.bar-wrap {background: rgba(127,127,127,.2); border-radius: 999px; height: 10px; overflow: hidden; margin-top: 8px;}
.bar {height: 10px; border-radius: 999px;}
.score-ring {text-align: center; padding: 10px 0;}
.score-ring .num {font-size: 3.2rem; font-weight: 800; line-height: 1;}
.footer-note {font-size: .8rem; opacity: .65; text-align: center; margin-top: 24px;}
[data-testid="stMetricValue"] {font-size: 1.7rem; white-space: normal; overflow: visible; text-overflow: clip;}

/* ── 手機版 / 小螢幕優化 ── */
@media (max-width: 768px) {
    .block-container {padding: 1rem .8rem 3rem .8rem;}
    .hero {padding: 18px 18px; border-radius: 16px;}
    .hero h1 {font-size: 1.35rem; line-height: 1.3;}
    .hero p {font-size: .88rem;}
    .card {padding: 12px 14px;}
    .card .big {font-size: 1.35rem;}
    .score-ring .num {font-size: 2.6rem;}
    [data-testid="stMetricValue"] {font-size: 1.4rem;}
    [data-testid="stHorizontalBlock"] {gap: .5rem;}
}
@media (max-width: 480px) {
    .hero h1 {font-size: 1.15rem;}
    .badge {font-size: .72rem; padding: 2px 8px;}
}
</style>
""",
    unsafe_allow_html=True,
)

# ───────────────────────── 3. 工具函式 ─────────────────────────
def badge(text: str, level: str) -> str:
    return f'<span class="badge {level}">{text}</span>'


def card(title: str, value: str, sub: str = "", level: str = "", pct: float | None = None) -> str:
    color = {"ok": "#10b981", "warn": "#f59e0b", "bad": "#ef4444", "info": "#3b82f6"}.get(level, "#6366f1")
    bar = ""
    if pct is not None:
        bar = f'<div class="bar-wrap"><div class="bar" style="width:{max(2, min(100, pct))}%;background:{color}"></div></div>'
    tag = badge(sub, level) if sub and level else (f"<small>{sub}</small>" if sub else "")
    return f'<div class="card"><h4>{title}</h4><div class="big">{value} {tag}</div>{bar}</div>'


def classify_bmi(bmi: float):
    """衛福部國健署成人 BMI 標準"""
    if bmi < 18.5:
        return "體重過輕", "info"
    if bmi < 24:
        return "健康體位", "ok"
    if bmi < 27:
        return "過重", "warn"
    if bmi < 30:
        return "輕度肥胖", "bad"
    if bmi < 35:
        return "中度肥胖", "bad"
    return "重度肥胖", "bad"


def classify_bp(sbp: float, dbp: float):
    if sbp >= 140 or dbp >= 90:
        return "高血壓 (第2期)", "bad"
    if sbp >= 130 or dbp >= 80:
        return "高血壓前期/第1期", "warn"
    if sbp >= 120:
        return "血壓偏高", "info"
    return "理想血壓", "ok"


def classify_fpg(fpg: float):
    if fpg >= 126:
        return "糖尿病範圍", "bad"
    if fpg >= 100:
        return "糖尿病前期", "warn"
    return "正常", "ok"


# ───────────────────────── 4. 側邊欄：帳號與輸入 ─────────────────────────
@st.cache_resource
def _init_db() -> bool:
    db.init_db()
    return True


_init_db()
st.session_state.setdefault("user", None)
st.session_state.setdefault("history", [])
st.session_state.setdefault("login_fails", 0)

with st.sidebar:
    user = st.session_state.user
    use_cloud = db.is_supabase()
    id_label = "Email" if use_cloud else "帳號"
    if user:
        st.success(f"👋 {user['name']}（已登入）")
        if use_cloud:
            st.caption("☁️ 已連線至 Supabase 雲端資料庫")
        if st.button("登出", width="stretch"):
            st.session_state.user = None
            st.rerun()
    else:
        with st.expander("🔐 登入 / 註冊（長期保存紀錄）"):
            tab_in, tab_up = st.tabs(["登入", "註冊"])
            with tab_in:
                with st.form("login_form"):
                    lu = st.text_input(id_label)
                    lp = st.text_input("密碼", type="password")
                    if st.form_submit_button("登入", width="stretch"):
                        if st.session_state.login_fails >= 5:
                            st.error("嘗試次數過多，請重新整理頁面後再試。")
                        else:
                            auth_user = db.authenticate(lu, lp)
                            if auth_user:
                                st.session_state.user = auth_user
                                st.session_state.login_fails = 0
                                st.rerun()
                            st.session_state.login_fails += 1
                            st.error(f"{id_label}或密碼錯誤（若剛註冊，請確認已完成信箱驗證）" if use_cloud else "帳號或密碼錯誤")
            with tab_up:
                with st.form("register_form"):
                    ru = st.text_input(f"設定{id_label}")
                    rp = st.text_input("設定密碼（至少 8 字元）", type="password")
                    if st.form_submit_button("註冊", width="stretch"):
                        ok, msg = db.register(ru, rp)
                        (st.success if ok else st.error)(msg)
        st.caption("目前為訪客模式：紀錄僅暫存於本次瀏覽。")

    st.markdown("## 🫀 健康資料輸入")
    with st.expander("👤 基本資料", expanded=True):
        gender = st.selectbox("性別", ["男性", "女性"])
        age = st.number_input("年齡 (歲)", min_value=18, max_value=100, value=45)
        height = st.number_input("身高 (cm)", min_value=100.0, max_value=220.0, value=170.0)
        weight = st.number_input("體重 (kg)", min_value=30.0, max_value=200.0, value=70.0)
        waist = st.number_input("腰圍 (cm)", min_value=40.0, max_value=150.0, value=82.0)
        activity = st.select_slider(
            "活動量",
            options=["久坐", "輕度活動", "中度活動", "高度活動", "極高活動"],
            value="輕度活動",
        )
    with st.expander("🩸 生理與檢驗數值", expanded=True):
        sbp = st.number_input("收縮壓 SBP (mmHg)", min_value=80, max_value=220, value=125)
        dbp = st.number_input("舒張壓 DBP (mmHg)", min_value=40, max_value=140, value=82)
        fpg = st.number_input("空腹血糖 FPG (mg/dL)", min_value=50, max_value=300, value=95)
        tg = st.number_input("三酸甘油脂 TG (mg/dL)", min_value=30, max_value=800, value=130)
        hdl = st.number_input("高密度脂蛋白 HDL-C (mg/dL)", min_value=10, max_value=120, value=48)
    st.caption("💡 調整數值後，右側結果會即時更新")

# ───────────────────────── 5. 核心計算 ─────────────────────────
height_m = height / 100.0
bmi = weight / (height_m**2)
bmi_label, bmi_level = classify_bmi(bmi)
map_val = dbp + (sbp - dbp) / 3.0
pulse_pressure = sbp - dbp
whtr = waist / height  # 腰圍身高比，<0.5 為佳
ideal_low, ideal_high = 18.5 * height_m**2, 24 * height_m**2

# BMR (Mifflin-St Jeor) 與 TDEE
bmr = 10 * weight + 6.25 * height - 5 * age + (5 if gender == "男性" else -161)
activity_factor = {"久坐": 1.2, "輕度活動": 1.375, "中度活動": 1.55, "高度活動": 1.725, "極高活動": 1.9}[activity]
tdee = bmr * activity_factor

# 代謝症候群 (國健署標準)
waist_thr = 90 if gender == "男性" else 80
hdl_thr = 40 if gender == "男性" else 50
indicators = [
    {"name": "腰圍", "value": waist, "unit": "cm", "rule": f"≥ {waist_thr}", "bad": waist >= waist_thr, "ratio": waist / waist_thr, "label": "腹部肥胖"},
    {"name": "血壓", "value": f"{sbp}/{dbp}", "unit": "mmHg", "rule": "≥ 130 或 ≥ 85", "bad": sbp >= 130 or dbp >= 85, "ratio": max(sbp / 130, dbp / 85), "label": "血壓偏高"},
    {"name": "空腹血糖", "value": fpg, "unit": "mg/dL", "rule": "≥ 100", "bad": fpg >= 100, "ratio": fpg / 100, "label": "空腹血糖偏高"},
    {"name": "三酸甘油脂", "value": tg, "unit": "mg/dL", "rule": "≥ 150", "bad": tg >= 150, "ratio": tg / 150, "label": "三酸甘油脂偏高"},
    {"name": "HDL-C", "value": hdl, "unit": "mg/dL", "rule": f"< {hdl_thr}", "bad": hdl < hdl_thr, "ratio": hdl_thr / hdl, "label": "HDL-C 偏低"},
]
criteria = [i["label"] for i in indicators if i["bad"]]
criteria_count = len(criteria)

if criteria_count >= 3:
    ms_text, ms_level = "符合代謝症候群", "bad"
elif criteria_count >= 1:
    ms_text, ms_level = "代謝症候群高風險群", "warn"
else:
    ms_text, ms_level = "正常範圍", "ok"

# 綜合健康分數 (簡易加權，僅供參考)
score = 100
score -= 8 * criteria_count
score -= {"ok": 0, "info": 6, "warn": 8, "bad": 14}[bmi_level]
score -= 6 if whtr >= 0.5 else 0
score -= {"ok": 0, "info": 3, "warn": 6, "bad": 10}[classify_bp(sbp, dbp)[1]]
score = max(0, min(100, score))
score_level = "ok" if score >= 80 else "warn" if score >= 60 else "bad"
score_color = {"ok": "#10b981", "warn": "#f59e0b", "bad": "#ef4444"}[score_level]

# ───────────────────────── 5b. 個人化建議（頁面與 PDF 共用） ─────────────────────────
tips = []
if bmi >= 24:
    tips.append(("⚖️ 體重管理", f"BMI {bmi:.1f}（{bmi_label}），建議目標體重 {ideal_low:.0f}~{ideal_high:.0f} kg，每週減 0.25~0.5 kg 為宜。"))
elif bmi < 18.5:
    tips.append(("⚖️ 體重管理", "體重過輕，建議增加優質蛋白質與總熱量攝取，並搭配阻力訓練。"))
if whtr >= 0.5:
    tips.append(("📏 腰圍管理", f"腰圍身高比 {whtr:.2f} 偏高，建議減少精緻澱粉與含糖飲料，增加核心與有氧運動。"))
if sbp >= 130 or dbp >= 85:
    tips.append(("🩺 血壓", "採 DASH 飲食、減少鈉攝取（每日 < 2,300 mg），並於家中定期量測血壓。"))
if fpg >= 100:
    tips.append(("🍚 血糖", "控制精緻糖與澱粉攝取量，餐後散步 10~15 分鐘；建議每半年追蹤糖化血色素 (HbA1c)。"))
if tg >= 150:
    tips.append(("🧈 三酸甘油脂", "減少酒精、含糖飲料與油炸食物，增加 omega-3 魚類攝取。"))
if hdl < hdl_thr:
    tips.append(("🏃 HDL-C", "每週至少 150 分鐘中等強度有氧運動，並戒菸、選擇不飽和脂肪。"))

_strip = lambda s: s.split(" ", 1)[-1]  # PDF 字型不含 emoji，去掉標題前的圖示
pdf_bytes = build_pdf(
    {
        "score": score,
        "ms_text": ms_text,
        "basic": [
            ("性別 / 年齡", f"{gender} / {age} 歲"),
            ("身高 / 體重", f"{height:.1f} cm / {weight:.1f} kg"),
            ("腰圍", f"{waist:.1f} cm"),
            ("活動量", activity),
        ],
        "summary": [
            ("BMI", f"{bmi:.1f}（{bmi_label}）"),
            ("血壓分級", f"{sbp}/{dbp} mmHg（{classify_bp(sbp, dbp)[0]}）"),
            ("空腹血糖", f"{fpg} mg/dL（{classify_fpg(fpg)[0]}）"),
            ("平均動脈壓 MAP", f"{map_val:.1f} mmHg"),
            ("腰圍身高比", f"{whtr:.2f}（理想 < 0.50）"),
            ("建議體重範圍", f"{ideal_low:.1f} ~ {ideal_high:.1f} kg"),
            ("基礎代謝率 BMR", f"{bmr:,.0f} kcal"),
            ("每日總消耗 TDEE", f"{tdee:,.0f} kcal"),
        ],
        "indicators": indicators,
        "tips": [(_strip(t), b) for t, b in tips],
    }
)
with st.sidebar:
    st.download_button(
        "📄 下載健康報告 (PDF)",
        pdf_bytes,
        file_name=f"health_report_{datetime.now():%Y%m%d}.pdf",
        mime="application/pdf",
        width="stretch",
    )

# ───────────────────────── 6. Hero + 導覽列 ─────────────────────────
st.markdown(
    """
<div class="hero">
  <h1>🫀 心血管與代謝健康風險評估系統</h1>
  <p>輸入基本生理參數與生化檢驗數值，即時換算代謝指標、評估風險並取得個人化建議。</p>
</div>
""",
    unsafe_allow_html=True,
)

page = option_menu(
    menu_title=None,
    options=["總覽", "代謝症候群", "熱量與體重", "健康建議", "歷史紀錄"],
    icons=["speedometer2", "heart-pulse", "fire", "lightbulb", "clock-history"],
    orientation="horizontal",
    styles={
        "container": {"padding": "4px", "border-radius": "14px", "background-color": "rgba(127,127,127,.10)"},
        "icon": {"font-size": "14px"},
        "nav-link": {"font-size": "14px", "border-radius": "10px", "margin": "0 2px", "padding": "8px 10px", "white-space": "nowrap"},
        "nav-link-selected": {"background": "linear-gradient(135deg,#0ea5e9,#6366f1)", "color": "white"},
    },
)

# ───────────────────────── 7. 各分頁 ─────────────────────────
if page == "總覽":
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("BMI", f"{bmi:.1f}", bmi_label, delta_color="off")
    c2.metric("平均動脈壓 MAP", f"{map_val:.1f} mmHg")
    c3.metric("腰圍身高比", f"{whtr:.2f}", "理想 < 0.50", delta_color="off")
    c4.metric("異常代謝項目", f"{criteria_count} / 5 項")
    if style_metric_cards:
        style_metric_cards(
            background_color="rgba(127,127,127,0.08)",
            border_color="rgba(127,127,127,0.18)",
            border_left_color="#6366f1",
            border_radius_px=14,
            box_shadow=False,
        )

    left, right = st.columns([1, 1.2])
    with left:
        st.markdown(
            f"""
<div class="card score-ring">
  <h4>綜合健康分數</h4>
  <div class="num" style="color:{score_color}">{score}</div>
  <div>/ 100 {badge(ms_text, ms_level)}</div>
  <div class="bar-wrap"><div class="bar" style="width:{score}%;background:{score_color}"></div></div>
</div>""",
            unsafe_allow_html=True,
        )
        bp_label, bp_level = classify_bp(sbp, dbp)
        fpg_label, fpg_level = classify_fpg(fpg)
        st.markdown(card("血壓分級", f"{sbp}/{dbp}", bp_label, bp_level, pct=sbp / 2), unsafe_allow_html=True)
        st.markdown(card("空腹血糖", f"{fpg} mg/dL", fpg_label, fpg_level, pct=fpg / 2.0), unsafe_allow_html=True)
    with right:
        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=round(bmi, 1),
                title={"text": f"BMI 指標儀表 · {bmi_label}"},
                gauge={
                    "axis": {"range": [10, 40]},
                    "bar": {"color": "#1e293b", "thickness": 0.25},
                    "steps": [
                        {"range": [10, 18.5], "color": "#93c5fd"},
                        {"range": [18.5, 24], "color": "#6ee7b7"},
                        {"range": [24, 27], "color": "#fde68a"},
                        {"range": [27, 40], "color": "#fca5a5"},
                    ],
                    "threshold": {"line": {"color": "red", "width": 4}, "thickness": 0.75, "value": bmi},
                },
            )
        )
        fig.update_layout(height=300, margin=dict(l=20, r=20, t=60, b=10), paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch")
        st.markdown(
            card(
                "建議健康體重範圍",
                f"{ideal_low:.1f} ~ {ideal_high:.1f} kg",
                "目前在範圍內" if ideal_low <= weight <= ideal_high else (f"需減 {weight - ideal_high:.1f} kg" if weight > ideal_high else f"需增 {ideal_low - weight:.1f} kg"),
                "ok" if ideal_low <= weight <= ideal_high else "warn",
            ),
            unsafe_allow_html=True,
        )

elif page == "代謝症候群":
    st.subheader("📊 代謝症候群五大指標")
    st.caption("依衛福部國健署標準：符合 3 項（含）以上即診斷為代謝症候群。")

    left, right = st.columns([1.1, 1])
    with left:
        for ind in indicators:
            level = "bad" if ind["bad"] else "ok"
            st.markdown(
                card(
                    f'{ind["name"]}（異常標準 {ind["rule"]} {ind["unit"]}）',
                    f'{ind["value"]} {ind["unit"]}',
                    "異常" if ind["bad"] else "正常",
                    level,
                    pct=min(ind["ratio"], 1.5) / 1.5 * 100,
                ),
                unsafe_allow_html=True,
            )
    with right:
        cats = [i["name"] for i in indicators]
        ratios = [min(round(i["ratio"], 2), 1.6) for i in indicators]
        radar = go.Figure()
        radar.add_trace(go.Scatterpolar(r=[1] * 5 + [1], theta=cats + cats[:1], name="異常門檻", line=dict(color="#ef4444", dash="dash")))
        radar.add_trace(go.Scatterpolar(r=ratios + ratios[:1], theta=cats + cats[:1], fill="toself", name="您的數值", line=dict(color="#6366f1")))
        radar.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 1.6])),
            height=420,
            margin=dict(l=40, r=40, t=30, b=30),
            paper_bgcolor="rgba(0,0,0,0)",
            legend=dict(orientation="h", y=-0.1),
        )
        st.plotly_chart(radar, width="stretch")
        st.caption("雷達圖數值 = 您的數值 ÷ 異常門檻；超過紅色虛線即為異常。")

    if criteria_count >= 3:
        st.error(f"⚠️ **符合代謝症候群標準**（共 {criteria_count} 項異常）")
    elif criteria_count >= 1:
        st.warning(f"⚠️ **代謝症候群高風險群**（{criteria_count} 項異常，需定期追蹤）")
    else:
        st.success("✅ **正常範圍**（未發現顯著代謝異常指標）")
    if criteria:
        st.markdown("**檢出異常項目：** " + "、".join(criteria))

elif page == "熱量與體重":
    st.subheader("🔥 熱量需求與體重管理")
    c1, c2, c3 = st.columns(3)
    c1.markdown(card("基礎代謝率 BMR", f"{bmr:,.0f} kcal", "Mifflin-St Jeor", "info"), unsafe_allow_html=True)
    c2.markdown(card("每日總消耗 TDEE", f"{tdee:,.0f} kcal", activity, "info"), unsafe_allow_html=True)
    c3.markdown(card("理想體重 (BMI 22)", f"{22 * height_m**2:.1f} kg", f"{ideal_low:.0f}~{ideal_high:.0f} kg", "ok"), unsafe_allow_html=True)

    st.markdown("#### 🎯 目標設定")
    goal = st.radio("您的目標", ["減脂", "維持", "增肌"], horizontal=True, index=1)
    adj = {"減脂": -500, "維持": 0, "增肌": 300}[goal]
    target = max(tdee + adj, bmr)  # 攝取量不低於 BMR
    weekly = adj * 7 / 7700
    protein = weight * (1.6 if goal != "維持" else 1.2)
    fat_kcal = target * 0.25
    carb_kcal = target - protein * 4 - fat_kcal

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("建議每日攝取", f"{target:,.0f} kcal")
    m2.metric("蛋白質", f"{protein:.0f} g")
    m3.metric("脂肪", f"{fat_kcal / 9:.0f} g")
    m4.metric("碳水化合物", f"{max(carb_kcal, 0) / 4:.0f} g")
    if adj:
        st.info(f"預估每週體重變化約 **{weekly:+.2f} kg**（以每 7,700 kcal ≈ 1 kg 估算）。")

    pie = go.Figure(
        go.Pie(
            labels=["蛋白質", "脂肪", "碳水化合物"],
            values=[protein * 4, fat_kcal, max(carb_kcal, 0)],
            hole=0.55,
            marker=dict(colors=["#6366f1", "#f59e0b", "#10b981"]),
        )
    )
    pie.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10), paper_bgcolor="rgba(0,0,0,0)", title="三大營養素熱量比例")
    st.plotly_chart(pie, width="stretch")

elif page == "健康建議":
    st.subheader("💡 個人化建議")
    if not tips:
        st.success("🎉 各項指標良好！持續維持規律作息、均衡飲食與每週至少 150 分鐘運動，每半年至一年定期檢查。")
    for title, body in tips:
        st.markdown(f'<div class="card"><h4>{title}</h4><div>{body}</div></div>', unsafe_allow_html=True)

    if criteria_count >= 3:
        st.info("📌 建議諮詢家醫科或新陳代謝科醫師，安排進一步心血管檢查，並啟動低升糖飲食與規律有氧運動。")
    elif criteria_count >= 1:
        st.info("📌 建議每半年至一年定期複檢生理數據，並調整生活型態。")

    st.markdown("#### 🏃 每週運動處方（參考 WHO 建議）")
    plan = pd.DataFrame(
        {
            "星期": ["一", "二", "三", "四", "五", "六", "日"],
            "活動": ["快走 30 分", "肌力訓練 30 分", "休息/伸展", "慢跑或單車 30 分", "肌力訓練 30 分", "戶外健行 60 分", "休息"],
        }
    )
    st.dataframe(plan, hide_index=True, width="stretch")

else:  # 歷史紀錄
    st.subheader("🗂️ 歷史紀錄")
    user = st.session_state.user
    if user:
        st.caption(f"已登入為 **{user['name']}**：紀錄會永久儲存在資料庫，下次登入仍可查看。")
    else:
        st.caption("訪客模式：紀錄僅暫存於本次瀏覽。登入（側邊欄）後即可永久保存。")

    if st.button("💾 儲存目前紀錄", type="primary"):
        rec = {
            "weight": weight, "bmi": round(bmi, 1), "waist": waist, "sbp": sbp, "dbp": dbp,
            "fpg": fpg, "tg": tg, "hdl": hdl, "abnormal": criteria_count, "score": score,
        }
        if user:
            db.add_record(user, rec)
        else:
            labels = dict(db.RECORD_COLUMNS)
            st.session_state.history.append(
                {"時間": datetime.now().strftime("%Y-%m-%d %H:%M"), **{labels[k]: v for k, v in rec.items()}}
            )
        st.success("已儲存！")

    records = db.list_records(user) if user else st.session_state.history
    if records:
        df = pd.DataFrame(records)
        st.dataframe(df, hide_index=True, width="stretch")
        metric = st.selectbox("查看趨勢", [c for c in df.columns if c != "時間"], index=1)
        line = go.Figure(go.Scatter(x=df["時間"], y=df[metric], mode="lines+markers", line=dict(color="#6366f1", width=3)))
        line.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10), paper_bgcolor="rgba(0,0,0,0)", title=f"{metric} 趨勢")
        st.plotly_chart(line, width="stretch")
        d1, d2 = st.columns(2)
        d1.download_button("⬇️ 下載 CSV", df.to_csv(index=False).encode("utf-8-sig"), "health_history.csv", "text/csv")
        if d2.button("🗑️ 清除紀錄"):
            if user:
                db.clear_records(user)
            else:
                st.session_state.history = []
            st.rerun()
    else:
        st.info("目前尚無紀錄。")

st.markdown(
    '<div class="footer-note">⚠️ 本工具僅供健康參考，不能取代專業醫療診斷。如有不適請諮詢醫師。</div>',
    unsafe_allow_html=True,
)
