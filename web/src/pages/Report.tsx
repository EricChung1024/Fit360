import { useState } from 'react'
import type { MonthlyReport } from '../types'
import { BRANCHES, CARE_TYPES, SKIP_REASONS, pct } from '../care'
import { useApi, Status, TypeTag, RateBar, type PageProps } from '../components/common'

export default function Report(props: PageProps) {
  const isStore = props.session.role === 'StoreManager'
  const [month, setMonth] = useState('2026-10')
  const [asOf, setAsOf] = useState('2026-11-02')
  const [branch, setBranch] = useState('')
  const [y, m] = month.split('-').map(Number)
  const q = useApi<MonthlyReport>(`/api/reports/monthly?year=${y}&month=${m}&asOf=${asOf}${branch ? `&branch=${encodeURIComponent(branch)}` : ''}`, props)
  const r = q.data
  const reasons = SKIP_REASONS.filter(x => x !== '優先順序較低')

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>{r ? `${r.year} 年 ${r.month} 月月報｜${r.scope}` : '月報'}</h1>
          <p className="muted">只有統計數字，沒有會員姓名和手機，可以放心轉給店長。</p>
        </div>
        <div className="fields">
          <label className="field"><span>月份</span><input type="month" value={month} onChange={e => setMonth(e.target.value)} /></label>
          <label className="field"><span>計算到</span><input type="date" value={asOf} onChange={e => setAsOf(e.target.value)} /></label>
          {!isStore && (
            <label className="field"><span>範圍</span>
              <select value={branch} onChange={e => setBranch(e.target.value)}>
                <option value="">全館</option>{BRANCHES.map(b => <option key={b}>{b}</option>)}
              </select>
            </label>
          )}
        </div>
      </header>
      <Status loading={q.loading} error={q.error} />
      {r && (
        <>
          <section className="observe" aria-labelledby="obs-h">
            <h2 id="obs-h" className="section-h">本月觀察</h2>
            <ol>{r.observations.map(o => <li key={o}>{o}</li>)}</ol>
          </section>

          <section aria-labelledby="type-h">
            <h2 id="type-h" className="section-h">各關懷類型</h2>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th scope="col">關懷</th><th scope="col">發送</th><th scope="col">有效</th><th scope="col">已判定</th><th scope="col">觀察中</th><th scope="col">成效率</th></tr></thead>
                <tbody>
                  {r.byType.map(x => (
                    <tr key={x.key} className={x.key === '合計' ? 'total' : undefined}>
                      <th scope="row">{x.key === '合計' ? '合計' : <TypeTag trigger={x.key} />}</th>
                      <td className="num">{x.sent}</td><td className="num">{x.effective}</td><td className="num">{x.decided}</td>
                      <td className="num">{x.observing}</td><td><RateBar rate={x.rate} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {r.byBranch.length > 2 && (
            <section aria-labelledby="grid-h">
              <h2 id="grid-h" className="section-h">分館 × 關懷類型成效率</h2>
              <div className="table-wrap">
                <table className="table grid">
                  <thead><tr><th scope="col">分館</th>{CARE_TYPES.map(t => <th key={t.key} scope="col"><TypeTag trigger={t.key} /></th>)}<th scope="col">分館合計</th></tr></thead>
                  <tbody>
                    {r.byBranch.filter(b => b.key !== '合計').map(b => (
                      <tr key={b.key}>
                        <th scope="row">{b.key}</th>
                        {CARE_TYPES.map(t => {
                          const c = r.branchByType.find(x => x.branch === b.key && x.row.key === t.key)!.row
                          return <td key={t.key} className="num" title={`${c.effective}/${c.decided}，發送 ${c.sent}`}>
                            {pct(c.rate)}<span className="frac">{c.effective}/{c.decided}</span></td>
                        })}
                        <td className="num strong">{pct(b.rate)}<span className="frac">{b.effective}/{b.decided}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section aria-labelledby="skip-h">
            <h2 id="skip-h" className="section-h">沒發的原因（人次）</h2>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th scope="col">範圍</th>{reasons.map(x => <th key={x} scope="col">{x}</th>)}<th scope="col">小計</th><th scope="col">另：同天有更優先的關懷</th></tr></thead>
                <tbody>
                  {r.skipReasons.map(s => (
                    <tr key={s.key} className={s.key === '合計' ? 'total' : undefined}>
                      <th scope="row">{s.key}</th>
                      {reasons.map(x => <td key={x} className="num">{s.byReason[x] ?? 0}</td>)}
                      <td className="num">{s.total}</td><td className="num">{s.lowerPriority}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  )
}
