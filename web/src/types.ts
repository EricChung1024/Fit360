export type Role = 'Marketing' | 'MarketingManager' | 'StoreManager'

export interface Session { token: string; role: Role; name: string; title: string; branch: string | null }

export interface Staff { staffId: string; name: string; title: string; unit: string; duty: string }

export interface Candidate {
  date: string; memberId: string; name: string; gender: string; branch: string
  trigger: string; triggerBasis: string; send: boolean; skipReason: string
  expiryDisplay: string; consentStatus: string; preferredClass: string
  draftMessage: string | null; lineBound: boolean
}

export interface SendLog {
  id: number; sendDate: string; memberId: string; branch: string; trigger: string
  message: string; status: string; confirmedBy: string
}

export interface Effect {
  sendDate: string; memberId: string; branch: string; trigger: string; status: string
  result: '有效' | '無效' | '觀察中'; judgeDate: string; basis: string; evidence: string
}

export interface SummaryRow {
  key: string; sent: number; effective: number; ineffective: number; observing: number; decided: number; rate: number | null
}

export interface MonthlyReport {
  year: number; month: number; scope: string; asOf: string
  byType: SummaryRow[]; byBranch: SummaryRow[]
  branchByType: { branch: string; row: SummaryRow }[]
  skipReasons: { key: string; byReason: Record<string, number>; lowerPriority: number; total: number }[]
  observations: string[]
}

export interface ImportReport {
  importedAtUtc: string
  report: {
    files: { table: string; file: string; rows: number }[]
    fixes: Record<string, number>
    checks: { item: string; count: number; sampleMemberIds: string[]; note: string }[]
  }
}
