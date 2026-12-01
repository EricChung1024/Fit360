import { useMemo, useState } from 'react'
import { api, ApiError } from '../api'
import type { Candidate, SendLog } from '../types'
import { MAX_LEN, SKIP_REASONS, dayLabel, rank, CARE_TYPES } from '../care'
import { useApi, Status, TypeTag, type PageProps } from '../components/common'
import PlateBar from '../components/PlateBar'

const TODAY = '2026-11-02' // 題目設定的「今天」

export default function Daily(props: PageProps) {
  const { session } = props
  const canConfirm = session.role === 'Marketing'
  const [date, setDate] = useState(TODAY)
  const list = useApi<Candidate[]>(`/api/care/daily?date=${date}`, props)
  const log = useApi<SendLog[]>(`/api/care/log?date=${date}`, props)
  const [edits, setEdits] = useState<Record<string, string>>({})
  const [removed, setRemoved] = useState<Set<string>>(new Set())
  const [confirming, setConfirming] = useState(false)
  const [confirmError, setConfirmError] = useState<ApiError | null>(null)

  const rows = list.data ?? []
  const send = useMemo(() => rows.filter(r => r.send).sort((a, b) => rank(a.trigger) - rank(b.trigger) || a.memberId.localeCompare(b.memberId)), [rows])
  const skipped = rows.filter(r => !r.send)
  const confirmed = (log.data ?? []).length > 0
  const d = dayLabel(date)

  const text = (c: Candidate) => edits[c.memberId] ?? c.draftMessage ?? ''
  const problems = (c: Candidate) => {
    const t = text(c); const p: string[] = []
    const offer = CARE_TYPES.find(x => x.key === c.trigger)?.offer
    if (t.length > MAX_LEN) p.push(`超過 ${MAX_LEN} 字`)
    if (offer && !t.includes(offer)) p.push(`要保留「${offer}」`)
    if (!t.includes('退訂')) p.push('要保留退訂說明')
    return p
  }
  const keep = send.filter(c => !removed.has(c.memberId))
  const blocked = keep.some(c => problems(c).length > 0)

  function changeDate(v: string) { setDate(v); setEdits({}); setRemoved(new Set()); setConfirmError(null) }
  function toggle(id: string) { setRemoved(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n }) }

  async function confirm() {
    setConfirming(true); setConfirmError(null)
    try {
      await api<SendLog[]>('/api/care/confirm', session, {
        method: 'POST',
        body: JSON.stringify({ date, items: keep.map(c => ({ memberId: c.memberId, trigger: c.trigger, message: text(c) })) }),
      })
      log.reload()
    } catch (e) { const err = e as ApiError; if (err.status === 401) props.onExpired(); else setConfirmError(err) }
    finally { setConfirming(false) }
  }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1 className="day"><span className="num day-md">{d.md}</span><span className="day-week">{d.week}</span>關懷名單</h1>
          <p className="muted">{session.branch ? `${session.branch}的會員` : '全部 5 間分館'}，資料算到前一天為止。</p>
        </div>
        <label className="field">
          <span>日期</span>
          <input type="date" value={date} onChange={e => changeDate(e.target.value)} />
        </label>
      </header>

      <Status loading={list.loading} error={list.error} />

      {list.data && (
        <>
          <PlateBar send={send} removed={confirmed ? new Set() : removed} skipped={skipped.length} />

          {confirmed && (
            <section className="sent-banner" aria-live="polite">
              <h2>已確認發送 {log.data!.length} 則</h2>
              <p>確認者 {log.data![0].confirmedBy}。
                有綁定 LINE 的 {log.data!.filter(l => l.status === '待推播').length} 則等待推播（LINE 官方帳號接上後送出），
                其餘 {log.data!.filter(l => l.status === '未綁定').length} 則記為「未綁定」，7 天內同樣不會再發。</p>
            </section>
          )}

          <section aria-labelledby="send-h">
            <h2 id="send-h" className="section-h">要發送 <span className="num">{send.length}</span></h2>
            {send.length === 0 && <p className="empty">這天沒有人符合關懷條件。換一天看看，或確認資料已匯入。</p>}
            <ol className="cards">
              {(confirmed ? send.filter(c => log.data!.some(l => l.memberId === c.memberId)) : send).map(c => {
                const off = removed.has(c.memberId) && !confirmed
                const sentText = log.data?.find(l => l.memberId === c.memberId)?.message
                const p = problems(c)
                return (
                  <li key={c.memberId} id={`m-${c.memberId}`} className={`card${off ? ' is-off' : ''}`}>
                    <div className="card-top">
                      <TypeTag trigger={c.trigger} />
                      <span className="member"><b>{c.name}</b><span className="muted">{c.memberId}｜{c.branch}</span></span>
                      <span className={`line-pill${c.lineBound ? ' on' : ''}`}>{c.lineBound ? 'LINE 已綁定' : '未綁定 LINE'}</span>
                    </div>
                    <p className="basis">{c.triggerBasis}</p>
                    {canConfirm && !confirmed ? (
                      <>
                        <label className="sr-only" htmlFor={`t-${c.memberId}`}>{c.memberId} 的訊息</label>
                        <textarea id={`t-${c.memberId}`} value={text(c)} disabled={off} rows={3}
                          onChange={e => setEdits(s => ({ ...s, [c.memberId]: e.target.value }))} />
                        <div className="card-foot">
                          <span className={`count${text(c).length > MAX_LEN ? ' bad' : ''}`}><span className="num">{text(c).length}</span>/{MAX_LEN} 字</span>
                          {!off && p.length > 0 && <span className="bad">{p.join('、')}</span>}
                          {edits[c.memberId] !== undefined && !off &&
                            <button className="link-btn" onClick={() => setEdits(s => { const n = { ...s }; delete n[c.memberId]; return n })}>還原文案</button>}
                          <button className="ghost-btn" onClick={() => toggle(c.memberId)}>{off ? '加回名單' : '這次不發'}</button>
                        </div>
                      </>
                    ) : (
                      <p className="msg">{sentText ?? c.draftMessage}</p>
                    )}
                  </li>
                )
              })}
            </ol>
          </section>

          <section aria-labelledby="skip-h">
            <h2 id="skip-h" className="section-h">不發送 <span className="num">{skipped.length}</span></h2>
            <p className="muted">每一位都記了原因，店長問起時可以直接回答。</p>
            {SKIP_REASONS.map(r => {
              const items = skipped.filter(s => s.skipReason === r)
              if (items.length === 0) return null
              return (
                <details key={r} className="skip">
                  <summary><span>{r}</span><span className="num">{items.length}</span></summary>
                  <ul>
                    {items.map(s => (
                      <li key={s.memberId + s.trigger}>
                        <TypeTag trigger={s.trigger} />
                        <span>{s.name}<span className="muted">｜{s.memberId}｜{s.branch}</span></span>
                        <span className="muted">{s.triggerBasis}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              )
            })}
          </section>

          {canConfirm && !confirmed && send.length > 0 && (
            <div className="confirm-bar">
              {confirmError && (
                <div className="notice notice--error" role="alert">
                  {confirmError.message}
                  {confirmError.details.length > 0 && <ul>{confirmError.details.map(x => <li key={x}>{x}</li>)}</ul>}
                </div>
              )}
              <div className="confirm-row">
                <span>{blocked ? '有訊息不符合規定，修改後才能確認。' : `確認後以「${session.name}」記錄發送。`}</span>
                <button className="primary-btn" disabled={confirming || blocked || keep.length === 0} onClick={confirm}>
                  {confirming ? '確認中…' : `確認發送 ${keep.length} 則`}
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
