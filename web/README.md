# Fit360 網頁

React + TypeScript + Vite。沒有額外 UI 套件，樣式都在 `src/styles.css`。

```
npm install
npm run dev     # http://localhost:5173，/api 轉到 http://localhost:5080
npm run build   # 輸出到 dist/
```

正式環境設 `VITE_API_BASE_URL` 指到後端網址。

## 展示版（不用後端）

```
VITE_DEMO=1 npx vite build --base ./ --outDir dist-demo
```

資料來自 `demo-public/demo-fixtures.json`（11/2 名單、10 月成效與月報，會員姓名已遮罩）。要重產：先在本機啟動後端，再跑 `node scripts-make-demo.mjs`（輸出在 `demo/`，記得遮罩姓名後再放進 `demo-public/`）。
