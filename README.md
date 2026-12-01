# Fit360 — 健身房會員關懷系統

超派健身聚樂館（教學用虛構案例）的會員關懷自動化：依訪談逐字稿的固定規則，每天算出關懷名單、產生訊息草稿、追蹤成效、產出月報。名單不用 AI 判斷，同一份資料、同一天重算結果一定一樣。

## 架構

| 專案 | 內容 |
| --- | --- |
| `src/Fit360.Domain` | 資料實體、關懷類型與不發原因、資料清理（生日／手機格式） |
| `src/Fit360.Application` | 規則引擎 `CareEngine`、訊息範本 `MessageComposer`、成效 `EffectivenessService`、月報 `MonthlyReportService`、DTO |
| `src/Fit360.Infrastructure` | EF Core + PostgreSQL、CSV 匯入 |
| `src/Fit360.Api` | ASP.NET Core Web API、JWT 角色權限 |
| `web` | 網頁（React + TypeScript + Vite）：今日名單與確認發送、關懷成效、月報、資料檢查；手機可用 |
| `tests/Fit360.Tests` | 單元測試＋與 Python 參考版逐筆對照 |
| `tools/python-reference` | 第一版 Python 程式，當作「標準答案」 |

## 角色權限

| 角色 | 可以做 |
| --- | --- |
| `Marketing`（行銷專員 S01、S02） | 看名單、成效、月報，匯入資料 |
| `MarketingManager`（行銷主管 S03） | 看名單、成效、月報 |
| `StoreManager`（店長 S04–S08） | 只看自己分館的名單與月報（token 帶 `branch`） |

## API

| 方法 | 路徑 | 說明 |
| --- | --- | --- |
| GET | `/api/care/daily?date=2026-11-02` | 當天關懷名單（含不發原因、訊息草稿） |
| GET | `/api/care/effectiveness?year=2026&month=10&asOf=2026-11-02` | 逐筆成效 |
| GET | `/api/reports/monthly?year=2026&month=10&asOf=2026-11-02[&branch=信義館]` | 月報（無姓名手機） |
| POST | `/api/admin/import` | 從 `Import__Directory` 匯入全部素材，回傳匯入檢查報告 |
| POST | `/api/auth/dev-token` | 僅 Development：用人員編號（如 `{"staffId":"S01"}`）換測試用 JWT，權限依職務 |

## 指標公式

- 成效率 = 有效 ÷（有效 ＋ 無效）；觀察中不計
- 有效：生日／新會員／沉睡／到店減半 = 發送隔天起 14 天內有到店；會籍到期 = 到期日前續約；私教剩2堂 = 14 天內加購私教
- 判定日在「計算基準日前一天」之後 → 觀察中

## 本機執行

1. 安裝 .NET 8 SDK、PostgreSQL（或用 Supabase）
2. 把雲端「參考資料」的素材放進同一個資料夾，**原始檔名即可**，.csv 或 .xlsx 都行：
   會員名冊、到店紀錄_*、會籍購買紀錄_*、私教上課紀錄_*、同意與退訂紀錄、發送紀錄_*（可多個月）、LINE綁定對照表、分館與人員.xlsx
3. 設定環境變數（見 `.env.example`），然後：

```
dotnet tool restore
dotnet run --project src/Fit360.Api -- import <素材資料夾>   # 建表＋匯入，印出匯入檢查報告
dotnet run --project src/Fit360.Api                          # 啟動 API
dotnet test                                                  # 有 data/ 時會跑對照測試
```

網頁（另開一個終端機，API 要先啟動在 http://localhost:5080）：

```
cd web
npm install
npm run dev      # 開 http://localhost:5173，/api 會轉到後端
```

展示版登入：選一位人員即可（只在 Development 或 `Auth__DemoLogin=true` 時開放）。行銷專員可以改文案、確認發送；行銷主管看成效與全館月報；店長只看自己分館的名單與月報。

匯入檢查報告會列出：每個檔讀了幾列、修正了哪些格式（民國年、手機 +886／少 0 等）、轉館會員、名冊到期日跟購買紀錄不符、櫃台備註含健康資訊或可疑指示、2/29 生日等。報告只列會員編號，不列姓名、手機與備註內容。

訪談逐字稿與題目不是「資料」，而是規則的來源：規則寫在 `src/Fit360.Application`，程式註解標出逐字稿時間點。

## 部署

資料庫 **Supabase**、後端 **Render（Docker）**、前端 **Vercel**。步驟見 [docs/deployment.md](docs/deployment.md)，Render 設定在 `render.yaml`。

尚未接 LINE 推播與確認發送流程。
