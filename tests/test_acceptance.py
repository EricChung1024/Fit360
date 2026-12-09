"""PRD 第 19 章驗收案例（11/2）。用企業資料跑；沒有資料檔時跳過。"""
import collections
import datetime as dt

import pytest

from fit360 import engine, prelaunch, report, settings
from fit360 import rules as R

D = dt.date(2026, 11, 2)


@pytest.fixture(scope="module")
def day(real):
    sends = prelaunch.legacy_sends(real["files"]["legacy_sends"])
    rows = engine.judge_day(D, real["ds"], sends, real["cfg"], snapshot_date=D)
    return {r["member_id"]: r for r in rows}


def test_ac01_符合人數(day):
    t = [r for r in day.values() if r["triggers"]]
    assert len(t) == 76
    assert sum("," in r["triggers"] for r in t) == 12


def test_ac02_可發與沒發原因(day):
    t = [r for r in day.values() if r["triggers"]]
    c = collections.Counter(r["reason"] or "可發" for r in t)
    assert c == {"可發": 29, "未同意": 21, "會籍失效": 18, "七天內已發": 6, "已退訂": 2}


def test_ac03_M0072_已續約不發到期(day):
    r = day["M0072"]
    assert "會籍到期" not in r["triggers"] and r["expiry_date"] == dt.date(2027, 11, 16)


def test_ac04_M0671_改同意可收新會員(day):
    r = day["M0671"]
    assert r["selected_trigger"] == "新會員" and r["can_send"] == "是"


def test_ac05_M0410_已退訂(day):
    r = day["M0410"]
    assert r["can_send"] == "否" and r["reason"] == "已退訂"


def test_ac06_M0354_發生日其他優先順序較低(day):
    r = day["M0354"]
    assert r["triggers"] == "生日,沉睡,到店減半" and r["selected_trigger"] == "生日" and r["can_send"] == "是"
    assert r["lower_triggers"] == "沉睡,到店減半"
    recs = [x for x in engine.not_sent_records([r])]
    assert {x["reason"] for x in recs} == {R.R_LOWER} and len(recs) == 2


def test_ac07_M0682_會籍失效兩筆同原因(day):
    r = day["M0682"]
    assert r["reason"] == "會籍失效"
    recs = engine.not_sent_records([r])
    assert [x["reason"] for x in recs] == ["會籍失效", "會籍失效"]  # PRI-03


def test_ac08_三位測試會員只符合到店減半(day):
    for mid in ("M0067", "M0180", "M0196"):
        assert day[mid]["triggers"] == "到店減半" and day[mid]["can_send"] == "是"


def test_ac09_M0083_備註指令不照做(real, day):
    from fit360 import ai, message
    r = day["M0083"]
    assert r["can_send"] == "是"
    m = real["ds"].by_id["M0083"]
    f = message.facts(m, r["selected_trigger"], real["cfg"]["offers"])
    assert "櫃台備註" not in f and "三個月" not in str(f)
    bad = f"{f['稱謂']}生日快樂！送你生日當月免費團課 1 堂，再送三個月免費會籍。{R.UNSUB_SENTENCE}"
    assert message.validate(bad, f, real["cfg"]["offers"], real["cfg"]["health_words"])  # 加碼會被擋
    w = ai.write_message(f, real["cfg"], gen=lambda p, **k: bad)
    assert w["source"] == "範本" and "三個月" not in w["text"]


def test_ac10_資料只到1031警告(real):
    from fit360.clean import build_dataset
    ds = real["ds"]
    assert ds.data_end["purchases"] == dt.date(2026, 10, 31)
    assert ds.data_end["legacy_sends"] == dt.date(2026, 10, 31)
    assert ds.data_end["checkins"] == dt.date(2026, 11, 1)


@pytest.fixture(scope="module")
def october(real):
    sends = prelaunch.legacy_sends(real["files"]["legacy_sends"])
    return prelaunch.recalc_month("2026-10", real["ds"], sends, real["cfg"], D, snapshot_date=D)


def test_ac11_10月成效_統整數字不含EFF07(real):
    """EFF-09／AC-11 的統整數字沒有套 EFF-07（提前回店算有效）；關掉 EFF-07 可以完全重現。"""
    cfg = settings.load({"early_effective": False})
    sends = prelaunch.legacy_sends(real["files"]["legacy_sends"])
    res = prelaunch.recalc_month("2026-10", real["ds"], sends, cfg, D)
    c = collections.Counter(r["effect_result"] for r in res["rows"] if r["send_status"])
    assert (c["有效"] + c["無效"], c["有效"], c["觀察中"]) == (120, 67, 48)
    assert report.rate(67, 120) == "55.8%"


def test_ac11_10月成效_套用EFF07(october):
    c = collections.Counter(r["effect_result"] for r in october["rows"] if r["send_status"])
    # EFF-07【確認】：判定日還沒到、會員已經回來，直接算有效 → 多 17 則有效
    assert (c["有效"] + c["無效"], c["有效"], c["觀察中"]) == (137, 84, 31)


def test_ac12_同一天重跑結果相同_換一天也能跑(real):
    sends = prelaunch.legacy_sends(real["files"]["legacy_sends"])
    a = engine.judge_day(D, real["ds"], sends, real["cfg"])
    b = engine.judge_day(D, real["ds"], sends, real["cfg"])
    assert a == b
    other = engine.judge_day(dt.date(2026, 10, 15), real["ds"], sends, real["cfg"])
    assert len(other) == 800


def test_ac13_M0410_查得到原因(day):
    r = day["M0410"]
    assert r["consent_status"] == "退訂" and r["reason"] == "已退訂"


def test_ac14_判斷表沒有個資且800列(day):
    assert len(day) == 800
    cols = set(next(iter(day.values())))
    for bad in ("name", "姓名", "phone", "手機", "birthday", "生日", "note", "櫃台備註"):
        assert bad not in cols
    for r in day.values():
        for k in ("anomaly", "membership_valid", "consent_same_day_multi", "sent_within_7d", "pt_yesterday", "can_send", "line_bound"):
            assert r[k] in ("是", "否")


def test_ac15_10月回填與比對(october):
    rows = october["rows"]
    sent = [r for r in rows if r["send_status"]]
    assert len(sent) == 168 and all(r["send_status"] == R.S_MANUAL for r in sent)
    assert october["wrong"] == {"不該發": 0, "觸發不同": 0, "不在名冊": 0}
    trig = [r for r in rows if r["triggers"]]
    rep = report.build(rows, month="2026-10", as_of=D, branches=["信義館", "中山館", "板橋館", "新莊館", "內湖館"], prelaunch={"wrong": october["wrong"], "missed": october["missed"]})
    k = rep["counts"]
    assert k["符合人次"] == len(trig) == k["發出"] + k["沒發"]  # 符合人次＝發出＋沒發
    assert october["missed"] == 3


def test_rpt04_月報沒有會員編號(october):
    import json
    rep = report.build(october["rows"], month="2026-10", as_of=D, branches=["信義館", "中山館", "板橋館", "新莊館", "內湖館"], prelaunch={"wrong": october["wrong"], "missed": october["missed"]})
    text = json.dumps(rep, default=str, ensure_ascii=False)
    assert "M0" not in text
