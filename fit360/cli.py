"""指令列工具（技術說明）。

  python -m fit360.cli check --data 資料夾 [--today 2026-11-02]   不連資料庫，直接算名單與 10 月成效（驗收、比對用）
  python -m fit360.cli add-user EMAIL 人員編號 姓名 職務 [所屬]     新增登入帳號的職務（要先設定 DATABASE_URL）
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt

from . import clean, engine, localfiles, prelaunch, report, settings


def check(data: str, today: str):
    D = dt.date.fromisoformat(today)
    files = localfiles.read_dir(data)
    ds = clean.build_dataset(files)
    cfg = settings.load()
    sends = prelaunch.legacy_sends(files["legacy_sends"]) if files.get("legacy_sends") else []
    rows = engine.judge_day(D, ds, sends, cfg)
    t = [r for r in rows if r["triggers"]]
    print(f"判斷日 {D}：判斷表 {len(rows)} 列；符合至少一種 {len(t)} 人（兩種以上 {sum(',' in r['triggers'] for r in t)} 人）")
    print("  可發與沒發原因：", dict(collections.Counter(r["reason"] or "可發" for r in t)))
    if sends:
        month = (D.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
        res = prelaunch.recalc_month(month, ds, sends, cfg, D)
        rep = report.build(res["rows"], month=month, as_of=D, branches=ds.branches, prelaunch=res)
        tot = rep["by_trigger"][-1]
        print(f"{month} 成效：發送 {tot['發送數']}、已判定 {tot['已判定']}、有效 {tot['有效']}、成效率 {tot['成效率']}、觀察中 {tot['觀察中']}")
        print(f"  錯發 {res['wrong']}、依規則可發實際未發 {res['missed']} 人次")


def add_user(email, staff_id, name, role, branch="總部"):
    from . import db
    db.x("""insert into app_users (email, staff_id, name, role, branch) values (%s,%s,%s,%s,%s)
            on conflict (email) do update set staff_id=excluded.staff_id, name=excluded.name, role=excluded.role, branch=excluded.branch""",
         (email.lower(), staff_id, name, role, branch))
    print("已設定", email, role, branch)


def main():
    p = argparse.ArgumentParser(prog="fit360")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--data", required=True)
    c.add_argument("--today", default="2026-11-02")
    a = sub.add_parser("add-user")
    for k in ("email", "staff_id", "name", "role"):
        a.add_argument(k)
    a.add_argument("branch", nargs="?", default="總部")
    args = p.parse_args()
    if args.cmd == "check":
        check(args.data, args.today)
    else:
        add_user(args.email, args.staff_id, args.name, args.role, args.branch)


if __name__ == "__main__":
    main()
