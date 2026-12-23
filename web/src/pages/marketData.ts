/** Shapes of page 2's data, and the sums and sentences built from it. No drawing here, so it can be tested. */
import { DESK_NAME, DESKS, type Desk } from '../desks'
import { pct, signed, usd } from '../format'
import type { Scope } from './capitalData'
import { TICKER } from './qualityData'

export interface BookRow { desk: Desk; product: string; trades: number; notional_usd: number; value_usd: number; annual_revenue_usd: number }
export interface BookMonth { as_of: string; desk: Desk; trades: number; notional_usd: number; value_usd: number }
export interface Bucket { desk: Desk; bucket: string; bucket_order: number; notional_usd: number; trades: number }
export type Currency = 'USD' | 'EUR' | 'JPY'
export interface CurvePoint {
  currency: Currency; rate_type: string; tenor_years: number; rate: number | null; rate_year_ago: number | null; date: string; date_year_ago: string
}
export interface MarketPoint { kind: 'FX' | 'Equity'; series: string; date: string; index_level?: number; volatility?: number }

const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0)

/** `month` is every desk on the chosen date, so one desk can be compared with the whole book. */
export function headline(scope: Scope, month: BookMonth[]): string {
  const total = sum(month.map(r => r.notional_usd))
  const row = scope === 'ALL' ? [...month].sort((a, b) => b.notional_usd - a.notional_usd)[0] : month.find(r => r.desk === scope)
  if (!row || !total) return 'Market and book'
  const share = pct(row.notional_usd / total, 0)
  return scope === 'ALL' ? `The bank holds ${usd(total)} of trades, and ${share} of that is ${DESK_NAME[row.desk]}`
    : `${DESK_NAME[scope]} holds ${usd(row.notional_usd)} of trades, ${share} of the bank’s book`
}

export const CURRENCIES: Currency[] = ['USD', 'EUR', 'JPY']
const points = (x: number) => (100 * x).toFixed(2)

/** How far each currency's 10-year yield moved in a year, in percentage points. */
export function yieldMoves(curves: CurvePoint[]): string {
  const moves = CURRENCIES.flatMap(c => {
    const p = curves.find(r => r.currency === c && r.tenor_years === 10)
    return p && p.rate !== null && p.rate_year_ago !== null ? [`${c} ${signed(p.rate - p.rate_year_ago, points)}`] : []
  })
  return moves.length ? `10-year yields against a year earlier, in percentage points: ${moves.join(', ')}.` : ''
}

export const tenorName = (years: number) => {
  const n = years < 1 ? +(12 * years).toFixed(1) : years
  return `${n} ${years < 1 ? 'month' : 'year'}${n === 1 ? '' : 's'}`
}

/** One axis for all three currencies, in whole percentage points, always including zero. */
export function curveTicks(curves: CurvePoint[]): number[] {
  const all = curves.flatMap(r => [r.rate, r.rate_year_ago]).filter(x => x !== null)
  const lo = Math.floor(100 * Math.min(0, ...all)), hi = Math.ceil(100 * Math.max(0.01, ...all))
  return Array.from({ length: hi - lo + 1 }, (_, i) => (lo + i) / 100)
}

/** Round steps from zero, so an axis label is never a rounded version of where its line sits. */
export function shareTicks(top: number): number[] {
  const step = [1, 2, 5, 10, 20, 25, 50, 100].find(s => 100 * top <= 5 * s) ?? 200
  return Array.from({ length: Math.max(1, Math.ceil((100 * top) / step)) + 1 }, (_, i) => (i * step) / 100)
}

const BUCKET: Record<string, string> = {
  'up to 3m': 'Up to 3 months', '3m to 1y': '3 months to 1 year', '1y to 5y': '1 to 5 years', 'over 5y': 'Over 5 years', 'no maturity': 'No maturity (shares)',
}
export interface Rung { bucket: string; notional: number; trades: number; desks: { desk: Desk; notional: number }[] }

/** One rung per maturity bucket, soonest first, with the desks that make it up. */
export function ladder(rows: Bucket[]): Rung[] {
  return [...new Set(rows.map(r => r.bucket_order))].sort().map(o => {
    const own = rows.filter(r => r.bucket_order === o)
    return {
      bucket: BUCKET[own[0].bucket] ?? own[0].bucket, notional: sum(own.map(r => r.notional_usd)), trades: sum(own.map(r => r.trades)),
      desks: DESKS.flatMap(d => own.filter(r => r.desk === d).map(r => ({ desk: d, notional: r.notional_usd }))),
    }
  })
}

export const SERIES = ['EURUSD', 'USDJPY', 'EURJPY', ...Object.keys(TICKER)]
export const seriesName = (id: string) => TICKER[id] ?? `${id.slice(0, 3)}/${id.slice(3)}`

export type Track = { t: number; date: string } & Record<string, number | string>
/** Lines for the chosen series and the others of its kind. Keys are s0, s1... because chart keys may not hold dots. */
export function tracks(rows: MarketPoint[], chosen: string, field: 'index_level' | 'volatility') {
  const kind = rows.find(r => r.series === chosen)?.kind
  const own = rows.filter(r => r.kind === kind)
  const ids = SERIES.filter(s => s !== chosen && own.some(r => r.series === s)).concat(chosen)      // chosen last, so it is drawn on top
  const byDate = new Map<string, Track>()
  for (const r of own) {
    const p: Track = byDate.get(r.date) ?? { t: Date.parse(r.date), date: r.date }
    p[`s${ids.indexOf(r.series)}`] = r[field]!
    byDate.set(r.date, p)
  }
  return { kind, keys: ids.map((_, i) => `s${i}`), data: [...byDate.values()].sort((a, b) => a.t - b.t) }
}
