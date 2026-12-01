"""超派健身聚樂館 會員關懷引擎（第一版）
固定規則、可重算：同一份資料、同一個「今天」→ 同一份名單。"""
import pandas as pd, re, sys, datetime as dt
from pathlib import Path

D = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')
DAY = dt.timedelta(days=1)
PRIORITY = ['生日', '會籍到期', '新會員', '私教剩2堂', '沉睡', '到店減半']
OFFER = {'生日': '生日當月免費團課 1 堂', '會籍到期': '到期前續約享 95 折',
         '新會員': '免費體態檢測 1 次', '私教剩2堂': '加購私教 10 堂送 1 堂',
         '沉睡': '回店可免費帶 1 位朋友體驗', '到店減半': '免費團課 1 堂'}

def d(s):
    return None if pd.isna(s) or s == '' else dt.date.fromisoformat(str(s)[:10])

def parse_bday(s):
    s = str(s).strip()
    m = re.fullmatch(r'(\d{2,4})[/-](\d{1,2})[/-](\d{1,2})', s)
    y, mo, da = map(int, m.groups())
    if y < 1000: y += 1911          # 民國年
    return (y, mo, da)

def norm_phone(s):
    x = re.sub(r'\D', '', str(s))
    if x.startswith('886'): x = '0' + x[3:]
    if len(x) == 9: x = '0' + x     # 試算表吃掉開頭 0
    return x

def load():
    m = pd.read_csv(D/'members.csv', dtype=str).fillna('')
    m['會員編號'] = m['會員編號'].str.strip().str.upper()
    m['bday'] = m['生日'].map(parse_bday)
    m['手機'] = m['手機'].map(norm_phone)
    p = pd.read_csv(D/'purchases.csv', dtype=str).fillna('')
    c = pd.read_csv(D/'checkins.csv', dtype=str)
    c['date'] = pd.to_datetime(c['打卡時間']).dt.date
    pt = pd.read_csv(D/'pt.csv', dtype=str); pt['剩餘堂數'] = pt['剩餘堂數'].astype(int)
    cs = pd.read_csv(D/'consent.csv', dtype=str).reset_index()
    s = pd.read_csv(D/'sends.csv', dtype=str).fillna('')
    return dict(m=m, p=p, c=c, pt=pt, cs=cs, s=s)

def first_workday(y, mo):
    x = dt.date(y, mo, 1)
    while x.weekday() >= 5: x += DAY   # 推測：只跳過週六日，未含國定假日
    return x

def expiry_on(mid, D0, p, roster_exp):
    """逐字稿 [01:38]：會籍到期日判定順序。回傳 (到期日或None=月繳無到期, 來源, 是否會員)"""
    pm = p[(p['會員編號'] == mid) & p['類型'].isin(['入會', '續約'])]
    before = pm[pm['日期'] < D0.isoformat()].sort_values(['日期', '單號'])
    if len(before):
        r = before.iloc[-1]
        return d(r['會籍到期日']), f"購買紀錄 {r['單號']}（{r['類型']}）", True
    after = pm.sort_values(['日期', '單號'])
    if len(after) and (after['類型'] == '入會').any():
        return None, '那天之後才入會', False
    if len(after):
        r = after.iloc[0]
        return d(r['原到期日']), f"最早續約 {r['單號']} 的原到期日", True
    return d(roster_exp), '會員名冊', True

def run_day(T, data, sends_hist=None):
    """算出某一天 T 的關懷名單。資料只看到 T 前一天為止。"""
    m, p, c, pt, cs = data['m'], data['p'], data['c'], data['pt'], data['cs']
    s = data['s'] if sends_hist is None else sends_hist
    Y = T - DAY
    c = c[c['date'] <= Y]
    rows = []
    last_visit = c.groupby('會員編號')['date'].max()
    # 次數變少（每月第一個上班日）
    drop = set()
    if T == first_workday(T.year, T.month):
        lm_end = T.replace(day=1) - DAY; lm_start = lm_end.replace(day=1)
        pm_end = lm_start - DAY; pm_start = pm_end.replace(day=1)
        days = c.drop_duplicates(['會員編號', 'date'])   # 同一天算一次；不分分館（轉館照算）
        a = days[(days.date >= lm_start) & (days.date <= lm_end)].groupby('會員編號').size()
        b = days[(days.date >= pm_start) & (days.date <= pm_end)].groupby('會員編號').size()
        for mid, nb in b.items():
            na = a.get(mid, 0)
            if nb >= 4 and na * 2 <= nb: drop.add((mid, f'{pm_start.month}月 {nb} 天 → {lm_start.month}月 {na} 天'))
    drop_d = dict(drop)
    pt_y = pt[(pt['上課日'] == Y.isoformat()) & (pt['剩餘堂數'] == 2)]
    pt_set = set(pt_y['會員編號'])
    # 同意/退訂：看最新一筆
    cs_l = cs[cs['日期'] < T.isoformat()].sort_values(['日期', 'index']).groupby('會員編號').last()['動作']
    recent = s[(s['發送日'] >= (T - 7*DAY).isoformat()) & (s['發送日'] < T.isoformat())]
    recent_set = set(recent['會員編號'])
    leap = (T.year % 4 == 0 and T.year % 100 != 0) or T.year % 400 == 0
    for _, r in m.iterrows():
        mid = r['會員編號']
        join = d(r['入會日'])
        jp = p[(p['會員編號'] == mid) & (p['類型'] == '入會')]
        if len(jp): join = d(jp.iloc[0]['日期'])
        if join and join >= T: continue   # 那天還不是會員
        exp, exp_src, is_mem = expiry_on(mid, T, p, r['會籍到期日'])
        trig = []
        y_, mo, da = r['bday']
        if (mo, da) == (T.month, T.day) or ((mo, da) == (2, 29) and not leap and (T.month, T.day) == (2, 28)):
            trig.append(('生日', f'生日 {mo}/{da}'))
        if exp and exp == T + 14*DAY:
            trig.append(('會籍到期', f'到期日 {exp}（{exp_src}）'))
        if join == T - 7*DAY:
            trig.append(('新會員', f'入會日 {join}'))
        if mid in pt_set:
            trig.append(('私教剩2堂', f'{Y} 上完課剩 2 堂'))
        lv = last_visit.get(mid)
        if lv == T - 30*DAY:
            trig.append(('沉睡', f'最後到店 {lv}'))
        if mid in drop_d:
            trig.append(('到店減半', drop_d[mid]))
        if not trig: continue
        trig.sort(key=lambda t: PRIORITY.index(t[0]))
        act = cs_l.get(mid, '')
        valid = is_mem and (exp is None or exp >= T)
        if not valid: reason = '會籍失效'
        elif act == '退訂': reason = '已退訂'
        elif act != '同意行銷': reason = '未同意行銷'
        elif mid in recent_set: reason = '7天內已發過'
        else: reason = ''
        for i, (t, why) in enumerate(trig):
            rr = reason if (reason or i == 0) else '優先順序較低'
            rows.append(dict(日期=T.isoformat(), 會員編號=mid, 姓名=r['姓名'], 性別=r['性別'], 分館=r['分館'],
                             觸發=t, 觸發依據=why, 是否發送='發送' if rr == '' else '不發', 不發原因=rr,
                             會籍到期日=str(exp) if exp else ('月繳（無到期日）' if is_mem else ''),
                             同意狀態=act, 偏好課程=r['偏好課程'], 櫃台備註=r['櫃台備註']))
    return pd.DataFrame(rows)
