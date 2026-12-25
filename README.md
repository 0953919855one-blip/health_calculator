# 🫀 心血管與代謝健康風險評估系統

以 [Streamlit](https://streamlit.io) 打造的健康風險評估網站。輸入基本生理資料與生化檢驗數值，即時換算各項代謝指標、依**衛福部國健署標準**判定代謝症候群，並提供個人化建議與 PDF 健康報告。

![總覽](docs/overview.png)

## ✨ 功能

| 分頁 | 說明 |
| --- | --- |
| **總覽** | BMI、平均動脈壓 (MAP)、腰圍身高比、綜合健康分數、BMI 儀表板、血壓／血糖分級 |
| **代謝症候群** | 五大指標逐項判定 + 雷達圖（符合 3 項以上即為代謝症候群） |
| **熱量與體重** | BMR / TDEE（Mifflin-St Jeor）、目標體重範圍、減脂／維持／增肌的熱量與三大營養素建議 |
| **健康建議** | 依異常項目產生的個人化建議與每週運動處方 |
| **歷史紀錄** | 儲存多筆紀錄、趨勢圖、CSV 匯出 |

另外還有：

- 🔐 **帳號登入／註冊**：登入後紀錄永久保存於 SQLite；未登入為訪客模式（紀錄只暫存於當次瀏覽）
- 📄 **PDF 健康報告**：一鍵下載（內建繁體中文字型，免額外字型檔）
- 📱 **手機版優化**：響應式版面（已在 390px 寬度驗證導覽列與卡片不溢出）

## 📸 畫面預覽

| 代謝症候群 | 熱量與體重 |
| --- | --- |
| ![代謝症候群](docs/metabolic.png) | ![熱量與體重](docs/calories.png) |

| 健康建議 | 手機版 (390px) |
| --- | --- |
| ![健康建議](docs/advice.png) | <img src="docs/mobile.png" width="260" alt="手機版"> |

## 🚀 本機執行

```bash
git clone https://github.com/0953919855one-blip/health_calculator.git
cd health_calculator
pip install -r requirements.txt
streamlit run app.py
```

開啟 <http://localhost:8501> 即可。

## ☁️ 部署到 Streamlit Community Cloud（免費）

1. 登入 <https://share.streamlit.io>，用 GitHub 帳號授權。
2. 點 **Create app** → 選擇此 repository、branch 為 `main`、主檔案 `app.py`。
3. 按 **Deploy**，約 1~2 分鐘後會得到公開網址。

> [!TIP]
> 本專案已支援 **Supabase**（PostgreSQL + Auth + RLS）作為雲端持久化資料庫。
> 在 Streamlit Community Cloud 的 **Settings → Secrets** 加入：
> ```toml
> SUPABASE_URL = "https://<your-project-ref>.supabase.co"
> SUPABASE_KEY = "<your-publishable-key>"
> ```
> 若未設定上述環境變數／Secrets，程式會自動退回本機 SQLite（可用 `HEALTH_DB` 指定路徑）。

## 🗂️ 專案結構

```
app.py            # Streamlit 介面與指標計算
db.py             # SQLite：使用者（PBKDF2-SHA256 + 隨機 salt）與健康紀錄
report.py         # reportlab 產生 PDF 報告
.streamlit/       # 主題與伺服器設定
requirements.txt
```

## 🔒 安全性說明

- 密碼以 PBKDF2-HMAC-SHA256（200,000 次迭代）加隨機 salt 雜湊儲存，不存明文。
- 所有 SQL 皆使用參數化查詢；登入失敗 5 次後暫時鎖定該次連線。
- 本專案屬展示性質；若要用於真實的個人醫療資料，請另行加上 HTTPS、完整的速率限制、資料加密與隱私合規評估。

## 📚 使用到的開源套件

- [streamlit-option-menu](https://github.com/victoryhb/streamlit-option-menu) — 頂部導覽列
- [streamlit-extras](https://github.com/arnaudmiribel/streamlit-extras) — 指標卡片樣式
- [Plotly](https://plotly.com/python/) — 儀表板、雷達圖、趨勢圖
- [ReportLab](https://www.reportlab.com/) — PDF 報告

## ⚠️ 免責聲明

本工具僅供健康參考。「綜合健康分數」為作者自訂的簡易加權公式，未經醫學驗證，**不能取代專業醫療診斷**。如有不適請諮詢醫師。
