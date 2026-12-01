import type { ImportReport } from '../types'
import { useApi, Status, type PageProps } from '../components/common'

export default function ImportCheck(props: PageProps) {
  const q = useApi<ImportReport>('/api/admin/import-report', props)
  const r = q.data
  const when = r ? new Date(r.importedAtUtc).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false }) : ''
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>資料檢查</h1>
          <p className="muted">每次匯入會員系統的資料，系統會統一格式並找出要注意的狀況。這裡只列會員編號。</p>
        </div>
      </header>
      <Status loading={q.loading} error={q.error} />
      {r && (
        <>
          <p>最近一次匯入：<b className="num">{when}</b></p>
          <div className="two-col">
            <section aria-labelledby="files-h">
              <h2 id="files-h" className="section-h">讀入的檔案</h2>
              <ul className="kv">
                {r.report.files.map(f => <li key={f.table + f.file}><span>{f.table}<span className="muted">{f.file}</span></span><span className="num">{f.rows.toLocaleString()}</span></li>)}
              </ul>
            </section>
            <section aria-labelledby="fix-h">
              <h2 id="fix-h" className="section-h">自動修正的格式</h2>
              <ul className="kv">
                {Object.entries(r.report.fixes).map(([k, v]) => <li key={k}><span>{k}</span><span className="num">{v}</span></li>)}
              </ul>
            </section>
          </div>
          <section aria-labelledby="chk-h">
            <h2 id="chk-h" className="section-h">需要注意的狀況</h2>
            <ul className="checks">
              {r.report.checks.map(c => (
                <li key={c.item} className={c.count === 0 ? 'ok' : 'warn'}>
                  <div className="check-top"><span>{c.item}</span><span className="num">{c.count}</span></div>
                  {c.note && <p className="muted">{c.note}</p>}
                  {c.sampleMemberIds.length > 0 && <p className="ids">{c.sampleMemberIds.join('、')}{c.count > c.sampleMemberIds.length && ' …'}</p>}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  )
}
