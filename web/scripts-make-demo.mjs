// 從本機 API 抓預設日期的回應，存成展示版用的假後端資料（web/demo/fixtures.json，不進版控）。
import { writeFileSync, mkdirSync } from 'node:fs'
const API = process.env.API ?? 'http://localhost:5080'
const get = async (p, t) => { const r = await fetch(API + p, { headers: t ? { Authorization: `Bearer ${t}` } : {} }); return r.ok ? r.json() : null }
const staff = await get('/api/auth/staff')
const out = { staff, sessions: {}, data: {} }
const D = '2026-11-02'
const paths = (branch) => {
  const ps = [`/api/care/daily?date=${D}`, `/api/care/log?date=${D}`, `/api/reports/monthly?year=2026&month=10&asOf=${D}`]
  if (!branch) {
    ps.push(`/api/care/effectiveness?year=2026&month=10&asOf=${D}`, '/api/admin/import-report')
    for (const b of ['信義館', '中山館', '板橋館', '新莊館', '內湖館']) ps.push(`/api/reports/monthly?year=2026&month=10&asOf=${D}&branch=${encodeURIComponent(b)}`)
  }
  return ps
}
for (const s of staff) {
  const r = await (await fetch(API + '/api/auth/dev-token', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ staffId: s.staffId }) })).json()
  out.sessions[s.staffId] = { token: s.staffId, role: r.role, name: r.name, title: r.title, branch: r.branch }
  const scope = r.branch ?? 'all'
  for (const p of paths(r.branch)) {
    const k = `${scope}|${p}`
    if (k in out.data) continue
    const v = await get(p, r.token); if (v !== null) out.data[k] = v
  }
}
mkdirSync('demo', { recursive: true })
writeFileSync('demo/fixtures.json', JSON.stringify(out))
console.log(Object.keys(out.data).length, 'responses')
