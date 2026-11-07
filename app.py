import streamlit as st
import plotly.graph_objects as go

# 1. 頁面基本設定
st.set_page_config(
    page_title="心血管與代謝健康風險評估系統",
    page_icon="🩺",
    layout="wide"
)

st.title("🩺 臨床健康指標與代謝風險評估計算機")
st.caption("透過輸入基本生理參數與生化檢驗數值，即時換算代謝指標並評估心血管風險等級。")

# 2. 側邊欄：使用者參數輸入
st.sidebar.header("📋 生理與檢驗數值輸入")

gender = st.sidebar.selectbox("性別", ["男性", "女性"])
age = st.sidebar.number_input("年齡 (歲)", min_value=18, max_value=100, value=45)
height = st.sidebar.number_input("身高 (cm)", min_value=100.0, max_value=220.0, value=170.0)
weight = st.sidebar.number_input("體重 (kg)", min_value=30.0, max_value=200.0, value=70.0)
waist = st.sidebar.number_input("腰圍 (cm)", min_value=40.0, max_value=150.0, value=82.0)

st.sidebar.subheader("生化與血壓指標")
sbp = st.sidebar.number_input("收縮壓 SBP (mmHg)", min_value=80, max_value=220, value=125)
dbp = st.sidebar.number_input("舒張壓 DBP (mmHg)", min_value=40, max_value=140, value=82)
fpg = st.sidebar.number_input("空腹血糖 FPG (mg/dL)", min_value=50, max_value=300, value=95)
tg = st.sidebar.number_input("三酸甘油脂 TG (mg/dL)", min_value=30, max_value=800, value=130)
hdl = st.sidebar.number_input("高密度脂蛋白膽固醇 HDL-C (mg/dL)", min_value=10, max_value=120, value=48)

# 3. 核心指標演算法換算
# (1) BMI 計算
height_m = height / 100.0
bmi = weight / (height_m ** 2)

# (2) 平均動脈壓 MAP (Mean Arterial Pressure)
map_val = dbp + (sbp - dbp) / 3.0

# (3) 代謝症候群 (Metabolic Syndrome) 條件判定 (依衛福部標準)
criteria = []
if (gender == "男性" and waist >= 90) or (gender == "女性" and waist >= 80):
    criteria.append("腹部肥胖（腰圍過大）")
if sbp >= 130 or dbp >= 85:
    criteria.append("血壓偏高（收縮壓≥130 或 舒張壓≥85 mmHg）")
if fpg >= 100:
    criteria.append("空腹血糖偏高（≥100 mg/dL）")
if tg >= 150:
    criteria.append("空腹三酸甘油脂偏高（≥150 mg/dL）")
if (gender == "男性" and hdl < 40) or (gender == "女性" and hdl < 50):
    criteria.append("HDL-C 偏低（男<40 / 女<50 mg/dL）")

criteria_count = len(criteria)

# 4. 主畫面呈現
col1, col2, col3 = st.columns(3)

# 顯示關鍵數據卡片
with col1:
    st.metric(label="身體質量指數 (BMI)", value=f"{bmi:.1f} kg/m²")
with col2:
    st.metric(label="平均動脈壓 (MAP)", value=f"{map_val:.1f} mmHg")
with col3:
    st.metric(label="代謝症候群異常項目", value=f"{criteria_count} / 5 項")

st.markdown("---")

col_left, col_right = st.columns([1, 1])

with col_left:
    st.subheader("📊 代謝症候群診斷結果")
    if criteria_count >= 3:
        st.error(f"⚠️ **符合代謝症候群標準**（符合 {criteria_count} 項異常指標）")
    elif criteria_count in [1, 2]:
        st.warning(f"⚠️ **代謝症候群高風險群**（符合 {criteria_count} 項異常指標，需定期追蹤）")
    else:
        st.success("✅ **正常範圍**（未發現顯著代謝異常指標）")

    if criteria:
        st.markdown("**檢出異常項目：**")
        for item in criteria:
            st.markdown(f"- {item}")
    else:
        st.markdown("- 各項指標均在臨床標準安全界限內。")

with col_right:
    st.subheader("🎯 BMI 臨床區間可視化")
    # 使用 Plotly 建立儀表量規圖
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=round(bmi, 1),
        title={'text': "BMI 指標儀表"},
        gauge={
            'axis': {'range': [10, 40]},
            'bar': {'color': "#2c3e50"},
            'steps': [
                {'range': [10, 18.5], 'color': "#74b9ff"},  # 體重過輕
                {'range': [18.5, 24], 'color': "#55efc4"},  # 正常範圍
                {'range': [24, 27], 'color': "#ffeaa7"},    # 過重
                {'range': [27, 40], 'color': "#ff7675"}     # 肥胖
            ],
            'threshold': {
                'line': {'color': "red", 'width': 4},
                'thickness': 0.75,
                'value': bmi
            }
        }
    ))
    fig.update_layout(height=280, margin=dict(l=20, r=20, t=30, b=20))
    st.plotly_chart(fig, use_container_width=True)

# 5. 衛教與生活型態建議
st.markdown("---")
st.subheader("💡 臨床建議與健康指引")
if criteria_count >= 3:
    st.info("建議諮詢家醫科或新陳代謝科專科醫師，安排進一步心血管檢查，並啟動低升糖飲食與規律有氧運動。")
else:
    st.info("維持規律作息、充足水分補充與均衡飲食，每半年至一年定期複檢生理數據。")