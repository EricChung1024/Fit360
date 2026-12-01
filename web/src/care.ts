/** 六種關懷，依重要程度排序；每一種用一個槓片顏色代表 */
export const CARE_TYPES = [
  { key: '生日', plate: 'red', offer: '生日當月免費團課 1 堂' },
  { key: '會籍到期', plate: 'blue', offer: '到期前續約享 95 折' },
  { key: '新會員', plate: 'yellow', offer: '免費體態檢測 1 次' },
  { key: '私教剩2堂', plate: 'green', offer: '加購私教 10 堂送 1 堂' },
  { key: '沉睡', plate: 'white', offer: '回店可免費帶 1 位朋友體驗' },
  { key: '到店減半', plate: 'black', offer: '免費團課 1 堂' },
] as const

export const plateOf = (trigger: string) => CARE_TYPES.find(t => t.key === trigger)?.plate ?? 'black'
export const rank = (trigger: string) => CARE_TYPES.findIndex(t => t.key === trigger)

export const SKIP_REASONS = ['會籍失效', '已退訂', '未同意行銷', '7天內已發過', '優先順序較低'] as const

export const MAX_LEN = 150

export const BRANCHES = ['信義館', '中山館', '板橋館', '新莊館', '內湖館']

export const pct = (r: number | null) => (r === null ? '—' : `${(r * 100).toFixed(1)}%`)

const WEEK = ['日', '一', '二', '三', '四', '五', '六']
export function dayLabel(iso: string) {
  const [y, m, d] = iso.split('-').map(Number)
  const w = new Date(Date.UTC(y, m - 1, d)).getUTCDay()
  return { md: `${m}/${String(d).padStart(2, '0')}`, week: `週${WEEK[w]}`, y }
}
