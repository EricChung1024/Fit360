"""Supabase（PostgreSQL）存取。技術說明：用 DATABASE_URL 直接連資料庫（Supabase 後台 → Connect 的連線字串）。"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .engine import JUDGE_COLS
from .prelaunch import BACKFILL_COLS

JUDGE_FIELDS = list(JUDGE_COLS)
BACKFILL_FIELDS = list(BACKFILL_COLS)


@contextlib.contextmanager
def conn():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("未設定 DATABASE_URL")
    with psycopg.connect(url, row_factory=dict_row, autocommit=False, prepare_threshold=None) as c:
        yield c


def q(sql: str, params=None) -> list[dict]:
    with conn() as c:
        return list(c.execute(sql, params or ()).fetchall())


def one(sql: str, params=None) -> dict | None:
    r = q(sql, params)
    return r[0] if r else None


def x(sql: str, params=None) -> None:
    with conn() as c:
        c.execute(sql, params or ())


# ---------- 快照（DATA-11） ----------

def save_snapshot_file(c, snapshot_date, kind, filename, content: bytes, rows: int, last_date, by: str):
    c.execute("""insert into snapshot_files (snapshot_date, kind, filename, content, sha256, row_count, last_date, uploaded_by)
                 values (%s,%s,%s,%s,%s,%s,%s,%s)""",
              (snapshot_date, kind, filename, content, hashlib.sha256(content).hexdigest(), rows, last_date or None, by))


def snapshot_files_for(D) -> tuple[dict, dict]:
    """判斷日 D 要用的快照：每種檔案取 D（含）以前最近一次上傳（DATA-06 沒重新上傳的沿用最近一版）。
    回傳 ({kind: bytes}, {kind: 上傳資訊})。"""
    rows = q("""select distinct on (kind) kind, content, filename, snapshot_date, last_date, row_count, uploaded_at
                from snapshot_files where snapshot_date <= %s order by kind, snapshot_date desc, id desc""", (D,))
    return {r["kind"]: bytes(r["content"]) for r in rows}, {r["kind"]: r for r in rows}


def latest_snapshot_date(D):
    r = one("select max(snapshot_date) d from snapshot_files where snapshot_date <= %s", (D,))
    return r["d"] if r else None


def purge_old_snapshots(today):
    """DATA-11 保存期限 2 個月；每種檔案至少留最近一份。"""
    x("""delete from snapshot_files s where s.snapshot_date < (%s::date - interval '2 months')
         and s.id not in (select distinct on (kind) id from snapshot_files order by kind, snapshot_date desc, id desc)""", (today,))


# ---------- 判斷表（DATA-12） ----------

def insert_judge_rows(c, rows: list[dict]):
    cols = JUDGE_FIELDS + [f for f in BACKFILL_FIELDS if any(f in r for r in rows)]
    sql = f"insert into judge_rows ({','.join(cols)}) values ({','.join(['%s'] * len(cols))})"
    with c.cursor() as cur:
        cur.executemany(sql, [[r.get(k) for k in cols] for r in rows])


def update_backfill(c, judge_date, member_id, **fields):
    bad = set(fields) - set(BACKFILL_FIELDS)
    if bad:
        raise ValueError(f"只能改回填段：{bad}")
    sets = ",".join(f"{k}=%s" for k in fields)
    c.execute(f"update judge_rows set {sets} where judge_date=%s and member_id=%s", (*fields.values(), judge_date, member_id))


def judge_rows(where: str = "true", params=()) -> list[dict]:
    return q(f"select * from judge_rows where {where} order by judge_date, member_id", params)


# ---------- 設定（PERM-05） ----------

def get_settings() -> dict:
    return {r["key"]: r["value"] for r in q("select key, value from settings")}


def set_setting(key: str, value, by: str):
    x("""insert into settings (key, value, updated_by) values (%s,%s,%s)
         on conflict (key) do update set value=excluded.value, updated_by=excluded.updated_by, updated_at=now()""",
      (key, Jsonb(value), by))


def log(kind: str, result: str, detail: str = "", judge_date=None, by: str = "系統"):
    x("insert into run_log (judge_date, kind, result, detail, by_user) values (%s,%s,%s,%s,%s)", (judge_date, kind, result, detail, by))


def jsonb(v):
    return Jsonb(json.loads(json.dumps(v, default=str, ensure_ascii=False)))
