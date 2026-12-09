"""步驟 3｜清理資料（DATA-01～05、DATA-07、DATA-10）。

- 一律用會員編號串接，不用姓名（DATA-01）。
- 生日轉成日期：1990/3/5、1990-03-05、民國 79/03/05 都接受（DATA-02）。
- 手機去掉橫線、+886 改成 0（DATA-02）。
- 原始值保留在快照裡（DATA-10），清理後的生日、手機只在記憶體裡用，不寫進判斷表。
- 看不懂的會員標成「資料異常」，不發，列進隔離清單（DATA-07）。
"""
from __future__ import annotations

import datetime as dt
import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field

from . import rules
from .data import parse_csv, parse_staff_xlsx

_DATE = re.compile(r"^(\d{2,4})[/-](\d{1,2})[/-](\d{1,2})")


def to_date(s) -> dt.date | None:
    s = str(s or "").strip()
    m = _DATE.match(s)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 1000:  # 民國年（DATA-02：66/10/07 → 1977/10/07）
        y += 1911
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return None


def to_iso(s) -> str:
    d = to_date(s)
    return d.isoformat() if d else ""


def parse_birthday(s) -> tuple[int, int, int] | None:
    """回傳 (年, 月, 日)。2/29 照樣接受（DATA-04）。"""
    d = to_date(s)
    if d:
        return d.year, d.month, d.day
    return None


def norm_phone(s) -> str:
    x = re.sub(r"\D", "", str(s or ""))
    if x.startswith("886"):
        x = "0" + x[3:]
    if len(x) == 9 and x.startswith("9"):
        x = "0" + x
    return x


def norm_id(s) -> str:
    return str(s or "").strip().upper()


@dataclass
class Member:
    id: str
    name: str
    gender: str
    branch: str
    join: dt.date | None
    mtype: str
    roster_expiry: dt.date | None
    course: str
    birthday: tuple | None
    anomaly: str = ""  # 空字串＝正常


@dataclass
class Dataset:
    """一份快照清理後的資料，加上索引。規則引擎只讀這個。"""

    members: list[Member]
    by_id: dict
    visits: dict                 # 會員 → 排序後的不重複到店日期（不分分館，DATA-05）
    purchases: dict              # 會員 → 購買紀錄（依日期、單號排序）
    pt_by_day: dict              # 日期 → [(會員, 剩餘堂數)]（依檔案順序）
    pt_days: dict                # 會員 → 排序後的上課日
    consent: dict                # 會員 → [(日期, 順序, 動作, 來源)]
    branches: list[str]
    staff: list[dict]
    line_map: dict               # 編號（會員或人員）→ LINE userId
    anomalies: list[dict] = field(default_factory=list)
    data_end: dict = field(default_factory=dict)  # 每份檔案的最後日期

    def visits_between(self, mid: str, start: dt.date, end: dt.date) -> int:
        v = self.visits.get(mid, [])
        return bisect_right(v, end) - bisect_left(v, start)

    def last_visit_before(self, mid: str, d: dt.date) -> dt.date | None:
        v = self.visits.get(mid, [])
        i = bisect_left(v, d)
        return v[i - 1] if i else None

    def first_visit_between(self, mid: str, start: dt.date, end: dt.date) -> dt.date | None:
        v = self.visits.get(mid, [])
        i = bisect_left(v, start)
        return v[i] if i < len(v) and v[i] <= end else None


def build_dataset(files: dict[str, bytes], extra_consent: list[dict] | None = None) -> Dataset:
    """files：{kind: 原始位元組}。extra_consent：系統記錄的 LINE 封鎖／解除封鎖（CON-07、CON-08）。"""
    staff = parse_staff_xlsx(files["staff"]) if files.get("staff") else {"分館": [], "人員": []}
    branches = [b["分館"] for b in staff["分館"]]
    members: list[Member] = []
    anomalies: list[dict] = []
    seen: dict[str, int] = defaultdict(int)
    raw_members = parse_csv(files["members"])
    for r in raw_members:
        seen[norm_id(r.get("會員編號"))] += 1
    for i, r in enumerate(raw_members):
        mid = norm_id(r.get("會員編號"))
        probs = []
        if not re.fullmatch(r"M\d+", mid):
            probs.append(f"會員編號格式不對（第 {i + 2} 列）")
        bday = parse_birthday(r.get("生日"))
        if not bday:
            probs.append("生日看不懂")
        if r.get("性別") not in ("男", "女"):
            probs.append("性別看不懂")
        if branches and r.get("分館") not in branches:
            probs.append("分館不在分館表")
        join = to_date(r.get("入會日"))
        if not join:
            probs.append("入會日看不懂")
        mtype = r.get("會籍類型", "")
        if mtype not in ("年約", "季約", rules.MONTHLY):
            probs.append("會籍類型看不懂")
        rexp = to_date(r.get("會籍到期日"))
        if mtype != rules.MONTHLY and r.get("會籍到期日") and not rexp:
            probs.append("會籍到期日看不懂")
        if not str(r.get("姓名", "")).strip():
            probs.append("沒有姓名")
        if seen[mid] > 1:
            probs.append("會員編號重複")
        m = Member(mid, r.get("姓名", ""), r.get("性別", ""), r.get("分館", ""), join, mtype, rexp,
                   r.get("偏好課程", ""), bday, "；".join(probs))
        members.append(m)
        if m.anomaly:
            # 隔離清單可以顯示原始值給專員（DATA-07、DATA-10）
            anomalies.append({"會員編號": mid, "分館": m.branch, "問題": m.anomaly,
                              "原始值": {k: r.get(k, "") for k in ("會員編號", "生日", "性別", "入會日", "會籍類型", "會籍到期日")}})
    by_id = {m.id: m for m in members}

    visits: dict[str, set] = defaultdict(set)
    data_end = {}
    last = None
    for r in parse_csv(files["checkins"]):
        d = to_date(r.get("打卡時間"))
        if d:
            visits[norm_id(r["會員編號"])].add(d)
            last = max(last, d) if last else d
    data_end["checkins"] = last
    visits_sorted = {k: sorted(v) for k, v in visits.items()}

    purchases: dict[str, list] = defaultdict(list)
    last = None
    for r in parse_csv(files["purchases"]):
        d = to_date(r.get("日期"))
        if not d:
            continue
        purchases[norm_id(r["會員編號"])].append({
            "單號": r.get("單號", ""), "日期": d, "類型": r.get("類型", ""), "方案": r.get("方案", ""),
            "原到期日": to_date(r.get("原到期日")), "會籍到期日": to_date(r.get("會籍到期日")), "堂數": r.get("堂數", ""),
        })
        last = max(last, d) if last else d
    data_end["purchases"] = last
    for v in purchases.values():
        v.sort(key=lambda x: (x["日期"], x["單號"]))

    pt_by_day: dict = defaultdict(list)
    pt_days: dict = defaultdict(set)
    last = None
    for r in parse_csv(files["pt"]):
        d = to_date(r.get("上課日"))
        try:
            left = int(r.get("剩餘堂數", ""))
        except ValueError:
            left = None
        if d:
            mid = norm_id(r["會員編號"])
            pt_by_day[d].append((mid, left))
            pt_days[mid].add(d)
            last = max(last, d) if last else d
    data_end["pt"] = last

    consent: dict = defaultdict(list)
    last = None
    rows = parse_csv(files["consent"])
    for i, r in enumerate(rows):
        d = to_date(r.get("日期"))
        if d:
            consent[norm_id(r["會員編號"])].append((d, i, r.get("動作", ""), r.get("來源", "")))
            last = max(last, d) if last else d
    data_end["consent"] = last
    for j, r in enumerate(extra_consent or []):
        d = to_date(r["日期"])
        consent[norm_id(r["會員編號"])].append((d, 10_000_000 + j, r["動作"], r["來源"]))
    for v in consent.values():
        v.sort(key=lambda x: (x[0], x[1]))

    if files.get("legacy_sends"):
        ls = [to_date(r.get("發送日")) for r in parse_csv(files["legacy_sends"])]
        ls = [d for d in ls if d]
        data_end["legacy_sends"] = max(ls) if ls else None

    line_map = {}
    if files.get("line"):
        for r in parse_csv(files["line"]):
            if r.get("LINE userId"):
                line_map[norm_id(r["編號"])] = r["LINE userId"].strip()

    return Dataset(members, by_id, visits_sorted, dict(purchases), dict(pt_by_day),
                   {k: sorted(v) for k, v in pt_days.items()}, dict(consent), branches,
                   staff["人員"], line_map, anomalies, data_end)
