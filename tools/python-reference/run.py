import sys, datetime as dt, pandas as pd
sys.path.insert(0, sys.argv[2])
from engine import *
data = load()
OUT = Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)
TODAY = dt.date(2026, 11, 2)

SAFE_NOTE = {'喜歡晚上來': '晚上', '上班族，週末才有空': '週末'}
def title(r): return r['姓名'][0] + ('先生' if r['性別'] == '男' else '小姐')
def msg(r):
    n, b, c = title(r), r['分館'], r['偏好課程']
    when = SAFE_NOTE.get(r['櫃台備註'], '')   # 只用白名單備註；健康/體重/奇怪指示一律不用
    t = r['觸發']
    if t == '生日': x = f'{n}生日快樂！{b}送你生日當月免費團課 1 堂，期待在{c}課幫你慶生。'
    elif t == '會籍到期':
        e = dt.date.fromisoformat(r['會籍到期日'])
        x = f'{n}您好，您的會籍將在 {e.month}/{e.day} 到期，到期前續約享 95 折，{b}的{c}課繼續陪你練。'
    elif t == '新會員': x = f'{n}歡迎加入超派！入會一週了，在{b}練得習慣嗎？送你免費體態檢測 1 次，幫你把{c}練得更順。'
    elif t == '私教剩2堂': x = f'{n}您好，你的私教課只剩 2 堂囉！現在加購私教 10 堂送 1 堂，{b}教練繼續陪你進步。'
    elif t == '沉睡': x = f'{n}好久不見！{b}想你了，回店可免費帶 1 位朋友體驗，{when + "一起" if when else "一起"}回來上{c}吧。'
    else: x = f'{n}最近比較忙嗎？{b}送你免費團課 1 堂，{when + "有空" if when else "有空"}回來上{c}動一動。'
    x += '回覆「退訂」可停止接收。'
    assert len(x) <= 150, x
    return x

# ---------- 1. 今天（11/2）名單 ----------
L = run_day(TODAY, data)
L['訊息草稿'] = [msg(r) if r['是否發送'] == '發送' else '' for _, r in L.iterrows()]
L['字數'] = L['訊息草稿'].str.len()
line = pd.read_csv(Path(sys.argv[1])/'line.csv', dtype=str)
bound = set(line[line['類型'] == '會員']['編號'])
L['LINE'] = ['已綁定（測試會員）' if mid in bound else '未綁定→記錄「未綁定」' for mid in L['會員編號']]
L.loc[L['是否發送'] != '發送', 'LINE'] = ''
L['確認者'] = ''
L.to_csv(OUT/'today.csv', index=False)

# ---------- 2. 10 月成效 ----------
s = data['s'].copy(); c = data['c']; p = data['p']; m = data['m']
YEST = TODAY - DAY
def eff(r):
    D0 = dt.date.fromisoformat(r['發送日']); mid = r['會員編號']; t = r['觸發']
    if t in ('生日', '新會員', '沉睡', '到店減半'):
        judge = D0 + 14*DAY
        hit = c[(c['會員編號'] == mid) & (c['date'] > D0) & (c['date'] <= judge)]
        hit0 = c[(c['會員編號'] == mid) & (c['date'] >= D0) & (c['date'] <= judge)]
        basis = f'{D0+DAY}~{judge} 是否到店'
        if judge > YEST: return pd.Series(['觀察中', str(judge), basis, ''])
        return pd.Series(['有效' if len(hit) else '無效', str(judge), basis, str(hit['date'].min()) if len(hit) else ('（只有發送當天有到店）' if len(hit0) else '')])
    if t == '私教剩2堂':
        judge = D0 + 14*DAY
        hit = p[(p['會員編號'] == mid) & (p['類型'] == '私教課') & (p['日期'] > str(D0)) & (p['日期'] <= str(judge))]
        basis = f'{D0+DAY}~{judge} 是否加購私教'
        if judge > YEST: return pd.Series(['觀察中', str(judge), basis, ''])
        return pd.Series(['有效' if len(hit) else '無效', str(judge), basis, ', '.join(hit['單號'])])
    # 會籍到期：到期日之前續約
    exp, src, _ = expiry_on(mid, D0, p, m.set_index('會員編號').loc[mid, '會籍到期日'])
    judge = exp - DAY
    hit = p[(p['會員編號'] == mid) & (p['類型'] == '續約') & (p['日期'] > str(D0)) & (p['日期'] < str(exp))]
    basis = f'到期日 {exp} 前是否續約'
    if judge > YEST: return pd.Series(['觀察中', str(judge), basis, ''])
    return pd.Series(['有效' if len(hit) else '無效', str(judge), basis, ', '.join(hit['單號'])])
s[['成效', '判定日', '判定方式', '佐證']] = s.apply(eff, axis=1)
s.to_csv(OUT/'oct_effect.csv', index=False)

# ---------- 3. 10 月回放：如果每天用本系統跑 ----------
rep = []
for i in range(31):
    T = dt.date(2026, 10, 1) + i*DAY
    rep.append(run_day(T, data))
R = pd.concat(rep); R.to_csv(OUT/'oct_replay.csv', index=False)
print('today rows', len(L), L['是否發送'].value_counts().to_dict())
print(s['成效'].value_counts().to_dict())
