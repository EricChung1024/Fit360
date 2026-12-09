"""規則單元測試：用假資料（TEST-01）測企業資料裡沒有或很少出現的情況。"""
import datetime as dt

from fit360 import ai, clean, engine, message, settings
from fit360 import rules as R
from fit360.effect import judge_effect

from .fake import Fake

CFG = settings.load()


def run(f: Fake, D: str, sends=None):
    ds = clean.build_dataset(f.files())
    rows = engine.judge_day(dt.date.fromisoformat(D), ds, sends or [], CFG)
    return {r["member_id"]: r for r in rows}, ds


def test_生日民國年與2月29日():
    f = Fake().member("M0001", bday="79/03/05").member("M0002", bday="1992/2/29").member("M0003", bday="1990-1-5")
    rows, ds = run(f, "2026-03-05")
    assert ds.by_id["M0001"].birthday == (1990, 3, 5) and rows["M0001"]["m_birthday"] == "是"
    rows, _ = run(f, "2027-02-28")  # 2027 不是閏年 → 2/28 發（DATA-04）
    assert rows["M0002"]["m_birthday"] == "是"
    rows, _ = run(f, "2028-02-28")
    assert rows["M0002"]["m_birthday"] == "否"


def test_手機格式():
    assert clean.norm_phone("+886995976646") == "0995976646"
    assert clean.norm_phone("0906-461-127") == "0906461127"
    assert clean.norm_phone("972773008") == "0972773008"


def test_資料異常不發():
    f = Fake().member("M0001", bday="不知道", join="2026-10-26")
    rows, ds = run(f, "2026-11-02")
    assert rows["M0001"]["triggers"] == "新會員" and rows["M0001"]["reason"] == R.R_ANOMALY
    assert ds.anomalies and ds.anomalies[0]["原始值"]["生日"] == "不知道"


def test_退訂後又同意恢復可發_同日多筆暫停():
    f = Fake().member("M0001", join="2026-10-26").member("M0002", join="2026-10-26")
    f.consent += [["M0001", "2026-10-27", "退訂", "LINE"], ["M0001", "2026-10-28", "同意行銷", "櫃台"],
                  ["M0002", "2026-10-28", "退訂", "LINE"], ["M0002", "2026-10-28", "同意行銷", "櫃台"]]
    rows, _ = run(f, "2026-11-02")
    assert rows["M0001"]["can_send"] == "是"
    assert rows["M0002"]["consent_same_day_multi"] == "是" and rows["M0002"]["reason"] == R.R_ANOMALY  # CON-03


def test_七天限制_未綁定也算_發送失敗不算():
    f = Fake().member("M0001", join="2026-10-26")
    s = lambda st, d: [{"date": dt.date.fromisoformat(d), "member_id": "M0001", "trigger": "沉睡", "status": st}]
    assert run(f, "2026-11-02", s(R.S_UNBOUND, "2026-10-26"))[0]["M0001"]["reason"] == R.R_RECENT
    assert run(f, "2026-11-02", s(R.S_FAILED, "2026-10-30"))[0]["M0001"]["reason"] == ""
    assert run(f, "2026-11-02", s(R.S_SENT, "2026-10-25"))[0]["M0001"]["reason"] == ""  # 10/25 在七天外


def test_月繳沒有到期日視為有效不發到期():
    f = Fake().member("M0001", mtype="月繳自動扣款", join="2026-10-26")
    rows, _ = run(f, "2026-11-02")
    assert rows["M0001"]["membership_valid"] == "是" and rows["M0001"]["expiry_source"] == "月繳無到期日"


def test_會籍到期_續約原到期日():
    f = Fake().member("M0001", exp="2027-01-19")
    f.purchases.append(["P1", "M0001", "2026-10-16", "續約", "季約", "2026-10-19", "2027-01-19", "", "6600"])
    rows, _ = run(f, "2026-10-05")  # ELG-03：用續約單的原到期日 10/19
    assert rows["M0001"]["m_expiry"] == "是" and rows["M0001"]["expiry_source"] == "續約原到期日"
    rows, _ = run(f, "2026-11-02")
    assert rows["M0001"]["expiry_date"] == dt.date(2027, 1, 19)


def test_到期日當天有效隔天失效():
    f = Fake().member("M0001", exp="2026-11-02", join="2025-11-02")
    f.visit("M0001", "2026-10-03")
    assert run(f, "2026-11-02")[0]["M0001"]["membership_valid"] == "是"
    rows, _ = run(f, "2026-11-03")
    assert rows["M0001"]["membership_valid"] == "否"


def test_很久沒來_入會30天沒打卡只抓一次():
    f = Fake().member("M0001", join="2026-09-01").member("M0002", join="2026-07-01")
    assert run(f, "2026-10-01")[0]["M0001"]["m_dormant"] == "是"
    assert run(f, "2026-10-31")[0]["M0001"]["m_dormant"] == "否"
    assert run(f, "2026-07-31")[0]["M0002"]["m_dormant"] == "否"  # 8 月前入會，資料期間看不到（TRG-07）


def test_到店減半_只在第一個上班日():
    f = Fake().member("M0001")
    f.visit("M0001", "2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-10-05", "2026-10-06")
    assert run(f, "2026-10-01")[0]["M0001"]["m_drop"] == "否"  # 8 月 0 天
    rows, _ = run(f, "2026-11-02")  # 11/1 週日 → 11/2 是第一個上班日；9 月 4 天、10 月 2 天
    assert rows["M0001"]["m_drop"] == "是"
    assert run(f, "2026-11-03")[0]["M0001"]["m_drop"] == "否"


def test_私教剩2堂():
    f = Fake().member("M0001")
    f.pt += [["M0001", "2026-11-01", "Ray", "3"], ["M0001", "2026-11-01", "Ray", "2"]]
    assert run(f, "2026-11-02")[0]["M0001"]["m_pt2"] == "是"


def test_文案檢查():
    m = clean.Member("M0001", "趙婉婷", "女", "新莊館", None, "年約", None, "瑜珈", (1990, 1, 1))
    f = message.facts(m, "到店減半", CFG["offers"])
    assert set(f) == {"稱謂", "分館", "偏好課程", "觸發", "優惠"}
    good = "趙小姐最近比較忙嗎？新莊館的瑜珈課等你回來，送你免費團課 1 堂，有空回來動一動。" + R.UNSUB_SENTENCE
    assert message.validate(good, f, CFG["offers"], CFG["health_words"]) == []
    assert message.validate(good.replace("1 堂", "2 堂"), f, CFG["offers"], CFG["health_words"])  # MSG-10 加碼擋下
    assert message.validate(good.replace("動一動", "減重"), f, CFG["offers"], CFG["health_words"])
    assert message.validate(good + "a" * 100, f, CFG["offers"], CFG["health_words"])
    for t in R.TRIGGERS:  # 所有範本都要通過檢查
        ft = message.facts(m, t, CFG["offers"])
        assert message.validate(message.from_template(ft, CFG["templates"]), ft, CFG["offers"], CFG["health_words"]) == []


def test_AI重產生兩次後改用範本():
    m = clean.Member("M0067", "趙婉婷", "女", "新莊館", None, "年約", None, "瑜珈", (1990, 1, 1))
    f = message.facts(m, "到店減半", CFG["offers"])
    calls = []
    w = ai.write_message(f, CFG, gen=lambda p, **k: calls.append(p) or "太長" * 100)
    assert len(calls) == 3 and w["source"] == "範本" and "已改用範本" in w["note"]  # MSG-12
    ok = "趙小姐新莊館的瑜珈課等你回來，送你免費團課 1 堂。" + R.UNSUB_SENTENCE
    seq = iter(["不對", ok])
    w = ai.write_message(f, CFG, gen=lambda p, **k: next(seq))
    assert w["source"] == "AI" and w["text"] == ok


def test_月報觀察數字比對():
    table = "生日｜46｜26｜7｜13｜33｜78.8%"
    assert ai.write_observations(table, gen=lambda p, **k: "1. 生日成效率 78.8%\n2. 生日發 46 則\n3. 有效 26 則")["ok"]
    r = ai.write_observations(table, gen=lambda p, **k: "1. 生日成效率 62%")
    assert not r["ok"] and r["text"] == "本期 AI 觀察未通過數字檢查"  # RPT-13 假設 A


def test_成效判定():
    f = Fake().member("M0001")
    f.visit("M0001", "2026-10-01", "2026-10-15")
    ds = clean.build_dataset(f.files())
    d = dt.date
    e = judge_effect(d(2026, 10, 1), "M0001", "沉睡", R.S_MANUAL, None, ds, d(2026, 11, 2), CFG)
    assert e["effect_result"] == "有效" and e["effect_due"] == d(2026, 10, 15)  # 隔天起算第 14 天（含）
    e = judge_effect(d(2026, 10, 15), "M0001", "沉睡", R.S_MANUAL, None, ds, d(2026, 11, 2), CFG)
    assert e["effect_result"] == "無效"  # 發送當天不算
    e = judge_effect(d(2026, 10, 30), "M0001", "沉睡", R.S_UNBOUND, None, ds, d(2026, 11, 2), CFG)
    assert e["effect_result"] == "觀察中"
    e = judge_effect(d(2026, 10, 30), "M0001", "沉睡", R.S_FAILED, None, ds, d(2026, 11, 2), CFG)
    assert e["effect_result"] == ""  # 發送失敗不判定
