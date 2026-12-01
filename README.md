# Fit360 — 健身房會員關懷系統

超派健身聚樂館（教學用虛構案例）的會員關懷自動化：依訪談逐字稿的固定規則，每天算出關懷名單、產生訊息草稿、追蹤成效、產出月報。

## 目前進度（第一版）
- `src/engine.py`：六種關懷規則、排除規則、不發原因（規則出處見成果文件）
- `src/run.py`：算出「今天」名單、10 月成效、10 月每日回放
- `src/report.py`：輸出名單、成效明細、全館與分館月報（xlsx）

## 執行
把雲端「參考資料」各表匯出 CSV，放到 `data/`，檔名：members / purchases / checkins / pt / consent / sends / line.csv

```
python3 src/run.py data src out
python3 src/report.py out output
```

尚未接 LINE 推播。
