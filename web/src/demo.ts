// 展示版：不連後端，用預先算好的 11/2 名單與 10 月資料回應（VITE_DEMO=1 才會打包進來）。
// 資料檔 demo-fixtures.json 由 scripts-make-demo.mjs 從本機 API 產生，含會員姓名，不進版控。
import { ApiError } from './api'
import type { Candidate, SendLog, Session } from './types'

type Fixtures = { staff: unknown[]; sessions: Record<string, Omit<Session, 'token'> & { token: string }>; data: Record<string, unknown> }
let fx: Promise<Fixtures> | null = null
const load = () => (fx ??= fetch('./demo-fixtures.json').then(r => r.json() as Promise<Fixtures>))
const sent = new Map<string, SendLog[]>() // 只存在這個分頁裡，重新整理就清空

export async function demoApi<T>(path: string, session: Session | null, init?: RequestInit): Promise<T> {
  const f = await load()
  if (path === '/api/auth/staff') return f.staff as T
  if (path === '/api/auth/dev-token') {
    const { staffId } = JSON.parse(String(init?.body)) as { staffId: string }
    return f.sessions[staffId] as T
  }
  const scope = session?.branch ?? 'all'
  if (path === '/api/care/confirm') {
    const req = JSON.parse(String(init?.body)) as { date: string; items: { memberId: string; trigger: string; message: string }[] }
    const list = f.data[`${scope}|/api/care/daily?date=${req.date}`] as Candidate[]
    const logs = req.items.map((i, n) => {
      const c = list.find(x => x.memberId === i.memberId)!
      return { id: n + 1, sendDate: req.date, memberId: i.memberId, branch: c.branch, trigger: i.trigger, message: i.message,
        status: c.lineBound ? '待推播' : '未綁定', confirmedBy: session?.name ?? '' }
    })
    sent.set(`${scope}|${req.date}`, logs)
    return logs as T
  }
  const log = path.match(/^\/api\/care\/log\?date=(.+)$/)
  if (log && sent.has(`${scope}|${log[1]}`)) return sent.get(`${scope}|${log[1]}`) as T
  const hit = f.data[`${scope}|${path}`] ?? (session?.branch ? f.data[`${scope}|${path.replace(/&branch=[^&]*/, '')}`] : undefined)
  if (hit !== undefined) return hit as T
  throw new ApiError(404, '展示版只有預設日期的資料（名單 2026/11/2、成效與月報 2026 年 10 月），請把日期改回預設值。')
}
