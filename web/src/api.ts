import { useEffect, useRef, useState } from 'react'
import type { Desk } from './desks'

export type Version = 'linear' | 'diversified'
export type Bounds = Record<Desk, [number, number]>

export interface DeskResult {
  desk: Desk; lower: number; upper: number; scale: number
  revenue_today: number; revenue: number; credit_rwa: number
  market_rwa_today: number; market_rwa: number; leverage_exposure: number
}
export interface LimitResult {
  limit_name: 'RWA' | 'Leverage'; used_today: number; used: number
  limit_value: number; share_used: number; shadow_price: number
}
export interface Optimised {
  version: Version; budget_vs_today: number; tier1_today: number; tier1_budget: number
  revenue_today: number; revenue: number; return_on_tier1_today: number; return_on_tier1: number
  tier1_shadow_price: number; desks: DeskResult[]; limits: LimitResult[]; elapsed_ms: number
}
export interface FrontierPoint { budget_vs_today: number; tier1_budget: number; revenue: number }
export interface HistoryRow { as_of: string; version: Version; desk: Desk; scale: number; revenue: number }

export const OFFLINE = ['localhost', '127.0.0.1'].includes(globalThis.location?.hostname ?? 'localhost')
  ? 'The data server is not answering. Start it with: python run_api.py. Then reload this page.'
  : 'The data server is not answering. It sleeps when nobody uses it and needs about a minute to wake up. Please reload this page shortly.'

export interface Loaded<T> { data?: T; error?: string; loading: boolean }

async function call<T>(path: string, body: unknown, signal: AbortSignal): Promise<T> {
  const send = body === undefined ? { signal } :
    { signal, method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
  let r: Response
  try {
    r = await fetch(path, send)
  } catch (e) {
    if (signal.aborted) throw e
    throw new Error('offline')
  }
  if (r.ok) return r.json()
  const detail = await r.json().then(j => j.detail, () => undefined)
  if (typeof detail === 'string') throw new Error(detail)
  throw new Error(r.status >= 500 ? 'offline' : 'The server refused these settings.')
}

/** Fetch when the request changes, after a short pause so a dragged slider sends one call, not fifty.
 *  The last answer stays in `data` while the next one loads. A late reply to an old request is dropped. */
export function useApi<T>(path: string, body?: unknown, waitMs = 0): Loaded<T> {
  const [state, setState] = useState<Loaded<T>>({ loading: true })
  const key = body === undefined ? '' : JSON.stringify(body)
  const first = useRef(true)
  useEffect(() => {
    const stop = new AbortController()
    setState(s => ({ ...s, loading: true }))
    const timer = setTimeout(() => {
      call<T>(path, key ? JSON.parse(key) : undefined, stop.signal)
        .then(data => setState({ data, loading: false }))
        .catch((e: Error) => { if (!stop.signal.aborted) setState(s => ({ data: s.data, error: e.message, loading: false })) })
    }, first.current ? 0 : waitMs)
    first.current = false
    return () => { clearTimeout(timer); stop.abort() }
  }, [path, key, waitMs])
  return state
}
