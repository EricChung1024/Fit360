import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import type { Session, Staff } from '../types'

const GROUPS = [
  { title: '行銷專員', hint: '確認每日名單與文案、發送' },
  { title: '行銷主管', hint: '看成效與全館月報' },
  { title: '店長', hint: '只看自己分館的名單與月報' },
]

export default function Login({ onLogin }: { onLogin: (s: Session) => void }) {
  const [staff, setStaff] = useState<Staff[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  useEffect(() => {
    api<Staff[]>('/api/auth/staff', null).then(setStaff).catch((e: ApiError) =>
      setError(e.status === 404 ? '展示登入沒有開啟，或還沒匯入人員資料。' : e.message))
  }, [])

  async function pick(s: Staff) {
    setBusy(s.staffId); setError(null)
    try {
      const r = await api<Omit<Session, 'token'> & { token: string }>('/api/auth/dev-token', null,
        { method: 'POST', body: JSON.stringify({ staffId: s.staffId }) })
      onLogin({ token: r.token, role: r.role, name: r.name, title: r.title, branch: r.branch })
    } catch (e) { setError((e as ApiError).message) } finally { setBusy(null) }
  }

  return (
    <div className="login">
      <div className="login-head">
        <div className="brand brand--dark"><span className="brand-mark" aria-hidden="true" /><span>Fit360</span></div>
        <h1>超派健身聚樂館 會員關懷</h1>
        <p className="muted">展示版：選一位人員登入，看到的頁面依職務不同。</p>
      </div>
      {error && <p className="notice notice--error" role="alert">{error}</p>}
      {!staff && !error && <p className="notice">讀取人員名單…</p>}
      {staff && GROUPS.map(g => (
        <section key={g.title} className="login-group">
          <h2>{g.title}<span className="muted">{g.hint}</span></h2>
          <div className="staff-list">
            {staff.filter(s => s.title === g.title).map(s => (
              <button key={s.staffId} className="staff" onClick={() => pick(s)} disabled={busy !== null}>
                <span className="staff-name">{s.name}</span>
                <span className="staff-unit">{s.unit}</span>
                {busy === s.staffId && <span className="muted">登入中…</span>}
              </button>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
