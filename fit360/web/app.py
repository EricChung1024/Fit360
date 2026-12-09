"""Cloud Run 上的網頁：登入、今日確認、上傳、查會員、成效、月報、待處理、設定、LINE webhook（TECH-02）。"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
from pathlib import Path

import httpx
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from .. import db, line, pdf, report, service
from .. import rules as R
from ..clean import norm_id
from ..data import FILES

HERE = Path(__file__).parent
app = FastAPI(title="超派健身聚樂館 會員關懷系統", docs_url=None, redoc_url=None)
if not os.environ.get("SESSION_SECRET") and os.environ.get("DEV_LOGIN") != "1":
    raise RuntimeError("請設定 SESSION_SECRET（一串隨機文字，用來簽登入 cookie）")
app.add_middleware(SessionMiddleware, secret_key=os.environ.get("SESSION_SECRET", "dev-only-secret"),
                   https_only=os.environ.get("DEV_LOGIN") != "1", max_age=8 * 3600, same_site="lax")
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
T = Jinja2Templates(directory=HERE / "templates")
WEEK = "一二三四五六日"
T.env.filters["zhdate"] = lambda d: f"{d.year} 年 {d.month} 月 {d.day} 日（{WEEK[d.weekday()]}）" if d else ""
T.env.filters["md"] = lambda d: f"{d.month}/{d.day}" if d else "—"

ROLES_PAGES = {
    "行銷專員": ["today", "upload", "member", "effects", "reports", "todo", "settings"],
    "行銷主管": ["member", "effects", "reports", "settings", "users"],
    "店長": ["member", "effects", "reports"],
    "系統維護者": ["upload", "member", "effects", "reports", "todo", "settings", "users"],
}
NAV = [("today", "/", "今日名單"), ("upload", "/upload", "上傳資料"), ("member", "/member", "查會員"),
       ("effects", "/effects", "成效明細"), ("reports", "/reports", "月報"), ("todo", "/todo", "待處理"),
       ("settings", "/settings", "設定"), ("users", "/users", "帳號")]


class Redirect(Exception):
    def __init__(self, url):
        self.url = url


@app.exception_handler(Redirect)
async def _redir(_, e: Redirect):
    return RedirectResponse(e.url, status_code=303)


@app.exception_handler(service.UserError)
async def _usererr(request: Request, e: service.UserError):
    return page(request, "message.html", {"title": "沒辦法完成", "text": str(e)}, status=400)


def current_user(request: Request, need: str | None = None) -> dict:
    email = request.session.get("email")
    if not email:
        raise Redirect("/login")
    u = db.one("select * from app_users where email=%s", (email,))
    if not u:
        request.session.clear()
        raise Redirect("/login?e=nouser")
    if need and need not in ROLES_PAGES.get(u["role"], []):
        raise Redirect(home_of(u))
    return u


def home_of(u: dict) -> str:
    return "/" if u["role"] == "行銷專員" else "/reports"


def page(request: Request, name: str, ctx: dict, status: int = 200, user: dict | None = None):
    u = user or ctx.get("user")
    cfg = service.config()
    base = {"request": request, "user": u, "today": service.today(cfg),
            "nav": [n for n in NAV if u and n[0] in ROLES_PAGES.get(u["role"], [])], "path": request.url.path}
    return T.TemplateResponse(request, name, {**base, **ctx}, status_code=status)


# ---------- 登入（Supabase Auth；PERM-01～PERM-03） ----------

@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request, e: str = ""):
    dev = os.environ.get("DEV_LOGIN") == "1"
    users = db.q("select * from app_users order by staff_id") if dev else []
    err = {"nouser": "這個帳號還沒有設定職務，請找系統維護者在「帳號」頁加入。", "bad": "帳號或密碼不對。"}.get(e, "")
    return page(request, "login.html", {"dev": dev, "users": users, "error": err})


@app.post("/login")
def login(request: Request, email: str = Form(""), password: str = Form("")):
    email = email.strip().lower()
    if os.environ.get("DEV_LOGIN") == "1" and not password:
        request.session["email"] = email
        return RedirectResponse("/", status_code=303)
    url, key = os.environ.get("SUPABASE_URL", ""), os.environ.get("SUPABASE_ANON_KEY", "")
    try:
        r = httpx.post(f"{url}/auth/v1/token?grant_type=password", headers={"apikey": key},
                       json={"email": email, "password": password}, timeout=10)
    except httpx.HTTPError:
        return RedirectResponse("/login?e=bad", status_code=303)
    if r.status_code != 200:
        return RedirectResponse("/login?e=bad", status_code=303)
    request.session["email"] = (r.json().get("user") or {}).get("email", email).lower()
    request.session["at"] = int(time.time())
    u = db.one("select * from app_users where email=%s", (request.session["email"],))
    return RedirectResponse(home_of(u) if u else "/login?e=nouser", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# ---------- 今日名單（16.1；確認點②） ----------

@app.get("/", response_class=HTMLResponse)
def today_page(request: Request):
    u = current_user(request)
    if u["role"] != "行銷專員":
        raise Redirect(home_of(u))
    D = service.today()
    rows = db.q("""select j.*, d.text, d.source draft_source, d.note draft_note, d.check_result, s.status log_status, s.fail_reason
                   from judge_rows j left join drafts d using (judge_date, member_id)
                   left join send_log s on s.send_date=j.judge_date and s.member_id=j.member_id
                   where j.judge_date=%s and j.triggers <> '' order by (j.can_send='是') desc, j.branch, j.member_id""", (D,))
    names = {}
    warn = []
    if rows:
        ds, files, info = service.dataset(D)
        names = {m.id: m.name for m in ds.members}  # 姓名只在確認畫面顯示（16.1）
        warn = service.stale_warnings(info, D)
        sends = service.all_sends(files)
        days = {}
        for s in sends:
            if s["status"] in R.COUNTED and D - dt.timedelta(days=7) <= s["date"] < D:
                days.setdefault(s["member_id"], set()).add((D - s["date"]).days)
    can = [r for r in rows if r["can_send"] == "是"]
    cannot = [r for r in rows if r["can_send"] != "是"]
    pending = [r for r in can if not r["staff_action"] and not r["send_status"]]
    unbound_today = [r for r in can if r["send_status"] == R.S_UNBOUND]
    reasons = {}
    for r in cannot:
        reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    ctx = {"user": u, "D": D, "rows": rows, "can": can, "cannot": cannot, "pending": pending, "names": names,
           "unbound_can": sum(r["line_bound"] == "否" for r in can), "multi": sum("," in r["triggers"] for r in rows),
           "reasons": sorted(reasons.items(), key=lambda x: R.REASON_ORDER.index(x[0]) if x[0] in R.REASON_ORDER else 9),
           "warn": warn, "days": days if rows else {}, "unbound_today": unbound_today,
           "offers": service.config()["offers"], "flash": request.session.pop("flash", None)}
    return page(request, "today.html", ctx)


@app.post("/confirm")
async def confirm(request: Request):
    u = current_user(request, "today")
    form = await request.form()
    D = service.today()
    actions = []
    for k, v in form.items():
        if k.startswith("act_") and v in ("confirm", "remove"):
            mid = k[4:]
            actions.append({"member_id": mid, "action": v, "text": form.get(f"text_{mid}", ""), "reason": form.get(f"reason_{mid}", "")})
    res = service.confirm(D, actions, u)
    request.session["flash"] = res
    return RedirectResponse("/", status_code=303)


@app.post("/regenerate")
def regenerate(request: Request, member_id: str = Form(...)):
    current_user(request, "today")
    D = service.today()
    service.generate_drafts(D, [norm_id(member_id)], force=True)
    return RedirectResponse(f"/#m-{norm_id(member_id)}", status_code=303)


@app.post("/manual")
async def manual(request: Request):
    u = current_user(request, "today")
    form = await request.form()
    n = service.mark_manual(service.today(), [v for k, v in form.multi_items() if k == "mid"], u)
    request.session["flash"] = [{"member_id": "", "ok": True, "msg": f"已標記人工發送 {n} 位"}]
    return RedirectResponse("/#manual", status_code=303)


# ---------- 上傳（DATA-06、步驟 1～2） ----------

@app.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request):
    u = current_user(request, "upload")
    snaps = db.q("""select snapshot_date, kind, filename, row_count, last_date, uploaded_by, uploaded_at
                    from snapshot_files order by id desc limit 40""")
    logs = db.q("select * from run_log order by id desc limit 15")
    return page(request, "upload.html", {"user": u, "snaps": snaps, "logs": logs, "FILES": FILES,
                                          "flash": request.session.pop("flash", None)})


@app.post("/upload")
async def upload(request: Request):
    u = current_user(request, "upload")
    form = await request.form()
    items = []
    for f in form.getlist("files"):
        if isinstance(f, UploadFile) or hasattr(f, "read"):
            items.append((f.filename, await f.read()))
    res = service.upload(items, u)
    if res["ok"] and form.get("run") == "1":
        res2 = service.run_daily(service.today(), u)
        res["message"] = res2.get("message")
        res["warnings"] = res2.get("warnings", [])
    request.session["flash"] = res
    return RedirectResponse("/upload", status_code=303)


@app.post("/run")
def run(request: Request):
    u = current_user(request, "upload")
    request.session["flash"] = service.run_daily(service.today(), u)
    return RedirectResponse("/upload", status_code=303)


@app.post("/prelaunch")
def prelaunch(request: Request, month: str = Form("2026-10")):
    u = current_user(request, "upload")
    request.session["flash"] = service.run_prelaunch(month, u)
    return RedirectResponse("/upload", status_code=303)


# ---------- 查會員：為什麼沒收到（PAIN-04、AC-13；只用會員編號、不顯示姓名） ----------

@app.get("/member", response_class=HTMLResponse)
def member(request: Request, id: str = "", date: str = ""):
    u = current_user(request, "member")
    D = dt.date.fromisoformat(date) if date else service.today()
    row = service.member_day(id, D) if id else None
    if row and u["role"] == "店長" and row["branch"] != u["branch"]:
        row, denied = None, True  # PERM-02 店長看不到別館
    else:
        denied = False
    history = db.q("""select judge_date, triggers, selected_trigger, can_send, reason, send_status, effect_result
                      from judge_rows where member_id=%s and triggers <> '' order by judge_date desc limit 20""",
                   (norm_id(id),)) if row else []
    return page(request, "member.html", {"user": u, "id": norm_id(id), "D": D, "row": row, "denied": denied, "history": history})


# ---------- 成效明細（16.4）與沒發紀錄（16.3） ----------

@app.get("/effects", response_class=HTMLResponse)
def effects(request: Request, month: str = ""):
    u = current_user(request, "effects")
    month = month or (service.today().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    where, params = "to_char(judge_date,'YYYY-MM')=%s and send_status is not null", [month]
    if u["role"] == "店長":
        where += " and branch=%s"
        params.append(u["branch"])
    rows = db.judge_rows(where, params)
    sent = [r for r in rows if r["send_status"] in R.COUNTED]
    ok = sum(r["effect_result"] == R.EFF_OK for r in sent)
    ng = sum(r["effect_result"] == R.EFF_NG for r in sent)
    return page(request, "effects.html", {"user": u, "month": month, "rows": rows, "sent": sent, "ok": ok, "ng": ng,
                                           "wait": sum(r["effect_result"] == R.EFF_WAIT for r in sent), "rate": report.rate(ok, ok + ng)})


# ---------- 月報（RPT；店長只看自己分館） ----------

@app.get("/reports", response_class=HTMLResponse)
def reports(request: Request):
    u = current_user(request, "reports")
    rs = db.q("select month, scope, as_of, created_at from monthly_reports order by month desc, scope")
    if u["role"] == "店長":
        rs = [r for r in rs if r["scope"] == u["branch"]]
    elif u["role"] == "行銷主管":
        rs = [r for r in rs if r["scope"] == "全館"] + [r for r in rs if r["scope"] != "全館"]
    return page(request, "reports.html", {"user": u, "reports": rs})


def _report_for(u: dict, month: str, branch: str | None) -> dict:
    scope = branch or "全館"
    if u["role"] == "店長":
        scope = u["branch"]  # PERM-02、RPT-05
    r = db.one("select * from monthly_reports where month=%s and scope=%s", (month, scope))
    if not r:
        raise service.UserError(f"{month} {scope} 的月報還沒產生")
    return r


@app.get("/reports/{month}", response_class=HTMLResponse)
def report_page(request: Request, month: str, branch: str = ""):
    u = current_user(request, "reports")
    r = _report_for(u, month, branch or None)
    branches = [x["scope"] for x in db.q("select scope from monthly_reports where month=%s and scope<>'全館' order by scope", (month,))]
    return page(request, "report.html", {"user": u, "r": r, "rep": r["payload"], "branches": branches})


@app.get("/reports/{month}/pdf")
def report_pdf(request: Request, month: str, branch: str = ""):
    u = current_user(request, "reports")
    r = _report_for(u, month, branch or None)
    data = pdf.render(r["payload"], r["observations"], r["obs_ok"])
    name = f"{month}_{r['scope']}_會員關懷月報.pdf"
    from urllib.parse import quote
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@app.post("/reports/build")
def report_build(request: Request, month: str = Form(...)):
    u = current_user(request, "reports")
    if u["role"] not in ("行銷專員", "行銷主管", "系統維護者"):
        raise Redirect("/reports")
    service.monthly(month, service.today(), u, notify=False)
    return RedirectResponse(f"/reports/{month}", status_code=303)


# ---------- 待處理（確認點①、人工操作：CON-09、DATA-07） ----------

@app.get("/todo", response_class=HTMLResponse)
def todo(request: Request):
    u = current_user(request, "todo")
    quarantine = db.q("select * from quarantine where resolved_at is null order by judge_date desc, member_id")
    blocks = db.q("select * from consent_line where registered_at is null order by id desc")
    events = db.q("select * from line_events order by id desc limit 30")
    return page(request, "todo.html", {"user": u, "quarantine": quarantine, "blocks": blocks, "events": events})


@app.post("/todo/consent")
def todo_consent(request: Request, id: int = Form(...)):
    u = current_user(request, "todo")
    db.x("update consent_line set registered_by=%s, registered_at=now() where id=%s", (u["name"], id))
    return RedirectResponse("/todo", status_code=303)


@app.post("/todo/quarantine")
def todo_quarantine(request: Request, judge_date: str = Form(...), member_id: str = Form(...)):
    u = current_user(request, "todo")
    db.x("update quarantine set resolved_by=%s, resolved_at=now() where judge_date=%s and member_id=%s", (u["name"], judge_date, member_id))
    return RedirectResponse("/todo", status_code=303)


# ---------- 設定（PERM-05）與帳號 ----------

@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    u = current_user(request, "settings")
    cfg = service.config()
    return page(request, "settings.html", {"user": u, "cfg": cfg, "triggers": R.TRIGGERS, "flash": request.session.pop("flash", None)})


@app.post("/settings")
async def settings_save(request: Request):
    u = current_user(request, "settings")
    form = await request.form()
    cfg = service.config()
    if form.get("today") is not None:
        t = form.get("today", "").strip()
        if t:
            dt.date.fromisoformat(t)
        db.set_setting("today", t, u["name"])
    offers = {t: form.get(f"offer_{t}", "").strip() for t in R.TRIGGERS if form.get(f"offer_{t}")}
    templates = {t: form.get(f"tpl_{t}", "").strip() for t in R.TRIGGERS if form.get(f"tpl_{t}")}
    if offers and offers != cfg["offers"]:
        db.set_setting("offers", offers, u["name"])
    if templates and templates != cfg["templates"]:
        db.set_setting("templates", templates, u["name"])
    if form.get("holidays") is not None:
        hs = sorted({h.strip() for h in form.get("holidays", "").split() if h.strip()})
        for h in hs:
            dt.date.fromisoformat(h)
        db.set_setting("holidays", hs, u["name"])
    # 天數門檻：改規則數字需行銷主管同意（PERM-05）
    if u["role"] == "行銷主管":
        for k in ("days_expiry_ahead", "days_new_member", "days_dormant", "drop_min_prev_days", "days_limit", "eff_days"):
            if form.get(k):
                db.set_setting(k, int(form.get(k)), u["name"])
    request.session["flash"] = "已儲存"
    return RedirectResponse("/settings", status_code=303)


@app.get("/users", response_class=HTMLResponse)
def users(request: Request):
    u = current_user(request, "users")
    return page(request, "users.html", {"user": u, "users": db.q("select * from app_users order by staff_id")})


@app.post("/users")
def users_save(request: Request, email: str = Form(...), staff_id: str = Form(...), name: str = Form(...),
               role: str = Form(...), branch: str = Form("總部"), delete: str = Form("")):
    current_user(request, "users")
    if delete:
        db.x("delete from app_users where email=%s", (email.lower(),))
    else:
        db.x("""insert into app_users (email, staff_id, name, role, branch) values (%s,%s,%s,%s,%s)
                on conflict (email) do update set staff_id=excluded.staff_id, name=excluded.name, role=excluded.role, branch=excluded.branch""",
             (email.strip().lower(), staff_id.strip().upper(), name.strip(), role, branch.strip() or "總部"))
    return RedirectResponse("/users", status_code=303)


# ---------- LINE webhook（CON-07、CON-08；要在 2 秒內回應） ----------

@app.post("/line/webhook")
async def line_webhook(request: Request):
    body = await request.body()
    if not line.verify_signature(body, request.headers.get("x-line-signature", "")):
        return JSONResponse({"ok": False}, status_code=401)
    events = line.parse_events(json.loads(body or b"{}"))
    service.handle_line_events(events)
    return {"ok": True}


@app.get("/healthz")
def healthz():
    return {"ok": True}
