"""流程（PRD 第 15 章步驟 1～17）：把規則程式、Supabase、LINE、Gemini 串起來。"""
from __future__ import annotations

import datetime as dt
import os
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import psycopg

from . import ai, db, line, report, settings
from . import rules as R
from .clean import Dataset, build_dataset, norm_id, to_date
from .data import FILES, check_file, guess_kind
from .engine import first_workday, judge_day, recheck
from .message import facts, validate, check_label
from .prelaunch import legacy_sends, recalc_month, update_effects as _update_effects

TZ = ZoneInfo("Asia/Taipei")
ONE = dt.timedelta(days=1)


class UserError(Exception):
    """要讓使用者看到的錯誤。"""


# ---------- 設定與「今天」（NFR-02） ----------

def config() -> dict:
    return settings.load(db.get_settings())


def today(cfg: dict | None = None) -> dt.date:
    cfg = cfg or config()
    if cfg.get("today"):
        return dt.date.fromisoformat(cfg["today"])
    return dt.datetime.now(TZ).date()


# ---------- 資料 ----------

def line_consent_rows(D: dt.date) -> list[dict]:
    return [{"會員編號": r["member_id"], "日期": r["date"].isoformat(), "動作": r["action"], "來源": r["source"]}
            for r in db.q("select * from consent_line where date <= %s order by id", (D,))]


def dataset(D: dt.date) -> tuple[Dataset, dict, dict]:
    files, info = db.snapshot_files_for(D)
    missing = [FILES[k]["label"] for k in ("members", "checkins", "purchases", "pt", "consent", "staff") if k not in files]
    if missing:
        raise UserError("還沒有上傳：" + "、".join(missing))
    return build_dataset(files, line_consent_rows(D)), files, info


def all_sends(files: dict) -> list[dict]:
    """七天限制與成效的依據：系統發送紀錄＋上線前發送紀錄（只補系統沒有的日期，DATA-13）。"""
    sys_rows = db.q("select send_date, member_id, branch, trigger, status, source from send_log")
    out = [{"date": r["send_date"], "member_id": r["member_id"], "trigger": r["trigger"], "status": r["status"], "source": r["source"]} for r in sys_rows]
    have = {(s["date"], s["member_id"]) for s in out}
    if files.get("legacy_sends"):
        sys_dates = {r["send_date"] for r in sys_rows if r["source"] == R.SRC_SYSTEM}
        first_sys = min(sys_dates) if sys_dates else None
        for s in legacy_sends(files["legacy_sends"]):
            if (s["date"], s["member_id"]) not in have and (first_sys is None or s["date"] < first_sys):
                out.append(s)
    return out


def stale_warnings(info: dict, D: dt.date) -> list[str]:
    """DATA-07 第 2 點：最後日期比昨天舊 → 畫面警告，不是確認點（AC-10）。"""
    Y = D - ONE
    out: list = []
    for k in ("checkins", "purchases", "pt", "consent", "legacy_sends"):
        r = info.get(k)
        if r and r["last_date"] and r["last_date"] < Y:
            if k == "consent":
                continue  # 同意紀錄是有異動才有一筆，最後日期舊是正常的
            out.append((FILES[k]["label"], r["last_date"]))
    # AC-10：「會籍購買紀錄、發送紀錄只到 10/31」——同一天的合併成一句
    by_day: dict = {}
    for label, d in out:
        by_day.setdefault(d, []).append(label)
    return [f"{'、'.join(v)}只到 {d.month}/{d.day}" for d, v in sorted(by_day.items())]


# ---------- 步驟 1～2：上傳 ----------

def upload(items: list[tuple[str, bytes]], user: dict) -> dict:
    T = today()
    found, errors = {}, []
    for name, raw in items:
        if not raw:
            continue
        k = guess_kind(name)
        if not k:
            errors.append(f"看不出「{name}」是哪一份檔案，檔名要包含：" + "、".join(v["label"] for v in FILES.values()))
            continue
        chk = check_file(k, raw)
        if chk.missing_cols:
            errors.append(f"{FILES[k]['label']} 少了欄位：{'、'.join(chk.missing_cols)}")
            continue
        found[k] = (name, raw, chk)
    if errors:
        # 確認點①：欄位名稱對不上 → 停止並通知專員，不硬算（DATA-07、FLOW-07）
        db.log("上傳", "停止", "；".join(errors), T, user["name"])
        notify_role("行銷專員", f"【會員關懷系統】{T:%m/%d} 資料檔有問題，名單沒有產生：" + "；".join(errors))
        return {"ok": False, "errors": errors}
    with db.conn() as c:
        for k, (name, raw, chk) in found.items():
            db.save_snapshot_file(c, T, k, name, raw, chk.rows, to_date(chk.last_date), user["name"])
    db.log("上傳", "完成", "、".join(f"{FILES[k]['label']} {v[2].rows} 列" for k, v in found.items()), T, user["name"])
    db.purge_old_snapshots(T)
    return {"ok": True, "files": [FILES[k]["label"] for k in found]}


# ---------- 步驟 2～7：每日名單 ----------

def run_daily(D: dt.date | None = None, user: dict | None = None) -> dict:
    cfg = config()
    D = D or today(cfg)
    who = (user or {}).get("name", "系統")
    if db.one("select 1 from judge_rows where judge_date=%s and judge_mode=%s limit 1", (D, R.MODE_DAILY)):
        return {"ok": True, "already": True, "message": f"{D:%m/%d} 的名單已經產生過了（判斷段產生後不改，DATA-12）"}
    ds, files, info = dataset(D)
    snap = db.latest_snapshot_date(D)
    sends = all_sends(files)
    with db.conn() as c:
        # 步驟 8｜前幾天沒人確認 → 回填「未確認」，不補發（FLOW-04）
        c.execute("""update judge_rows set backfill_reason=%s, staff_action='未確認'
                     where judge_date < %s and can_send='是' and send_status is null and staff_action is null
                       and backfill_reason is null and judge_mode=%s""", (R.B_UNCONFIRMED, D, R.MODE_DAILY))
        # 步驟 2｜漏上傳的日期補產生判斷表，可發的記「當天未上傳資料」，不補發（DATA-14）
        last = c.execute("select max(judge_date) d from judge_rows where judge_mode in (%s,%s) and judge_date < %s",
                         (R.MODE_DAILY, R.MODE_BACKFILL, D)).fetchone()["d"]
        filled = 0
        if last:
            x = last + ONE
            while x < D:
                rows = judge_day(x, ds, sends, cfg, mode=R.MODE_BACKFILL, snapshot_date=snap)
                for r in rows:
                    if r["can_send"] == "是":
                        r["backfill_reason"] = R.B_NO_UPLOAD
                db.insert_judge_rows(c, rows)
                filled += 1
                x += ONE
        # 步驟 3｜資料異常 → 隔離清單（確認點①）
        for a in ds.anomalies:
            c.execute("""insert into quarantine (judge_date, member_id, branch, problem, raw) values (%s,%s,%s,%s,%s)
                         on conflict do nothing""", (D, a["會員編號"], a["分館"], a["問題"], db.jsonb(a["原始值"])))
        # 步驟 4～6｜判斷段
        rows = judge_day(D, ds, sends, cfg, mode=R.MODE_DAILY, snapshot_date=snap)
        for r in rows:
            if r["consent_same_day_multi"] == "是" and r["triggers"]:
                c.execute("""insert into quarantine (judge_date, member_id, branch, problem) values (%s,%s,%s,%s)
                             on conflict do nothing""", (D, r["member_id"], r["branch"], "同一天有多筆同意或退訂（CON-03）"))
        db.insert_judge_rows(c, rows)
    # 步驟 7｜可發的會員由 AI 產生建議文案
    can = [r for r in rows if r["can_send"] == "是"]
    generate_drafts(D, [r["member_id"] for r in can], ds=ds, cfg=cfg)
    warn = stale_warnings(info, D)
    unbound = sum(r["line_bound"] == "否" for r in can)
    msg = f"今天可發 {len(can)} 人，其中 {unbound} 人未綁定、需要人工傳送"
    if filled:
        msg += f"；補產生漏掉的 {filled} 天"
    if ds.anomalies:
        msg += f"；資料異常 {len(ds.anomalies)} 位，請到「待處理」確認"
    db.log("每日名單", "完成", msg + ("；警告：" + "、".join(warn) if warn else ""), D, who)
    update_effects(D, ds=ds, cfg=cfg)
    notify_role("行銷專員", f"【會員關懷系統】{D:%m/%d} 名單已產生：{msg}。請在發送前確認每一則文案：{app_url('/')}")
    monthly_if_due(D, cfg=cfg)
    return {"ok": True, "message": msg, "warnings": warn}


def generate_drafts(D: dt.date, member_ids: list[str], *, ds: Dataset | None = None, cfg: dict | None = None, force=False):
    """MSG-11、MSG-12：產生後就保存；force＝專員按「重新產生」。"""
    cfg = cfg or config()
    ds = ds or dataset(D)[0]
    have = {r["member_id"] for r in db.q("select member_id from drafts where judge_date=%s", (D,))}
    todo = [m for m in member_ids if force or m not in have]
    sel = {r["member_id"]: r["selected_trigger"] for r in db.q(
        "select member_id, selected_trigger from judge_rows where judge_date=%s and can_send='是'", (D,))}
    todo = [m for m in todo if m in sel]

    def one(mid):
        f = facts(ds.by_id[mid], sel[mid], cfg["offers"])
        return mid, sel[mid], ai.write_message(f, cfg)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(one, todo))
    with db.conn() as c:
        for mid, trig, w in results:
            c.execute("""insert into drafts (judge_date, member_id, trigger, text, ai_text, source, note, check_result)
                         values (%s,%s,%s,%s,%s,%s,%s,%s)
                         on conflict (judge_date, member_id) do update set text=excluded.text, ai_text=excluded.ai_text,
                           source=excluded.source, note=excluded.note, check_result=excluded.check_result, generated_at=now()""",
                      (D, mid, trig, w["text"], w["ai_text"], w["source"], w["note"], w["check"]))
            ai_col = w["ai_text"] if w["source"] == "AI" else f"{w['ai_text']}（已改用範本）"
            db.update_backfill(c, D, mid, ai_draft=ai_col)


# ---------- 步驟 8～11：確認與發送 ----------

def confirm(D: dt.date, actions: list[dict], user: dict) -> list[dict]:
    """actions: [{member_id, action: confirm|edit|remove, text, reason}]

    FLOW-02～FLOW-05、CON-06、PRI-05、MSG-10、SEND-01、SEND-02、FLOW-06。
    """
    if user["role"] != "行銷專員":
        raise UserError("只有行銷專員可以確認並發送（PERM-04）")
    cfg = config()
    if D != today(cfg):
        raise UserError("只能確認今天的名單；沒確認的名單不補發（FLOW-04）")
    ds, files, _ = dataset(D)  # FLOW-05：用發送當下已讀入的最新資料
    left = line.quota_left()
    results = []
    for a in actions:
        mid = norm_id(a["member_id"])
        with db.conn() as c:
            r = c.execute("select * from judge_rows where judge_date=%s and member_id=%s for update", (D, mid)).fetchone()
            d = c.execute("select * from drafts where judge_date=%s and member_id=%s", (D, mid)).fetchone()
            if not r or r["can_send"] != "是" or not d:
                results.append({"member_id": mid, "ok": False, "msg": "這位會員今天不在可發名單"})
                continue
            if r["staff_action"] or r["send_status"]:
                results.append({"member_id": mid, "ok": False, "msg": f"已經處理過（{r['send_status'] or r['staff_action']}）"})
                continue
            if a["action"] == "remove":
                reason = (a.get("reason") or "").strip()
                if not reason:
                    results.append({"member_id": mid, "ok": False, "msg": "移除要填原因（PRI-05）"})
                    continue
                db.update_backfill(c, D, mid, staff_action="移除", remove_reason=reason, confirmed_by=user["name"],
                                   backfill_reason=R.B_REMOVED, edited="否")
                results.append({"member_id": mid, "ok": True, "msg": "已移除，不算發過（CON-06）"})
                continue
            text = d["text"]
            action = "確認"
            new = (a.get("text") or "").strip()
            if new and new != text:
                f = facts(ds.by_id[mid], r["selected_trigger"], cfg["offers"])
                probs = validate(new, f, cfg["offers"], cfg["health_words"])
                if probs:  # MSG-10：不符合就擋下，不開放繞過
                    results.append({"member_id": mid, "ok": False, "msg": "修改後的文案沒通過：" + "；".join(probs)})
                    continue
                text, action = new, "修改"
            # 步驟 9｜發送前再檢查一次資格（FLOW-05）
            sends = all_sends(files)
            why = recheck(mid, D, ds, sends, cfg)
            if why:
                db.update_backfill(c, D, mid, staff_action=action, confirmed_by=user["name"], precheck_result=f"擋下（{why}）",
                                   backfill_reason=why, edited="是" if action == "修改" else "否")
                results.append({"member_id": mid, "ok": False, "msg": f"發送前檢查擋下：{why}"})
                continue
            # 步驟 10｜有綁定就推播，沒綁定只記錄（SEND-01）
            uid = ds.line_map.get(mid)
            fail = ""
            if not uid:
                st = R.S_UNBOUND
            elif left is not None and left <= 0:
                st, fail = R.S_FAILED, "當月額度不足"
            else:
                ok, fail = line.push(uid, text, retry_key=None)
                st = R.S_SENT if ok else R.S_FAILED
                if ok and left is not None:
                    left -= 1
            try:
                c.execute("""insert into send_log (send_date, member_id, branch, trigger, message, status, confirmed_by, sent_at, fail_reason, source)
                             values (%s,%s,%s,%s,%s,%s,%s,now(),%s,%s)""",
                          (D, mid, r["branch"], r["selected_trigger"], text, st,
                           user["name"], fail or None, R.SRC_SYSTEM))
            except psycopg.errors.UniqueViolation:
                c.rollback()
                results.append({"member_id": mid, "ok": False, "msg": "今天已經發過，不重複發送（FLOW-06）"})
                continue
            # 步驟 11｜同一步驟回填判斷表
            db.update_backfill(c, D, mid, staff_action=action, confirmed_by=user["name"], precheck_result="通過",
                               send_source=R.SRC_SYSTEM, sent_trigger=r["selected_trigger"], send_status=st,
                               edited="是" if action == "修改" else "否")
            results.append({"member_id": mid, "ok": st != R.S_FAILED, "msg": st + (f"（{fail}）" if fail else "")})
    db.log("確認發送", "完成", f"{len(actions)} 筆：" + "、".join(f"{x['member_id']} {x['msg']}" for x in results)[:900], D, user["name"])
    return results


def mark_manual(D: dt.date, member_ids: list[str], user: dict) -> int:
    """步驟 12｜人工發送：只能在當天名單上標記，隔天新名單前截止（SEND-05、SEND-06）。"""
    if user["role"] != "行銷專員":
        raise UserError("只有行銷專員可以標記人工發送")
    latest = db.one("select max(judge_date) d from judge_rows where judge_mode=%s", (R.MODE_DAILY,))["d"]
    if D != latest:
        raise UserError("人工發送只能在當天名單上標記；隔天產生新名單後就截止（SEND-06）")
    n = 0
    with db.conn() as c:
        for mid in member_ids:
            cur = c.execute("""update send_log set status=%s, manual_marked_by=%s, manual_marked_at=now()
                               where send_date=%s and member_id=%s and status=%s""", (R.S_MANUAL, user["name"], D, mid, R.S_UNBOUND))
            if cur.rowcount:
                db.update_backfill(c, D, mid, send_status=R.S_MANUAL)
                n += 1
    return n


# ---------- 步驟 13：成效 ----------

def update_effects(as_of: dt.date, *, ds: Dataset | None = None, cfg: dict | None = None) -> int:
    cfg = cfg or config()
    ds = ds or dataset(as_of)[0]
    rows = db.q("""select judge_date, member_id, expiry_date, sent_trigger, send_status, effect_result, effect_due
                   from judge_rows where send_status = any(%s) and coalesce(effect_result,'') not in (%s,%s)""",
                (list(R.COUNTED), R.EFF_OK, R.EFF_NG))
    before = {(r["judge_date"], r["member_id"]): (r["effect_result"], r["effect_due"]) for r in rows}
    _update_effects(rows, ds, as_of, cfg)
    n = 0
    with db.conn() as c:
        for r in rows:
            if (r.get("effect_result"), r.get("effect_due")) != before[(r["judge_date"], r["member_id"])]:
                db.update_backfill(c, r["judge_date"], r["member_id"], effect_result=r["effect_result"],
                                   effect_due=r["effect_due"], effect_basis=r["effect_basis"])
                n += 1
    return n


# ---------- 步驟 17：上線前月份 ----------

def run_prelaunch(month: str, user: dict) -> dict:
    cfg = config()
    T = today(cfg)
    if db.one("select 1 from judge_rows where judge_mode=%s and to_char(judge_date,'YYYY-MM')=%s limit 1", (R.MODE_RECALC, month)):
        return {"ok": True, "already": True, "message": f"{month} 已經重算過了"}
    ds, files, _ = dataset(T)
    if not files.get("legacy_sends"):
        raise UserError("請先上傳上線前的發送紀錄（發送紀錄_1001-1031.csv）")
    snap = db.latest_snapshot_date(T)
    sends = legacy_sends(files["legacy_sends"])
    res = recalc_month(month, ds, sends, cfg, T, snapshot_date=snap)
    with db.conn() as c:
        db.insert_judge_rows(c, res["rows"])
        for s in res["sends"]:
            c.execute("""insert into send_log (send_date, member_id, branch, trigger, message, status, confirmed_by, source)
                         values (%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing""",
                      (s["date"], s["member_id"], s["branch"], s["trigger"], s["message"], s["status"], s["confirmed_by"], R.SRC_PRELAUNCH))
    pre = {"wrong": res["wrong"], "missed": res["missed"]}
    db.set_setting(f"prelaunch_{month}", pre, user["name"])
    db.log("上線前重算", "完成", f"{month}：發送 {len(res['sends'])} 則、錯發 {res['wrong']}、漏發 {res['missed']} 人次", T, user["name"])
    monthly(month, T, user, notify=False)
    return {"ok": True, "message": f"{month} 重算完成：實際發送 {len(res['sends'])} 則，錯發 {sum(res['wrong'].values())} 則，依規則可發、實際未發 {res['missed']} 人次"}


# ---------- 步驟 14：月報 ----------

def month_rows(month: str) -> list[dict]:
    return db.q("select * from judge_rows where to_char(judge_date,'YYYY-MM')=%s order by judge_date, member_id", (month,))


def monthly(month: str, as_of: dt.date, user: dict | None = None, notify: bool = True) -> dict:
    cfg = config()
    update_effects(as_of, cfg=cfg)
    rows = month_rows(month)
    if not rows:
        raise UserError(f"{month} 沒有判斷表資料")
    snap = db.latest_snapshot_date(as_of)
    ds, _, _ = dataset(as_of)
    pre = db.get_settings().get(f"prelaunch_{month}")
    out = {}
    for scope in [None] + ds.branches:
        rep = report.build(rows, month=month, as_of=as_of, branches=ds.branches, branch=scope, snapshot_date=snap, prelaunch=pre)
        obs = ai.write_observations(report.tables_text(rep))
        name = scope or "全館"
        db.x("""insert into monthly_reports (month, scope, as_of, snapshot_date, payload, observations, obs_ok)
                values (%s,%s,%s,%s,%s,%s,%s) on conflict (month, scope) do update set as_of=excluded.as_of,
                snapshot_date=excluded.snapshot_date, payload=excluded.payload, observations=excluded.observations,
                obs_ok=excluded.obs_ok, created_at=now()""", (month, name, as_of, snap, db.jsonb(rep), obs["text"], obs["ok"]))
        out[name] = rep
    db.log("月報", "完成", f"{month} 全館與 {len(ds.branches)} 個分館", as_of, (user or {}).get("name", "系統"))
    if notify:
        # RPT-12：用需要登入的網頁連結交付，LINE 通知主管與店長
        notify_role("行銷主管", f"【會員關懷系統】{month} 月報（全館）已完成：{app_url('/reports/' + month)}")
        for b in ds.branches:
            notify_role("店長", f"【會員關懷系統】{month} {b} 月報已完成：{app_url('/reports/' + month + '?branch=' + b)}", branch=b)
    return out


def monthly_if_due(D: dt.date, cfg: dict | None = None):
    """RPT-01、RPT-12：每月第一個上班日出上個月的月報。"""
    cfg = cfg or config()
    if D != first_workday(D.year, D.month, cfg["_holidays"]):
        return
    month = (D.replace(day=1) - ONE).strftime("%Y-%m")
    if db.one("select 1 from monthly_reports where month=%s and scope='全館'", (month,)):
        return
    if db.one("select 1 from judge_rows where to_char(judge_date,'YYYY-MM')=%s limit 1", (month,)):
        monthly(month, D)


# ---------- 步驟 15～16：LINE 封鎖／解除封鎖 ----------

def handle_line_events(events: list[dict]) -> None:
    """CON-07、CON-08。會員回覆「退訂」自動處理屬於第二階段（EXT-01），這版只記下來列給專員。"""
    if not events:
        return
    files, _ = db.snapshot_files_for(dt.date(2999, 1, 1))
    from .data import parse_csv
    uid2mem = {}
    if files.get("line"):
        for r in parse_csv(files["line"]):
            if r.get("類型") == "會員" and r.get("LINE userId"):
                uid2mem[r["LINE userId"].strip()] = norm_id(r["編號"])
    for e in events:
        day = dt.datetime.fromtimestamp(e["timestamp_ms"] / 1000, TZ).date() if e["timestamp_ms"] else dt.datetime.now(TZ).date()
        with db.conn() as c:
            if e["webhook_event_id"] and c.execute("select 1 from line_events where webhook_event_id=%s", (e["webhook_event_id"],)).fetchone():
                continue  # LINE 重送的同一個事件
            mid = uid2mem.get(e["user_id"])
            result = ""
            if not mid:
                result = "不在綁定對照表（可用這個 userId 綁定測試會員）"
            elif e["event"] == "unfollow":
                before = consent_before_block(c, mid, files)
                c.execute("""insert into consent_line (member_id, date, action, source, before_status, line_user_id)
                             values (%s,%s,%s,%s,%s,%s)""", (mid, day, R.A_UNSUB, R.SRC_LINE_BLOCK, before, e["user_id"]))
                result = f"{mid} 封鎖，記退訂（封鎖前：{before or '無紀錄'}）"
            elif e["event"] == "follow" and e["unblocked"]:
                # CON-08：恢復成「不算 LINE 封鎖那幾筆，當下最新一筆」；封鎖期間會員系統有新紀錄就以那筆為準
                restore = consent_before_block(c, mid, files)
                before = restore
                c.execute("""insert into consent_line (member_id, date, action, source, before_status, line_user_id)
                             values (%s,%s,%s,%s,%s,%s)""", (mid, day, restore or R.A_DISAGREE, R.SRC_LINE_UNBLOCK, before, e["user_id"]))
                result = f"{mid} 解除封鎖，恢復為「{restore or '不同意行銷'}」"
            elif e["event"] == "message":
                result = f"{mid} 傳來訊息" + ("（回覆退訂，請專員處理；自動處理屬第二階段 EXT-01）" if "退訂" in e["text"] else "")
            else:
                result = f"略過（{e['event']}）"
            c.execute("""insert into line_events (webhook_event_id, event, line_user_id, unblocked, text, result)
                         values (%s,%s,%s,%s,%s,%s)""", (e["webhook_event_id"] or None, e["event"], e["user_id"], e["unblocked"], e["text"], result))


def consent_before_block(c, mid: str, files: dict) -> str:
    """不算 LINE 封鎖那幾筆，當下最新一筆的狀態（CON-08）。"""
    from .data import parse_csv
    rows = []
    for i, r in enumerate(parse_csv(files.get("consent", b"")) if files.get("consent") else []):
        if norm_id(r["會員編號"]) == mid and to_date(r["日期"]):
            rows.append((to_date(r["日期"]), i, r["動作"]))
    for j, r in enumerate(c.execute("select date, action, source from consent_line where member_id=%s order by id", (mid,)).fetchall()):
        if r["source"] != R.SRC_LINE_BLOCK:
            rows.append((r["date"], 10_000_000 + j, r["action"]))
    rows.sort()
    return rows[-1][2] if rows else ""


# ---------- 通知 ----------

def app_url(path: str) -> str:
    return os.environ.get("APP_URL", "").rstrip("/") + path


def notify_role(role: str, text: str, branch: str | None = None) -> int:
    """SEND-04：綁定對照表裡的人員 LINE 收「待確認通知」與「月報」。依職務，不寫死人名（PERM-03）。"""
    try:
        files, _ = db.snapshot_files_for(dt.date(2999, 1, 1))
    except Exception:  # noqa: BLE001
        return 0
    if not files.get("staff") or not files.get("line"):
        return 0
    from .data import parse_csv, parse_staff_xlsx
    staff = parse_staff_xlsx(files["staff"])["人員"]
    uid = {norm_id(r["編號"]): r["LINE userId"].strip() for r in parse_csv(files["line"]) if r.get("類型") == "人員" and r.get("LINE userId")}
    n = 0
    for s in staff:
        if s.get("職務") == role and (branch is None or s.get("所屬") == branch) and uid.get(norm_id(s["人員編號"])):
            ok, _ = line.push(uid[norm_id(s["人員編號"])], text)
            n += ok
    return n


# ---------- 查詢：某會員為什麼沒收到（PAIN-04、AC-13） ----------

def member_day(mid: str, D: dt.date) -> dict | None:
    return db.one("select * from judge_rows where member_id=%s and judge_date=%s", (norm_id(mid), D))
