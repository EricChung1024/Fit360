"""步驟 4～6｜產生每日判斷表的判斷段（DATA-12、PRD 5.3）。

純函式：同一份快照、同一個判斷日、同一份發送紀錄 → 結果完全一樣（NFR-01、逐字稿 [04:03]）。
每位會員在每個判斷日一列，包含當天沒有符合任何關懷的會員。
判斷表不放姓名、手機、生日日期、櫃台備註（DATA-10、DATA-12）。
"""
from __future__ import annotations

import datetime as dt

from . import rules as R
from .clean import Dataset, Member

ONE = dt.timedelta(days=1)

# 5.3 判斷段欄位（程式欄名 → 中文欄名）。順序就是畫面與匯出的順序。
JUDGE_COLS = {
    "judge_date": "判斷日",
    "snapshot_date": "快照日期",
    "judge_mode": "判斷方式",
    "member_id": "會員編號",
    "branch": "分館",
    "membership_type": "會籍類型",
    "anomaly": "資料異常",
    "anomaly_note": "資料異常說明",
    "expiry_date": "會籍到期日",
    "expiry_source": "到期日來源",
    "membership_valid": "會籍有效",
    "expired_but_active": "過期但仍到店",
    "consent_status": "同意狀態",
    "consent_same_day_multi": "同日多筆",
    "last_care_date": "最近一次關懷日",
    "sent_within_7d": "七天內已發",
    "last_visit_date": "最後到店日",
    "visit_days_last_month": "上個月到店天數",
    "visit_days_prev_month": "前一個月到店天數",
    "pt_yesterday": "昨天上私教",
    "pt_left_yesterday": "昨天最後剩餘堂數",
    "m_birthday": "符合生日",
    "m_expiry": "符合會籍到期",
    "m_new": "符合新會員",
    "m_pt2": "符合私教剩2堂",
    "m_dormant": "符合沉睡",
    "m_drop": "符合到店減半",
    "triggers": "符合的觸發",
    "selected_trigger": "選定觸發",
    "can_send": "可發",
    "reason": "沒發原因",
    "lower_triggers": "優先順序較低的觸發",
    "line_bound": "LINE 綁定",
}


def yn(b: bool) -> str:
    return "是" if b else "否"


def first_workday(year: int, month: int, holidays: set) -> dt.date:
    """TRG-09【待訪談】週一到週五，扣掉假日表。"""
    d = dt.date(year, month, 1)
    while d.weekday() >= 5 or d in holidays:
        d += ONE
    return d


def month_range(d: dt.date, back: int) -> tuple[dt.date, dt.date]:
    """判斷日所在月份往前 back 個月的整月（1＝上個月）。"""
    y, m = d.year, d.month - back
    while m <= 0:
        y, m = y - 1, m + 12
    start = dt.date(y, m, 1)
    nm = dt.date(y + (m == 12), m % 12 + 1, 1)
    return start, nm - ONE


def expiry_on(m: Member, D: dt.date, ds: Dataset) -> tuple[dt.date | None, str]:
    """ELG-02、ELG-03：判斷日 D 當天的會籍到期日與來源。"""
    if m.mtype == R.MONTHLY:
        return None, "月繳無到期日"  # ELG-05
    ps = [p for p in ds.purchases.get(m.id, []) if p["類型"] in ("入會", "續約")]
    before = [p for p in ps if p["日期"] <= D]
    if before:
        return before[-1]["會籍到期日"], "購買紀錄"
    renew = [p for p in ps if p["類型"] == "續約"]
    if renew:
        return renew[0]["原到期日"], "續約原到期日"
    return m.roster_expiry, "名冊"


def consent_on(mid: str, D: dt.date, ds: Dataset) -> tuple[str, bool]:
    """CON-01：D（含）以前最新一筆。CON-03：最新那天有多筆 → 同日多筆。"""
    rs = [c for c in ds.consent.get(mid, []) if c[0] <= D]
    if not rs:
        return "", False
    last = rs[-1]
    same = [c for c in rs if c[0] == last[0]]
    return last[2], len(same) > 1


def counted_sends_by_member(sends: list[dict]) -> dict:
    """發送紀錄 → 會員 → 排序後的發送日（只算「發過」的狀態，CON-04、CON-05、FLOW-06）。"""
    out: dict = {}
    for s in sends:
        if s["status"] in R.COUNTED:
            out.setdefault(s["member_id"], []).append(s["date"])
    for v in out.values():
        v.sort()
    return out


def judge_day(D: dt.date, ds: Dataset, sends: list[dict], cfg: dict, *, mode: str = R.MODE_DAILY,
              snapshot_date: dt.date | None = None, sends_by_member: dict | None = None) -> list[dict]:
    """產生判斷日 D 的判斷段，每位會員一列。

    sends：D 以前的發送紀錄 [{date, member_id, trigger, status}]，七天限制的依據（CON-04、DATA-13）。
    """
    Y = D - ONE
    sbm = sends_by_member if sends_by_member is not None else counted_sends_by_member(sends)
    lm = month_range(D, 1)
    pm = month_range(D, 2)
    is_first_workday = D == first_workday(D.year, D.month, cfg["_holidays"])
    leap = D.year % 4 == 0 and (D.year % 100 != 0 or D.year % 400 == 0)
    pt_y: dict = {}
    for mid, left in ds.pt_by_day.get(Y, []):
        pt_y[mid] = left  # 同一天多堂取最後一堂（TRG-05）
    limit = cfg["days_limit"]
    rows = []
    for m in ds.members:
        row = {"judge_date": D, "snapshot_date": snapshot_date, "judge_mode": mode, "member_id": m.id,
               "branch": m.branch, "membership_type": m.mtype,
               "anomaly": yn(bool(m.anomaly)), "anomaly_note": m.anomaly}
        joined = m.join is not None and m.join <= D
        # 會籍（ELG）
        if not joined:
            exp, src, valid = None, "尚未入會", False
        else:
            exp, src = expiry_on(m, D, ds)
            valid = m.mtype == R.MONTHLY or (exp is not None and exp >= D)  # ELG-04、ELG-05
        active_after = False
        if joined and not valid and exp is not None:
            v = ds.first_visit_between(m.id, exp + ONE, Y)
            pt = [d for d in ds.pt_days.get(m.id, []) if exp < d <= Y]
            active_after = bool(v or pt)  # ELG-06
        # 同意（CON）
        act, multi = consent_on(m.id, D, ds)
        # 七天限制（CON-04）
        prev = [d for d in sbm.get(m.id, []) if d < D]
        last_care = prev[-1] if prev else None
        recent = bool(last_care and last_care >= D - dt.timedelta(days=limit))
        # 到店
        last_visit = ds.last_visit_before(m.id, D)
        a = ds.visits_between(m.id, lm[0], min(lm[1], Y))
        b = ds.visits_between(m.id, pm[0], min(pm[1], Y))
        pt_yes = m.id in pt_y
        pt_left = pt_y.get(m.id)
        row.update({
            "expiry_date": exp, "expiry_source": src, "membership_valid": yn(valid),
            "expired_but_active": yn(active_after), "consent_status": act or "無紀錄",
            "consent_same_day_multi": yn(multi), "last_care_date": last_care, "sent_within_7d": yn(recent),
            "last_visit_date": last_visit, "visit_days_last_month": a, "visit_days_prev_month": b,
            "pt_yesterday": yn(pt_yes), "pt_left_yesterday": pt_left,
            "line_bound": yn(m.id in ds.line_map),
        })
        # 觸發條件（TRG）
        hit = dict.fromkeys(R.TRIGGERS, False)
        if joined:
            if m.birthday:
                bm, bd = m.birthday[1], m.birthday[2]
                if (bm, bd) == (D.month, D.day) or (bm == 2 and bd == 29 and not leap and (D.month, D.day) == (2, 28)):
                    hit["生日"] = True  # TRG-02、DATA-04
            if exp is not None and valid and exp == D + dt.timedelta(days=cfg["days_expiry_ahead"]):
                hit["會籍到期"] = True  # TRG-03
            if m.join == D - dt.timedelta(days=cfg["days_new_member"]):
                hit["新會員"] = True  # TRG-04
            if pt_yes and pt_left == 2:
                hit["私教剩2堂"] = True  # TRG-05
            dd = D - dt.timedelta(days=cfg["days_dormant"])
            if last_visit is not None:
                hit["沉睡"] = last_visit == dd  # TRG-06
            elif m.join >= cfg["_data_start"] and m.join == dd:
                hit["沉睡"] = True  # TRG-06 入會滿 30 天仍未到店；TRG-07 只抓第一次
            if is_first_workday and b >= cfg["drop_min_prev_days"] and a * 2 <= b:
                hit["到店減半"] = True  # TRG-08
        row.update({"m_birthday": yn(hit["生日"]), "m_expiry": yn(hit["會籍到期"]), "m_new": yn(hit["新會員"]),
                    "m_pt2": yn(hit["私教剩2堂"]), "m_dormant": yn(hit["沉睡"]), "m_drop": yn(hit["到店減半"])})
        trig = [t for t in R.TRIGGERS if hit[t]]  # 已依優先順序（PRI-01）
        reason = ""
        if trig:
            if m.anomaly or multi:
                reason = R.R_ANOMALY  # DATA-07、CON-03（同一天多筆 → 暫停，交專員確認）
                if multi and not m.anomaly:
                    row["anomaly"] = "是"
                    row["anomaly_note"] = "同一天有多筆同意或退訂，請專員確認"
            elif not valid:
                reason = R.R_INVALID
            elif act == R.A_UNSUB:
                reason = R.R_UNSUB
            elif act != R.A_AGREE:
                reason = R.R_NO_CONSENT
            elif recent:
                reason = R.R_RECENT
        can = bool(trig) and not reason
        row.update({
            "triggers": ",".join(trig), "selected_trigger": trig[0] if trig else "",
            "can_send": yn(can), "reason": reason,
            "lower_triggers": ",".join(trig[1:]) if can else "",
        })
        rows.append(row)
    return rows


def not_sent_records(rows: list[dict]) -> list[dict]:
    """16.3 沒發紀錄（判斷段的部分）：不能發時每一種都記同一個原因（PRI-03）；能發時其他種記「優先順序較低」。"""
    out = []
    for r in rows:
        trig = [t for t in r["triggers"].split(",") if t]
        for i, t in enumerate(trig):
            if r["reason"]:
                out.append({"date": r["judge_date"], "member_id": r["member_id"], "branch": r["branch"], "trigger": t, "reason": r["reason"]})
            elif i > 0:
                out.append({"date": r["judge_date"], "member_id": r["member_id"], "branch": r["branch"], "trigger": t, "reason": R.R_LOWER})
    return out


def recheck(mid: str, D: dt.date, ds: Dataset, sends: list[dict], cfg: dict) -> str:
    """FLOW-05：發送前用最新資料再檢查一次資格。回傳沒發原因；空字串＝可以發。
    同一天已經有發過（例如兩位專員重複按）也擋下（FLOW-06 同一筆只能送一次）。"""
    m = ds.by_id.get(mid)
    if m is None or m.anomaly:
        return R.R_ANOMALY
    act, multi = consent_on(mid, D, ds)
    if multi:
        return R.R_ANOMALY
    joined = m.join is not None and m.join <= D
    if not joined:
        return R.R_INVALID
    exp, _ = expiry_on(m, D, ds)
    if not (m.mtype == R.MONTHLY or (exp is not None and exp >= D)):
        return R.R_INVALID
    if act == R.A_UNSUB:
        return R.R_UNSUB
    if act != R.A_AGREE:
        return R.R_NO_CONSENT
    lo = D - dt.timedelta(days=cfg["days_limit"])
    for s in sends:
        if s["member_id"] == mid and s["status"] in R.COUNTED and lo <= s["date"] <= D:
            return R.R_RECENT
    return ""
