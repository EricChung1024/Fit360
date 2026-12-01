import { useState } from 'react'
import type { Effect as Row } from '../types'
import { BRANCHES, CARE_TYPES } from '../care'
import { useApi, Status, TypeTag, RateBar, type PageProps } from '../components/common'

const RESULTS = ['有效', '無效', '觀察中'] as const

export default function Effect(props: PageProps) {
  const [month, setMonth] = useState('2026-10')
  const [asOf, setAsOf] = useState('2026-11-02')
  const [type, setType] = useState('')
  const [branch, setBranch] = useState('')
  const [result, setResult] = useState('')
  const [y, m] = month.split('-').map(Number)
  const q = useApi<Row[]>(`/api/care/effectiveness?year=${y}&month=${m}&asOf=${asOf}`, props)
  const all = q.data ?? []
  const rows = all.filter(r => (!type || r.trigger === type) && (!branch || r.branch === branch) && (!result || r.result === result))

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>關懷成效</h1>
          <p className="muted">成效率 = 有效 ÷（有效＋無效）。判定日還沒到的算「觀察中」，不算進去。</p>
        </div>
        <div className="fields">
          <label className="field"><span>發送月份</span><input type="month" value={month} onChange={e => setMonth(e.target.value)} /></label>
          <label className="field"><span>計算到</span><input type="date" value={asOf} onChange={e => setAsOf(e.target.value)} /></label>
        </div>
      </header>
      <Status loading={q.loading} error={q.error} />
      {q.data && (
        <>
          <div className="table-wrap">
            <table className="table">
              <caption className="sr-only">各關懷類型成效</caption>
              <thead><tr><th scope="col">關懷</th><th scope="col">發送</th><th scope="col">有效</th><th scope="col">無效</th><th scope="col">觀察中</th><th scope="col">成效率</th></tr></thead>
              <tbody>
                {[...CARE_TYPES.map(t => t.key), '合計'].map(k => {
                  const x = k === '合計' ? all : all.filter(r => r.trigger === k)
                  const e = x.filter(r => r.result === '有效').length, f = x.filter(r => r.result === '無效').length
                  return (
                    <tr key={k} className={k === '合計' ? 'total' : undefined}>
                      <th scope="row">{k === '合計' ? '合計' : <TypeTag trigger={k} />}</th>
                      <td className="num">{x.length}</td><td className="num">{e}</td><td className="num">{f}</td>
                      <td className="num">{x.length - e - f}</td><td><RateBar rate={e + f ? e / (e + f) : null} /></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <section aria-labelledby="detail-h">
            <h2 id="detail-h" className="section-h">逐筆明細 <span className="num">{rows.length}</span></h2>
            <div className="filters">
              <select aria-label="關懷類型" value={type} onChange={e => setType(e.target.value)}>
                <option value="">全部類型</option>{CARE_TYPES.map(t => <option key={t.key}>{t.key}</option>)}
              </select>
              <select aria-label="分館" value={branch} onChange={e => setBranch(e.target.value)}>
                <option value="">全部分館</option>{BRANCHES.map(b => <option key={b}>{b}</option>)}
              </select>
              <select aria-label="結果" value={result} onChange={e => setResult(e.target.value)}>
                <option value="">全部結果</option>{RESULTS.map(r => <option key={r}>{r}</option>)}
              </select>
            </div>
            {rows.length === 0 ? <p className="empty">沒有符合篩選條件的訊息。</p> : (
              <div className="table-wrap">
                <table className="table table--dense">
                  <thead><tr><th scope="col">發送日</th><th scope="col">會員</th><th scope="col">分館</th><th scope="col">關懷</th><th scope="col">結果</th><th scope="col">怎麼判定</th><th scope="col">佐證</th></tr></thead>
                  <tbody>
                    {rows.map(r => (
                      <tr key={r.sendDate + r.memberId}>
                        <td className="num">{r.sendDate.slice(5)}</td><td>{r.memberId}</td><td>{r.branch}</td>
                        <td><TypeTag trigger={r.trigger} /></td>
                        <td><span className={`result r-${r.result}`}>{r.result}</span></td>
                        <td className="muted">{r.basis}</td><td className="muted">{r.evidence || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}
