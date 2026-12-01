import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import type { Session } from '../types'
import { plateOf } from '../care'

export interface PageProps { session: Session; onExpired: () => void }

/** 讀取資料；401 時登出 */
export function useApi<T>(path: string | null, props: PageProps, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [loading, setLoading] = useState(false)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!path) return
    let live = true
    setLoading(true); setError(null)
    api<T>(path, props.session)
      .then(d => { if (live) setData(d) })
      .catch((e: ApiError) => { if (!live) return; if (e.status === 401) props.onExpired(); else setError(e) })
      .finally(() => { if (live) setLoading(false) })
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, tick, ...deps])
  return { data, error, loading, reload: () => setTick(t => t + 1) }
}

export function Plate({ trigger, size = 'sm' }: { trigger: string; size?: 'sm' | 'md' }) {
  return <span className={`plate-dot plate-dot--${size} p-${plateOf(trigger)}`} aria-hidden="true" />
}

export function TypeTag({ trigger }: { trigger: string }) {
  return <span className="type-tag"><Plate trigger={trigger} />{trigger}</span>
}

export function Status({ loading, error }: { loading: boolean; error: ApiError | null }) {
  if (error) return <p className="notice notice--error" role="alert">{error.message}</p>
  if (loading) return <p className="notice" aria-live="polite">讀取中…</p>
  return null
}

export function RateBar({ rate }: { rate: number | null }) {
  if (rate === null) return <span className="muted">—</span>
  return (
    <span className="rate">
      <span className="rate-track"><span className="rate-fill" style={{ width: `${rate * 100}%` }} /></span>
      <span className="num">{(rate * 100).toFixed(1)}%</span>
    </span>
  )
}
