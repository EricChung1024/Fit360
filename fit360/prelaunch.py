"""步驟 17｜上線前月份（例如 10 月）重算（RPT-11、DATA-08、DATA-09、ELG-03）。

1. 以該月每一天為判斷日產生判斷段（依規則重算）；七天限制看實際發送紀錄（月初前 7 天沒有紀錄當作沒發，DATA-08）。
2. 把實際發送紀錄逐筆回填到對應那一列：「已發送」記成「人工發送」，來源「上線前人工發送」。
3. 比對：錯發（實際有發，但判斷不可發或觸發不同，以「則」計）；漏發（判斷可發、實際沒發，以「人次」計，回填「上線前未發」）。
4. 成效只評估實際發送（EFF 章）。
"""
from __future__ import annotations

import datetime as dt

from . import rules as R
from .clean import Dataset, norm_id, to_date
from .data import parse_csv
from .effect import judge_effect
from .engine import counted_sends_by_member, judge_day

ONE = dt.timedelta(days=1)

BACKFILL_COLS = {
    "send_source": "發送來源",
    "ai_draft": "AI 原始文案",
    "edited": "是否人工修改",
    "staff_action": "專員動作",
    "remove_reason": "移除原因",
    "confirmed_by": "確認者",
    "precheck_result": "發送前檢查結果",
    "backfill_reason": "回填沒發原因",
    "sent_trigger": "實際發送觸發",
    "send_status": "發送狀態",
    "effect_due": "成效判定日",
    "effect_result": "成效結果",
    "effect_basis": "判定依據",
    "mismatch": "與實際發送不一致",
}


def legacy_sends(raw: bytes) -> list[dict]:
    """上線前發送紀錄 → 系統發送紀錄格式。「已發送」記成「人工發送」（RPT-11、DATA-09）。"""
    out = []
    for r in parse_csv(raw):
        st = r.get("狀態", "")
        out.append({
            "date": to_date(r["發送日"]), "member_id": norm_id(r["會員編號"]), "branch": r.get("分館", ""),
            "trigger": r.get("觸發", ""), "message": r.get("訊息", ""),
            "status": R.S_MANUAL if st == "已發送" else st, "confirmed_by": r.get("確認者", ""),
            "source": R.SRC_PRELAUNCH,
        })
    return out


def recalc_month(month: str, ds: Dataset, sends: list[dict], cfg: dict, as_of: dt.date,
                 snapshot_date: dt.date | None = None) -> dict:
    """month：'2026-10'。回傳 {rows, sends, wrong, missed}。rows 含判斷段＋回填段。"""
    y, m = map(int, month.split("-"))
    D = dt.date(y, m, 1)
    sbm = counted_sends_by_member(sends)
    rows = []
    while D.month == m:
        rows += judge_day(D, ds, sends, cfg, mode=R.MODE_RECALC, snapshot_date=snapshot_date, sends_by_member=sbm)
        D += ONE
    for r in rows:
        r.update({k: None for k in BACKFILL_COLS})
    idx = {(r["judge_date"], r["member_id"]): r for r in rows}
    wrong = {"不該發": 0, "觸發不同": 0, "不在名冊": 0}
    month_sends = [s for s in sends if s["date"] and s["date"].year == y and s["date"].month == m]
    for s in month_sends:
        r = idx.get((s["date"], s["member_id"]))
        if r is None:
            wrong["不在名冊"] += 1
            continue
        r.update({"send_source": R.SRC_PRELAUNCH, "sent_trigger": s["trigger"], "send_status": s["status"],
                  "confirmed_by": s.get("confirmed_by", "")})
        if r["can_send"] != "是":
            r["mismatch"] = "錯發：不該發（" + (r["reason"] or "當天不符合任何關懷") + "）"
            wrong["不該發"] += 1
        elif r["selected_trigger"] != s["trigger"]:
            r["mismatch"] = f"錯發：觸發不同（判斷為 {r['selected_trigger']}）"
            wrong["觸發不同"] += 1
        else:
            r["mismatch"] = "否"
    missed = 0
    for r in rows:
        if r["can_send"] == "是" and not r["send_status"]:
            r["backfill_reason"] = R.B_PRE_MISSED
            r["mismatch"] = "漏發"
            missed += 1
    update_effects(rows, ds, as_of, cfg)
    return {"rows": rows, "sends": month_sends, "wrong": wrong, "missed": missed}


def update_effects(rows: list[dict], ds: Dataset, as_of: dt.date, cfg: dict) -> int:
    """步驟 13：對有發送的列判定成效並回填（只改回填段）。回傳更新列數。"""
    n = 0
    for r in rows:
        st = r.get("send_status")
        if not st or st not in R.COUNTED:
            continue
        if r.get("effect_result") in (R.EFF_OK, R.EFF_NG):
            continue  # 已經判定的不再改（DATA-12：從觀察中改成有效或無效時才更新）
        exp = r["expiry_date"]
        e = judge_effect(r["judge_date"], r["member_id"], r["sent_trigger"], st, exp, ds, as_of, cfg)
        if (e["effect_result"], e["effect_due"]) != (r.get("effect_result"), r.get("effect_due")):
            r.update(e)
            n += 1
    return n
