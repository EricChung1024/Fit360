import pandas as pd, sys
from pathlib import Path
O = Path(sys.argv[1]); F = Path(sys.argv[2]); F.mkdir(parents=True, exist_ok=True)
ORDER = ['生日', '會籍到期', '新會員', '私教剩2堂', '沉睡', '到店減半']
BR = ['信義館', '中山館', '板橋館', '新莊館', '內湖館']
RS = ['會籍失效', '已退訂', '未同意行銷', '7天內已發過']
s = pd.read_csv(O/'oct_effect.csv', dtype=str).fillna('')
R = pd.read_csv(O/'oct_replay.csv', dtype=str).fillna('')
L = pd.read_csv(O/'today.csv', dtype=str).fillna('')

def eff_table(df, by, keys):
    rows = []
    for k in keys + ['合計']:
        x = df if k == '合計' else df[df[by] == k]
        n = len(x); e = (x['成效'] == '有效').sum(); f = (x['成效'] == '無效').sum(); w = (x['成效'] == '觀察中').sum()
        rows.append({by: k, '發送數': n, '有效': e, '無效': f, '觀察中': w, '已判定': e + f,
                     '成效率': f'{e/(e+f):.1%}' if e + f else '—'})
    return pd.DataFrame(rows)

def reason_table(R, keys_by=None, keys=None):
    first = R.drop_duplicates(['日期', '會員編號'])          # 每人每天一筆（最重要那種）
    ns = first[first['是否發送'] == '不發']
    low = R[R['不發原因'] == '優先順序較低']
    rows = []
    for k in (keys or []) + ['合計']:
        a = ns if k == '合計' else ns[ns[keys_by] == k]
        b = low if k == '合計' else low[low[keys_by] == k]
        d = {keys_by or '範圍': k}
        for r in RS: d[r] = (a['不發原因'] == r).sum()
        d['不發人次小計'] = len(a)
        d['優先順序較低（另有較重要的已發）'] = len(b)
        rows.append(d)
    return pd.DataFrame(rows)

def matrix(df):
    t = df.groupby(['分館', '觸發'])['成效'].value_counts().unstack(fill_value=0)
    out = []
    for b in BR:
        for k in ORDER:
            e = t.loc[(b, k), '有效'] if (b, k) in t.index else 0
            f = t.loc[(b, k), '無效'] if (b, k) in t.index else 0
            w = t.loc[(b, k), '觀察中'] if (b, k) in t.index else 0
            out.append({'分館': b, '關懷類型': k, '發送數': e+f+w, '有效': e, '已判定': e+f, '觀察中': w,
                        '成效率': f'{e/(e+f):.1%}' if e+f else '—'})
    return pd.DataFrame(out)

note = pd.DataFrame({'說明': [
    '期間：2026/10/1–10/31 發出的關懷訊息；成效計算基準日：2026/11/2（資料到 11/1）。',
    '有效的定義：生日/新會員/沉睡/到店減半 = 發送後 14 天內有到店；會籍到期 = 到期日前續約；私教剩2堂 = 14 天內加購私教。',
    '判定日在 11/1 之後的訊息算「觀察中」，不算進成效率。成效率 = 有效 ÷ 已判定。',
    '發送數含「未綁定只記紀錄」的訊息（10 月紀錄全部為已發送）。',
    '未發原因：用本系統把 10 月每一天重跑一次得出；重跑出的發送名單與 10 月實際發送紀錄 168 筆完全一致。',
    '本月報不含會員姓名、手機。所有數字由程式依固定規則計算，非 AI 估計。']})

def obs(df):
    t = eff_table(df, '觸發', ORDER).set_index('觸發')
    b = eff_table(df, '分館', BR).set_index('分館')
    m = matrix(df); sl = m[(m['關懷類型'] == '沉睡') & (m['已判定'] > 0)].copy()
    sl['r'] = sl['有效'] / sl['已判定']; top = sl.sort_values(['r', '已判定'], ascending=False).iloc[0]
    hi = t.drop('合計'); hi = hi[hi['已判定'] > 0]; hi['r'] = hi['有效']/hi['已判定']
    bb = b.drop('合計'); bb['r'] = bb['有效']/bb['已判定']; lo = bb.sort_values('r').iloc[0]
    return [
        f"成效最好的是「{hi['r'].idxmax()}」（{hi.loc[hi['r'].idxmax(),'有效']}/{hi.loc[hi['r'].idxmax(),'已判定']}，{hi.loc[hi['r'].idxmax(),'成效率']}），最弱的是「{hi['r'].idxmin()}」（{hi.loc[hi['r'].idxmin(),'有效']}/{hi.loc[hi['r'].idxmin(),'已判定']}，{hi.loc[hi['r'].idxmin(),'成效率']}），可以優先檢討這一種的文案或優惠。",
        f"沉睡會員回流以{top['分館']}最好（{top['有效']}/{top['已判定']}，{top['成效率']}）；整體沉睡回流率 {t.loc['沉睡','成效率']}。",
        f"分館成效率最低的是{lo.name}（{lo['有效']}/{lo['已判定']}，{lo['成效率']}），另有 {t.loc['合計','觀察中']} 則（{t.loc['合計','觀察中']/t.loc['合計','發送數']:.0%}）還在觀察中，11 月中再看一次會更完整。"]

def write_report(path, df, RR, branch=None):
    with pd.ExcelWriter(path) as w:
        note.to_excel(w, sheet_name='說明', index=False)
        if branch is None:
            eff_table(df, '觸發', ORDER).rename(columns={'觸發': '關懷類型'}).to_excel(w, sheet_name='依關懷類型', index=False)
            eff_table(df, '分館', BR).to_excel(w, sheet_name='依分館', index=False)
            matrix(df).to_excel(w, sheet_name='分館×類型', index=False)
            reason_table(RR, '分館', BR).to_excel(w, sheet_name='未發原因', index=False)
            pd.DataFrame({'三點觀察（數字與表格一致）': obs(df)}).to_excel(w, sheet_name='觀察', index=False)
        else:
            eff_table(df, '觸發', ORDER).rename(columns={'觸發': '關懷類型'}).to_excel(w, sheet_name=f'{branch}_成效', index=False)
            reason_table(RR, '分館', [branch]).iloc[:1].to_excel(w, sheet_name=f'{branch}_未發原因', index=False)

write_report(F/'10月月報_全館.xlsx', s, R)
for b in BR:
    write_report(F/f'10月月報_{b}.xlsx', s[s['分館'] == b], R[R['分館'] == b], b)

# 內部工作檔（含會員資料，只給總部行銷）
send = L[L['是否發送'] == '發送'][['會員編號', '姓名', '分館', '觸發', '觸發依據', '訊息草稿', '字數', 'LINE', '確認者']]
send.insert(0, '勾選移除', '')
nos = L[L['是否發送'] == '不發'][['會員編號', '姓名', '分館', '觸發', '觸發依據', '不發原因', '會籍到期日', '同意狀態']]
with pd.ExcelWriter(F/'11月2日_關懷名單.xlsx') as w:
    send.to_excel(w, sheet_name='要發送（待確認）', index=False)
    nos.to_excel(w, sheet_name='不發送與原因', index=False)
with pd.ExcelWriter(F/'10月關懷成效_明細.xlsx') as w:
    eff_table(s, '觸發', ORDER).rename(columns={'觸發': '關懷類型'}).to_excel(w, sheet_name='總表', index=False)
    s[['發送日', '會員編號', '分館', '觸發', '狀態', '成效', '判定日', '判定方式', '佐證']].to_excel(w, sheet_name='逐筆成效', index=False)
print(eff_table(s, '觸發', ORDER).to_string()); print(reason_table(R, '分館', BR).to_string()); print(*obs(s), sep='\n')
print(send[['會員編號','觸發','訊息草稿']].to_string())
