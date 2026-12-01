import { useEffect, useState } from 'react'
import { loadSession, saveSession } from './api'
import type { Role, Session } from './types'
import Login from './pages/Login'
import Daily from './pages/Daily'
import Effect from './pages/Effect'
import Report from './pages/Report'
import ImportCheck from './pages/ImportCheck'

type Page = 'daily' | 'effect' | 'report' | 'import'
const PAGES: { key: Page; label: string; roles: Role[] }[] = [
  { key: 'daily', label: '今日名單', roles: ['Marketing', 'MarketingManager', 'StoreManager'] },
  { key: 'effect', label: '關懷成效', roles: ['Marketing', 'MarketingManager'] },
  { key: 'report', label: '月報', roles: ['Marketing', 'MarketingManager', 'StoreManager'] },
  { key: 'import', label: '資料檢查', roles: ['Marketing', 'MarketingManager'] },
]

function pageFromHash(): Page {
  const h = window.location.hash.replace(/^#\/?/, '') as Page
  return PAGES.some(p => p.key === h) ? h : 'daily'
}

export default function App() {
  const [session, setSession] = useState<Session | null>(loadSession)
  const [page, setPage] = useState<Page>(pageFromHash)

  useEffect(() => {
    const on = () => setPage(pageFromHash())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])

  if (!session) return <Login onLogin={s => { saveSession(s); setSession(s) }} />

  const visible = PAGES.filter(p => p.roles.includes(session.role))
  const current = visible.some(p => p.key === page) ? page : 'daily'
  const logout = () => { saveSession(null); setSession(null) }

  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          <span>Fit360</span>
        </div>
        <nav className="nav" aria-label="主要頁面">
          {visible.map(p => (
            <a key={p.key} href={`#${p.key}`} className="nav-link" aria-current={current === p.key ? 'page' : undefined}>{p.label}</a>
          ))}
        </nav>
        <div className="who">
          <div className="who-name">{session.name}</div>
          <div className="who-role">{session.title}{session.branch ? `｜${session.branch}` : '｜總部'}</div>
          <button className="link-btn" onClick={logout}>登出</button>
        </div>
      </aside>
      <main className="main">
        {current === 'daily' && <Daily session={session} onExpired={logout} />}
        {current === 'effect' && <Effect session={session} onExpired={logout} />}
        {current === 'report' && <Report session={session} onExpired={logout} />}
        {current === 'import' && <ImportCheck session={session} onExpired={logout} />}
      </main>
    </div>
  )
}
