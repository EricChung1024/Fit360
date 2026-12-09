"""步驟 13｜成效判定（EFF-01～EFF-08）。

as_of＝今天；資料只看到 as_of 前一天（昨天）。
- 生日／新會員／沉睡／到店減半：發送隔天起算 14 天內（含第 14 天）有打卡＝有效（EFF-01、EFF-04【待訪談】）
- 會籍到期：到期日（含當天）以前續約＝有效，判定日是到期日（EFF-05【待訪談】）
- 私教剩2堂：發送後 14 天內加購私教課，任何堂數都算（EFF-06）
- 判定日在昨天之後、也還沒回來 → 觀察中（EFF-02）；已經回來就直接算有效（EFF-07）
- 發送失敗不判定（EFF-08、FLOW-06）
"""
from __future__ import annotations

import datetime as dt

from . import rules as R
from .clean import Dataset

ONE = dt.timedelta(days=1)


def judge_effect(send_date: dt.date, member_id: str, trigger: str, status: str, expiry: dt.date | None,
                 ds: Dataset, as_of: dt.date, cfg: dict) -> dict:
    """回傳 {effect_due, effect_result, effect_basis}。"""
    if status not in R.COUNTED:
        return {"effect_due": None, "effect_result": "", "effect_basis": f"不判定（{status}）"}
    Y = as_of - ONE
    if not cfg.get("early_effective", True):
        # 只用來重現 EFF-09 的統整數字（不套 EFF-07）；正式一律套 EFF-07
        due_peek = expiry if trigger == "會籍到期" else send_date + dt.timedelta(days=cfg["eff_days"])
        if due_peek is not None and due_peek > Y:
            return {"effect_due": due_peek, "effect_result": R.EFF_WAIT, "effect_basis": ""}
    if trigger in R.VISIT_TYPE:
        due = send_date + dt.timedelta(days=cfg["eff_days"])
        v = ds.first_visit_between(member_id, send_date + ONE, min(due, Y))
        if v:
            return {"effect_due": due, "effect_result": R.EFF_OK, "effect_basis": f"{v:%m/%d} 到店"}
        return {"effect_due": due, "effect_result": R.EFF_WAIT if due > Y else R.EFF_NG, "effect_basis": ""}
    if trigger == "私教剩2堂":
        due = send_date + dt.timedelta(days=cfg["eff_days"])
        hit = [p for p in ds.purchases.get(member_id, []) if p["類型"] == "私教課" and send_date < p["日期"] <= min(due, Y)]
        if hit:
            return {"effect_due": due, "effect_result": R.EFF_OK, "effect_basis": f"{hit[0]['日期']:%m/%d} 加購 {hit[0]['單號']}"}
        return {"effect_due": due, "effect_result": R.EFF_WAIT if due > Y else R.EFF_NG, "effect_basis": ""}
    if trigger == "會籍到期":
        if expiry is None:
            return {"effect_due": None, "effect_result": "", "effect_basis": "找不到到期日，無法判定"}
        due = expiry
        hit = [p for p in ds.purchases.get(member_id, []) if p["類型"] == "續約" and send_date <= p["日期"] <= min(due, Y)]
        if hit:
            return {"effect_due": due, "effect_result": R.EFF_OK, "effect_basis": f"{hit[0]['日期']:%m/%d} 續約 {hit[0]['單號']}"}
        return {"effect_due": due, "effect_result": R.EFF_WAIT if due > Y else R.EFF_NG, "effect_basis": ""}
    return {"effect_due": None, "effect_result": "", "effect_basis": f"不認得的觸發：{trigger}"}
