import type { Candidate } from '../types'
import { CARE_TYPES, plateOf, rank } from '../care'

/**
 * 今日名單的槓鈴：要發的每一位會員是一片槓片，依重要程度由內往外排（越重要越大片）。
 * 槓片點下去會捲到那位會員。
 */
export default function PlateBar({ send, removed, skipped }: { send: Candidate[]; removed: Set<string>; skipped: number }) {
  const plates = [...send].sort((a, b) => rank(a.trigger) - rank(b.trigger))
  const kept = plates.filter(p => !removed.has(p.memberId)).length
  return (
    <figure className="barbell-fig">
      <div className="barbell" role="list" aria-label={`今天要發 ${kept} 則關懷訊息`}>
        <span className="bar-end" aria-hidden="true" />
        <span className="collar" aria-hidden="true" />
        <span className="plates">
          {plates.map(p => (
            <a key={p.memberId} role="listitem" href={`#m-${p.memberId}`}
              onClick={e => { e.preventDefault(); document.getElementById(`m-${p.memberId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }) }}
              className={`plate p-${plateOf(p.trigger)} r${rank(p.trigger)}${removed.has(p.memberId) ? ' is-off' : ''}`}
              title={`${p.memberId}｜${p.trigger}｜${p.branch}`}>
              <span className="sr-only">{p.memberId} {p.trigger}</span>
            </a>
          ))}
        </span>
        <span className="collar" aria-hidden="true" />
        <span className="bar-shaft" aria-hidden="true" />
      </div>
      <figcaption className="barbell-cap">
        <span className="load"><b className="num">{kept}</b> 則要發{removed.size > 0 && <>（已拿掉 {removed.size}）</>}</span>
        <span className="legend">
          {CARE_TYPES.map(t => {
            const n = send.filter(s => s.trigger === t.key).length
            return n > 0 && <span key={t.key} className="legend-item"><span className={`plate-dot plate-dot--sm p-${t.plate}`} />{t.key} <span className="num">{n}</span></span>
          })}
        </span>
        <span className="muted">另有 <span className="num">{skipped}</span> 筆符合條件但不發</span>
      </figcaption>
    </figure>
  )
}
