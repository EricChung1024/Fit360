"""整條流程：Supabase（PostgreSQL）＋網頁＋LINE webhook。需要測試用資料庫 TEST_DATABASE_URL，沒有就跳過。"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
from pathlib import Path

import psycopg
import pytest

from .fake import Fake

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="沒有 TEST_DATABASE_URL")
# 這個測試會清空整個資料庫，資料庫名稱一定要含 test，避免誤刪正式資料
assert not URL or "test" in __import__("urllib.parse").parse.urlparse(URL).path, "TEST_DATABASE_URL 的資料庫名稱要含 test"
SQL = (Path(__file__).resolve().parents[1] / "supabase" / "migrations" / "0001_init.sql").read_text(encoding="utf-8")
D = dt.date(2026, 11, 2)


def fake_files() -> dict:
    f = Fake()
    f.member("M0001", name="趙婉婷", gender="女", branch="新莊館", join="2026-10-26")      # 新會員，已綁定
    f.member("M0002", name="王大明", branch="信義館", join="2026-10-26")                   # 新會員，未綁定
    f.member("M0003", name="李小華", gender="女", branch="信義館", join="2026-10-26")      # 新會員，會被移除
    f.member("M0004", name="陳一", branch="中山館", join="2026-10-26", agree=False)        # 未同意
    f.member("M0005", name="林二", branch="內湖館", join="2026-10-27")                     # 11/3 新會員
    f.line += [["會員", "M0001", "趙婉婷", "新莊館", "Uaaa"], ["會員", "M0005", "林二", "內湖館", "Ubbb"]]
    names = {"members": "會員名冊.csv", "checkins": "到店紀錄_0801-1101.csv", "purchases": "會籍購買紀錄_0801-1101.csv",
             "pt": "私教上課紀錄_0801-1101.csv", "consent": "同意與退訂紀錄.csv", "legacy_sends": "發送紀錄_1001-1031.csv",
             "line": "LINE綁定對照表.csv", "staff": "分館與人員.xlsx"}
    return [(names[k], v) for k, v in f.files().items()]


@pytest.fixture()
def env(monkeypatch):
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("drop schema public cascade; create schema public;")
        c.execute(SQL)
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setenv("DEV_LOGIN", "1")
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cret")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    from fit360 import db, line, service
    pushed = []
    monkeypatch.setattr(line, "push", lambda uid, text, retry_key=None: (pushed.append((uid, text)) or (True, "")))
    monkeypatch.setattr(line, "quota_left", lambda: None)
    db.set_setting("today", D.isoformat(), "test")
    for e, sid, n, role, b in [("s01@x", "S01", "專員", "行銷專員", "總部"), ("s04@x", "S04", "店長", "店長", "信義館")]:
        db.x("insert into app_users values (%s,%s,%s,%s,%s)", (e, sid, n, role, b))
    return {"db": db, "service": service, "pushed": pushed, "user": {"name": "專員", "role": "行銷專員"}}


def test_每日流程_確認_發送_人工發送_AC16(env):
    db, service, user = env["db"], env["service"], env["user"]
    assert service.upload(fake_files(), user)["ok"]
    res = service.run_daily(D, user)
    assert "今天可發 3 人" in res["message"]
    before = {r["member_id"]: r for r in db.judge_rows("judge_date=%s", (D,))}
    assert len(before) == 5
    drafts = {r["member_id"]: r for r in db.q("select * from drafts where judge_date=%s", (D,))}
    assert set(drafts) == {"M0001", "M0002", "M0003"} and drafts["M0001"]["source"] == "範本"
    # 修改後加碼 → 擋下（MSG-10）；移除要原因（PRI-05）
    bad = drafts["M0001"]["text"].replace("1 次", "3 次")
    r = service.confirm(D, [{"member_id": "M0001", "action": "confirm", "text": bad}], user)
    assert not r[0]["ok"] and "沒通過" in r[0]["msg"]
    r = service.confirm(D, [{"member_id": "M0003", "action": "remove", "reason": ""}], user)
    assert not r[0]["ok"]
    r = service.confirm(D, [{"member_id": "M0001", "action": "confirm"}, {"member_id": "M0002", "action": "confirm"},
                            {"member_id": "M0003", "action": "remove", "reason": "會員口頭說不要"}], user)
    assert [x["ok"] for x in r] == [True, True, True]
    assert env["pushed"] == [("Uaaa", drafts["M0001"]["text"])]
    # 同一位不能再發一次（FLOW-06）
    r = service.confirm(D, [{"member_id": "M0001", "action": "confirm"}], user)
    assert not r[0]["ok"]
    log = {s["member_id"]: s for s in db.q("select * from send_log")}
    assert log["M0001"]["status"] == "已發送" and log["M0002"]["status"] == "未綁定" and "M0003" not in log
    assert service.mark_manual(D, ["M0002"], user) == 1
    after = {r["member_id"]: r for r in db.judge_rows("judge_date=%s", (D,))}
    assert after["M0002"]["send_status"] == "人工發送" and after["M0003"]["backfill_reason"] == "人工移除"
    # AC-16：判斷段沒有任何欄位被修改
    from fit360.engine import JUDGE_COLS
    for mid in before:
        assert {k: before[mid][k] for k in JUDGE_COLS} == {k: after[mid][k] for k in JUDGE_COLS}
    with pytest.raises(psycopg.errors.RaiseException):
        db.x("update judge_rows set can_send='否' where judge_date=%s and member_id='M0001'", (D,))
    # 原始快照只讀不改（DATA-11）
    with pytest.raises(psycopg.errors.RaiseException):
        db.x("update snapshot_files set filename='x'")


def test_漏上傳的日期補產生_沒確認不補發(env):
    db, service, user = env["db"], env["service"], env["user"]
    service.upload(fake_files(), user)
    service.run_daily(D, user)
    db.set_setting("today", "2026-11-04", "test")
    service.run_daily(dt.date(2026, 11, 4), user)
    r3 = {r["member_id"]: r for r in db.judge_rows("judge_date='2026-11-03'")}
    assert r3["M0005"]["judge_mode"] == "補產生" and r3["M0005"]["backfill_reason"] == "當天未上傳資料"  # DATA-14
    r2 = {r["member_id"]: r for r in db.judge_rows("judge_date=%s", (D,))}
    assert r2["M0001"]["backfill_reason"] == "未確認"  # FLOW-04
    with pytest.raises(service.UserError):
        service.confirm(D, [{"member_id": "M0001", "action": "confirm"}], user)


def sign(body: bytes) -> str:
    return base64.b64encode(hmac.new(b"s3cret", body, hashlib.sha256).digest()).decode()


def test_LINE封鎖記退訂_解除封鎖恢復_CON07_CON08(env):
    from fastapi.testclient import TestClient
    from fit360.web.app import app
    db, service, user = env["db"], env["service"], env["user"]
    service.upload(fake_files(), user)
    c = TestClient(app)
    ev = lambda t, **k: {"type": t, "source": {"type": "user", "userId": "Ubbb"}, "timestamp": 1793750400000,
                         "webhookEventId": f"e{t}{k}", **k}
    body = json.dumps({"events": [ev("unfollow")]}).encode()
    assert c.post("/line/webhook", content=body, headers={"x-line-signature": "bad"}).status_code == 401
    assert c.post("/line/webhook", content=body, headers={"x-line-signature": sign(body)}).status_code == 200
    c.post("/line/webhook", content=body, headers={"x-line-signature": sign(body)})  # 重送不重複記
    rows = db.q("select * from consent_line order by id")
    assert len(rows) == 1 and rows[0]["action"] == "退訂" and rows[0]["source"] == "LINE 封鎖" and rows[0]["before_status"] == "同意行銷"
    body = json.dumps({"events": [ev("follow", follow={"isUnblocked": True})]}).encode()
    c.post("/line/webhook", content=body, headers={"x-line-signature": sign(body)})
    rows = db.q("select * from consent_line order by id")
    assert rows[-1]["action"] == "同意行銷" and rows[-1]["source"] == "LINE 解除封鎖"


def test_店長只看自己分館_PERM02(env):
    from fastapi.testclient import TestClient
    from fit360.web.app import app
    service, user = env["service"], env["user"]
    service.upload(fake_files(), user)
    service.run_daily(D, user)
    c = TestClient(app)
    c.post("/login", data={"email": "s04@x"})
    assert "不屬於你的分館" in c.get("/member?id=M0001&date=2026-11-02").text  # 新莊館
    assert "M0002" in c.get("/member?id=M0002&date=2026-11-02").text          # 信義館
    assert c.get("/", follow_redirects=False).status_code == 303               # 店長不能進確認頁
