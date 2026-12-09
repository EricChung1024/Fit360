"""步驟 14｜月報（RPT-01～RPT-13、16.5）。全部由程式從每日判斷表計算，AI 只寫三點觀察。

月報不放會員姓名、手機、會員編號，只放彙總數字（RPT-03、RPT-04、NFR-03）。
"""
from __future__ import annotations

import datetime as dt

from . import rules as R

BACKFILL_REASONS = [R.B_REMOVED, R.B_UNCONFIRMED, "發送前檢查擋下", R.B_NO_UPLOAD, R.B_PRE_MISSED]
REASON_COLS = R.REASON_ORDER + BACKFILL_REASONS


def rate(ok: int, judged: int) -> str:
    """成效率＝有效 ÷ 已判定；沒有已判定的結果寫「不適用」（EFF-02、RPT-12）。"""
    return f"{ok / judged * 100:.1f}%" if judged else "不適用"


def _eff(rows: list[dict]) -> dict:
    ok = sum(r["effect_result"] == R.EFF_OK for r in rows)
    ng = sum(r["effect_result"] == R.EFF_NG for r in rows)
    wait = sum(r["effect_result"] == R.EFF_WAIT for r in rows)
    return {"發送數": len(rows), "有效": ok, "無效": ng, "觀察中": wait, "已判定": ok + ng, "成效率": rate(ok, ok + ng)}


def sent_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r.get("send_status") in R.COUNTED]


def not_sent_reason(r: dict) -> str:
    """這個人這一天的沒發原因（RPT-10：一人一天算 1 人次）。有發的人回傳空字串。"""
    if not r["triggers"] or r.get("send_status") in R.COUNTED:
        return ""
    if r["reason"]:
        return r["reason"]
    br = r.get("backfill_reason") or ""
    if br in BACKFILL_REASONS:
        return br
    if br:
        return "發送前檢查擋下"  # 發送前檢查擋下時，回填的是實際原因（FLOW-05）
    if r.get("send_status") == R.S_FAILED:
        return ""  # 發送失敗另外列
    return R.B_UNCONFIRMED if r["can_send"] == "是" else ""


def build(rows: list[dict], *, month: str, as_of: dt.date, branches: list[str], branch: str | None = None,
          snapshot_date: dt.date | None = None, prelaunch: dict | None = None) -> dict:
    """rows：該月每一天的判斷表列（判斷段＋回填段）。branch：給店長的分館版（RPT-05、PERM-02）。"""
    scope = [r for r in rows if r["judge_date"].strftime("%Y-%m") == month and (branch is None or r["branch"] == branch)]
    keys = [branch] if branch else branches
    sent = sent_rows(scope)
    out: dict = {"month": month, "as_of": as_of, "branch": branch or "全館", "snapshot_date": snapshot_date}
    # 主表：觸發 × 分館（16.5）
    out["by_trigger"] = [{"關懷類型": t, **_eff([r for r in sent if r["sent_trigger"] == t])} for t in R.TRIGGERS]
    out["by_trigger"].append({"關懷類型": "合計", **_eff(sent)})
    out["by_branch"] = [{"分館": b, **_eff([r for r in sent if r["branch"] == b])} for b in keys]
    out["matrix"] = [{"分館": b, "關懷類型": t, **_eff([r for r in sent if r["branch"] == b and r["sent_trigger"] == t])}
                     for b in keys for t in R.TRIGGERS]
    # 依發送狀態拆分（EFF-08）
    statuses = [R.S_SENT, R.S_MANUAL, R.S_UNBOUND]
    out["by_status"] = [{"發送狀態": s, **_eff([r for r in sent if r["send_status"] == s])} for s in statuses]
    out["failed"] = sum(r.get("send_status") == R.S_FAILED for r in scope)
    # 沒發原因表：原因 × 分館，人次與不重複人數（RPT-10）
    table = []
    for b in keys + ["合計"]:
        line = {"分館": b}
        sub = scope if b == "合計" else [r for r in scope if r["branch"] == b]
        tot_n, tot_people = 0, set()
        for c in REASON_COLS:
            hit = [r for r in sub if not_sent_reason(r) == c]
            line[c] = {"人次": len(hit), "人數": len({r["member_id"] for r in hit})}
            tot_n += len(hit)
            tot_people |= {r["member_id"] for r in hit}
        line["小計"] = {"人次": tot_n, "人數": len(tot_people)}
        # 優先順序較低：選定那種有發，其他種另外列筆數（RPT-10）
        line["優先順序較低"] = sum(len([t for t in r["lower_triggers"].split(",") if t]) for r in sub if r["lower_triggers"])
        table.append(line)
    out["reasons"] = table
    out["reason_cols"] = [c for c in REASON_COLS if any(line[c]["人次"] for line in table)] or R.REASON_ORDER
    trig_rows = [r for r in scope if r["triggers"]]
    sent_trig = [r for r in sent if r["triggers"] and not (r.get("mismatch") or "").startswith("錯發：不該發")]
    out["counts"] = {
        "符合人次": len(trig_rows),
        "發出": len(sent_trig),
        "沒發": table[-1]["小計"]["人次"],
        "綁定人數": len({r["member_id"] for r in scope if r["line_bound"] == "是"}),
        "會員數": len({r["member_id"] for r in scope}),
    }
    notes = [
        f"期間：{month} 整月（依發送日）；成效計算基準日 {as_of:%Y-%m-%d}，資料看到前一天。",
        f"使用的資料快照：{snapshot_date:%Y-%m-%d}。" if snapshot_date else "使用的資料快照：未記錄。",
        "有效的定義：生日、新會員、沉睡、到店減半＝發送隔天起 14 天內有到店；會籍到期＝到期日（含當天）以前續約；私教剩2堂＝14 天內加購私教課。",
        "成效率＝有效 ÷ 已判定。判定日還沒到的記「觀察中」，不算進成效率；判定日前已經回來的直接算有效。",
        "發送數包含「未綁定」與「人工發送」；「發送失敗」不算發送，也不算成效。",
        "沒發原因一人一天算 1 人次，記他當天第一個成立的原因；「優先順序較低」另外列筆數。",
        "所有數字由程式依固定規則計算，不是 AI 估算。本月報不含會員姓名、手機與會員編號。",
    ]
    if prelaunch:
        notes.append("本月是上線前月份：判斷依規則重算，發送依實際發送紀錄。全部為上線前人工發送，沒有推播與未綁定可比較。")
        w = prelaunch.get("wrong", {})
        notes.append(f"錯發 {w.get('不該發', 0) + w.get('觸發不同', 0)} 則（不該發 {w.get('不該發', 0)}、觸發不同 {w.get('觸發不同', 0)}），"
                     f"已算進發送數與成效；依規則可發、實際未發 {prelaunch.get('missed', 0)} 人次，請企業自行核對。")
        out["prelaunch"] = prelaunch
    if len([r for r in sent if r["send_status"] == R.S_SENT]) < 30:
        notes.append("已綁定 LINE 的推播樣本太少，推播組的成效率不具參考價值（EFF-08）。")
    out["notes"] = notes
    return out


def tables_text(rep: dict) -> str:
    """給 AI 的彙總表文字：只有數字與類別，沒有任何會員資料（RPT-06）。"""
    lines = [f"月份 {rep['month']}，範圍 {rep['branch']}"]
    lines.append("【依關懷類型】關懷類型｜發送數｜有效｜無效｜觀察中｜已判定｜成效率")
    lines += [f"{r['關懷類型']}｜{r['發送數']}｜{r['有效']}｜{r['無效']}｜{r['觀察中']}｜{r['已判定']}｜{r['成效率']}" for r in rep["by_trigger"]]
    lines.append("【依分館】分館｜發送數｜有效｜無效｜觀察中｜已判定｜成效率")
    lines += [f"{r['分館']}｜{r['發送數']}｜{r['有效']}｜{r['無效']}｜{r['觀察中']}｜{r['已判定']}｜{r['成效率']}" for r in rep["by_branch"]]
    lines.append("【沒發原因（人次）】分館｜" + "｜".join(rep["reason_cols"]))
    lines += [r["分館"] + "｜" + "｜".join(str(r[c]["人次"]) for c in rep["reason_cols"]) for r in rep["reasons"]]
    return "\n".join(lines)
