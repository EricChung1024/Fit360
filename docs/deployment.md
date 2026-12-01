# 部署方式

| 部分 | 平台 | 方案 |
| --- | --- | --- |
| 資料庫 | Supabase（PostgreSQL） | Free |
| 後端 API（C#） | Render，用 Docker 部署 | Free |
| 前端（React） | Vercel | Hobby（免費） |
| 每天自動算名單 | GitHub Actions 排程呼叫後端 | 免費額度 |

為什麼這樣選：
- **Supabase**：就是 PostgreSQL，EF Core 直接連；免管主機，有網頁介面可以直接看資料表。
- **Render**：支援 Docker，C# 不受限制；連 GitHub 後推上 main 就自動部署；給固定 https 網址，LINE webhook 用得到。
- **Vercel**：React 部署最省事，連 GitHub 自動部署。
- 三個都有免費方案，適合專題展示。免費方案的限制常調整，正式決定前請再看各平台官網。

## 1. Supabase（資料庫）

1. 到 supabase.com 建一個專案，Region 選 **Northeast Asia (Tokyo)** 或 **Southeast Asia (Singapore)**。
2. 專案頁 → **Connect** → 選 **Session pooler** 的連線字串（不要用 Direct connection：它只支援 IPv6，Render 連不上）。
3. 轉成 .NET 格式，放進環境變數 `ConnectionStrings__Fit360`：
   ```
   Host=aws-0-<region>.pooler.supabase.com;Port=5432;Database=postgres;Username=postgres.<project-ref>;Password=<密碼>;SSL Mode=Require
   ```
4. 資料表不用手動建：後端啟動時會自動套用 EF Core migration。

注意：Supabase 免費專案**一週沒人用會自動暫停**，展示前要上去確認是開著的。

## 2. 匯入素材（第一次）

素材資料夾不放上雲端主機。在自己電腦上，把連線字串指向 Supabase 後執行：

```
export ConnectionStrings__Fit360="<上面的連線字串>"
export Jwt__Key="<任意 32 字元以上>"
dotnet run --project src/Fit360.Api -- import <素材資料夾>
```

會印出匯入檢查報告。之後要換資料（例如換一個「今天」）也是同一個指令。

## 3. Render（後端）

1. render.com → **New → Blueprint** → 選 Fit360 程式庫，會讀 `render.yaml` 建立 `fit360-api`。
2. 在服務的 **Environment** 填：
   - `ConnectionStrings__Fit360`：Supabase 連線字串
   - `Cors__Origins`：Vercel 前端網址，例如 `https://fit360.vercel.app`（多個用逗號分隔）
   - `Jwt__Key` 會自動產生，不用填
   - `Auth__DemoLogin=true`：展示用，可以用人員編號直接登入；正式上線前改成 `false`
3. 部署完成後打開 `https://<服務名稱>.onrender.com/healthz`，看到 `ok` 就成功。

注意：Render 免費方案**閒置 15 分鐘會睡著**，下一次請求要等幾十秒。展示前先開一次 `/healthz` 叫醒它。

## 4. Vercel（前端）

vercel.com → **Add New → Project** → 選 Fit360 →
- Root Directory：`web`
- Framework：Vite（會自動偵測；Build `npm run build`、Output `dist`）
- 環境變數 `VITE_API_BASE_URL=https://<服務名稱>.onrender.com`

部署好之後，把 Vercel 網址填回 Render 的 `Cors__Origins`。網頁用 `#/` 網址切頁，不需要額外的轉址設定。

## 5. 每天自動算名單（之後做）

免費主機會睡著，不適合在主機裡排程。改用 GitHub Actions 每天早上（台灣時間）呼叫後端一次。

## 金鑰放哪裡

| 金鑰 | 放在 |
| --- | --- |
| Supabase 連線字串 | Render 環境變數、自己電腦的環境變數 |
| JWT 金鑰 | Render 自動產生 |
| LINE Channel access token（之後） | Render 環境變數 |

都不寫進程式庫。`.env.example` 只有欄位名稱。
