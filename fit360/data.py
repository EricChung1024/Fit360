"""資料檔規格與讀檔（PRD 5.1、DATA-06、DATA-07）。

快照（DATA-11）存的是原始檔案的位元組；這裡負責把它讀成列，並檢查欄位名稱。
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass

# key: 程式用代號；label: 檔名（不含日期）；cols: 必要欄位；date_col: 用來看「最後日期」的欄位
FILES = {
    "members": {"label": "會員名冊", "cols": ["會員編號", "姓名", "性別", "生日", "手機", "分館", "入會日", "會籍類型", "會籍到期日", "偏好課程", "櫃台備註"], "daily": True},
    "checkins": {"label": "到店紀錄", "cols": ["會員編號", "打卡時間", "分館"], "daily": True, "date_col": "打卡時間"},
    "purchases": {"label": "會籍購買紀錄", "cols": ["單號", "會員編號", "日期", "類型", "方案", "原到期日", "會籍到期日", "堂數", "金額"], "daily": True, "date_col": "日期"},
    "pt": {"label": "私教上課紀錄", "cols": ["會員編號", "上課日", "教練", "剩餘堂數"], "daily": True, "date_col": "上課日"},
    "consent": {"label": "同意與退訂紀錄", "cols": ["會員編號", "日期", "動作", "來源"], "daily": True, "date_col": "日期"},
    "legacy_sends": {"label": "發送紀錄", "cols": ["發送日", "會員編號", "分館", "觸發", "訊息", "狀態", "確認者"], "daily": False, "date_col": "發送日"},
    "line": {"label": "LINE綁定對照表", "cols": ["類型", "編號", "姓名", "職務或分館", "LINE userId"], "daily": False},
    "staff": {"label": "分館與人員", "cols": [], "daily": False},  # xlsx，兩個分頁
}
DAILY_KINDS = [k for k, v in FILES.items() if v["daily"]]


def guess_kind(filename: str) -> str | None:
    """依檔名判斷是哪一份檔案。"""
    for k, v in FILES.items():
        if v["label"] in filename:
            return k
    return None


def parse_csv(raw: bytes) -> list[dict]:
    text = raw.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    head = [h.strip() for h in rows[0]]
    out = []
    for r in rows[1:]:
        if not any(x.strip() for x in r):
            continue
        out.append({h: (r[i].strip() if i < len(r) else "") for i, h in enumerate(head) if h})
    return out


def header_of(raw: bytes) -> list[str]:
    first = raw.decode("utf-8-sig").splitlines()[:1]
    return [h.strip() for h in next(csv.reader(first))] if first else []


def parse_staff_xlsx(raw: bytes) -> dict:
    """分館與人員.xlsx：「分館」「人員」兩個分頁，遇到空白列就停（下面是註解）。"""
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    out = {}
    for name in ("分館", "人員"):
        if name not in wb.sheetnames:
            raise ValueError(f"分館與人員.xlsx 少了「{name}」分頁")
        rows = list(wb[name].iter_rows(values_only=True))
        head = [str(h).strip() if h is not None else "" for h in rows[0]]
        items = []
        for r in rows[1:]:
            if not r or r[0] is None or str(r[0]).strip() == "":
                break
            items.append({h: ("" if v is None else str(v).strip()) for h, v in zip(head, r) if h})
        out[name] = items
    return out


@dataclass
class FileCheck:
    kind: str
    rows: int
    last_date: str
    missing_cols: list


def check_file(kind: str, raw: bytes) -> FileCheck:
    """DATA-07：欄位名稱對不上就回報少了哪些欄位；另外算出最後日期。"""
    spec = FILES[kind]
    if kind == "staff":
        try:
            s = parse_staff_xlsx(raw)
            return FileCheck(kind, len(s["人員"]), "", [])
        except Exception as e:  # noqa: BLE001
            return FileCheck(kind, 0, "", [str(e)])
    head = header_of(raw)
    missing = [c for c in spec["cols"] if c not in head]
    if missing:
        return FileCheck(kind, 0, "", missing)
    rows = parse_csv(raw)
    last = ""
    if spec.get("date_col"):
        from .clean import to_iso

        for r in rows:
            d = to_iso(r.get(spec["date_col"], ""))
            if d and d > last:
                last = d
    return FileCheck(kind, len(rows), last, [])
