# 超派健身聚樂館 會員關懷系統（Fit360）

臺北大學 AI 實戰班企業專題（公司、人名、手機、金額皆為虛構）。依 PRD v1.0（2026-12-06）實作，規則編號對照 PRD。

每天專員上傳會員系統匯出的檔案 → 程式依固定規則算出名單 → AI 只寫文案建議 → **專員逐則看過、按確認才發 LINE** → 系統記錄發送、判定成效、每月初出月報。

## 選用工具與理由（TECH-02）

| 工具 | 用途 | 為什麼（痛點與依據） |
|---|---|---|
| Python | 規則程式 | 名單、成效、月報全由程式計算，同一天重算結果一樣（NFR-01、逐字稿 [04:03]、[07:57]） |
| Supabase | 資料庫、登入、快照 | 東西不再只在林小姐電腦裡（NFR-04、[08:38]）；登入後依職務與分館給權限（PERM-02、[08:09]） |
| Google Cloud Run（台灣機房、至少 1 個執行個體） | 確認畫面、月報頁、LINE 通知接收 | 手機也能確認（[08:43]）；LINE 通知要 2 秒內回應，免費主機會休眠漏接封鎖通知（CON-07） |
| GitHub | 程式碼與自動測試 | 每次修改自動跑驗收案例 |
| LINE 官方帳號 Messaging API | 推播、封鎖通知 | 企業現有的管道（TECH-01） |
| Gemini API 付費方案 | 文案、月報三點觀察 | 付費方案的資料不會被拿去改進模型（TECH-01） |

誰會用：行銷專員（上傳、確認、發送、標記人工發送）、行銷主管（全館月報、改天數門檻）、店長（自己分館的月報與會員查詢）。
日後由誰維護：優惠、範本、假日表由行銷在「設定」頁自己改；程式與雲端帳號建議放在企業名下，由企業指定的資訊人員或外包維護（PERM-05、TECH-02，推論）。

## 檔案

```
fit360/
  rules.py       規則常數：觸發代碼與優先順序、沒發原因、發送狀態（4.1、PRI、SEND-03）
  settings.py    行銷可改的設定與【假設】【待訪談】規則的設定值（PERM-05、PRD 0.2）
  data.py        8 份資料檔的欄位規格、讀檔、欄位檢查（5.1、DATA-07）
  clean.py       清理：生日、手機、會員編號、資料異常（DATA-01～DATA-07）
  engine.py      每日判斷表判斷段：會籍、同意、七天限制、六種觸發、優先順序（DATA-12、ELG、CON、TRG、PRI）
  effect.py      成效判定（EFF）
  prelaunch.py   上線前月份重算、回填實際發送、錯發漏發（RPT-11）
  report.py      月報計算（RPT、16.5）
  message.py     給 AI 的白名單、範本、文案自動檢查（MSG）
  ai.py          Gemini：文案（重產生 2 次後改範本）、月報觀察（數字比對）
  line.py        LINE 推播、失敗原因、webhook 簽章
  db.py          Supabase 存取
  service.py     流程：上傳、每日名單、確認發送、人工發送、成效、月報、封鎖（第 15 章）
  pdf.py         月報 PDF
  web/           Cloud Run 網頁（FastAPI），樣式引用設計系統 care-grid.css
supabase/migrations/0001_init.sql   資料表（判斷段在資料庫層禁止修改）
tests/           驗收案例 AC-01～AC-16 與規則測試
docs/部署步驟.md  Supabase、Cloud Run、LINE、Gemini 設定步驟
docs/會員關懷流程圖_PRDv1.0.drawio  流程圖
Dockerfile       Cloud Run 映像檔
```

## 快速驗證（不用任何雲端帳號）

```bash
pip install -r requirements-dev.txt
python -m fit360.cli check --data <放 8 份資料檔的資料夾> --today 2026-11-02
```

部署與本機開發見 [docs/部署步驟.md](docs/部署步驟.md)。
