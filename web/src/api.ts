import type { Session } from './types'

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? ''
const KEY = 'fit360.session'

export function loadSession(): Session | null {
  try { const raw = localStorage.getItem(KEY); return raw ? JSON.parse(raw) as Session : null } catch { return null }
}
export function saveSession(s: Session | null) {
  try { if (s) localStorage.setItem(KEY, JSON.stringify(s)); else localStorage.removeItem(KEY) } catch { /* 瀏覽器不允許儲存時，只是下次要重新登入 */ }
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public details: string[] = []) { super(message) }
}

export async function api<T>(path: string, session: Session | null, init?: RequestInit): Promise<T> {
  if (import.meta.env.VITE_DEMO === '1') return (await import('./demo')).demoApi<T>(path, session, init)
  let res: Response
  try {
    res = await fetch(BASE + path, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...(session ? { Authorization: `Bearer ${session.token}` } : {}), ...init?.headers },
    })
  } catch {
    throw new ApiError(0, '連不到伺服器。免費主機閒置後會睡著，等 30 秒再試一次。')
  }
  if (res.ok) return res.json() as Promise<T>
  const text = await res.text()
  let details: string[] = []
  try { details = (JSON.parse(text).errors as string[]) ?? [] } catch { /* 不是 JSON */ }
  const msg = res.status === 401 ? '登入已過期，請重新登入。'
    : res.status === 403 ? '你的職務看不到這一頁。'
    : res.status === 404 && text ? text.replace(/^"|"$/g, '')
    : details.length ? '有幾則訊息不符合規定，請修改後再確認。' : `伺服器回應錯誤（${res.status}）`
  throw new ApiError(res.status, msg, details)
}
