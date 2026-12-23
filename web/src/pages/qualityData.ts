/** Shapes of page 1's data, and the sums and sentences built from it. No drawing here, so it can be tested. */
import type { WaterfallStep } from '../parts/Bars'
import { whole } from '../format'

export interface Kpis {
  source_files: number; source_bytes: number; last_refresh_utc: string
  records_received: number; trades_accepted: number; trades_rejected: number; duplicates_removed: number
  market_values: number; market_values_filled: number; market_moves_flagged: number
}
export interface Check { step: number; area: string; rule: string; tested: number; failed: number; unit: string }
export interface Rejection { reason: string; trades: number }
export interface Repair { repair: string; records: number; feed: string }
export interface RejectedTrade {
  reason: string; trade_id: string; product: string; currency: string; notional: number | null
  trade_date: string; maturity_date: string | null; counterparty_id: string | null
}
export interface SeriesYear { series: string; year: number; flagged: number; observations: number; filled: number }
export interface FlagDay { date: string; flagged: number; series: number }
export interface Source { file: string; source_host: string; source_url: string; downloaded_utc: string; bytes: number; sha256: string }

export function headline(checks: Check[]): string {
  const bad = checks.filter(c => c.failed > 0)
  if (!bad.length) return `All ${checks.length} data checks pass, and every trade record is accounted for`
  return `${bad.length} of ${checks.length} data checks ${bad.length === 1 ? 'fails' : 'fail'}. Not true today: “${bad.map(c => c.rule).join('”, “')}”`
}

export const account = (k: Kpis) =>
  `Of ${whole(k.records_received)} records received, ${whole(k.trades_accepted)} were accepted, ` +
  `${whole(k.duplicates_removed)} were duplicates or older versions, and ${whole(k.trades_rejected)} were rejected with a reason.`

export function flow(k: Kpis): WaterfallStep[] {
  const unique = k.records_received - k.duplicates_removed
  return [
    { step: 1, stage: 'Records received', kind: 'total', amount: k.records_received, running_total: k.records_received },
    { step: 2, stage: 'Duplicates and older versions', kind: 'change', amount: -k.duplicates_removed, running_total: unique },
    { step: 3, stage: 'Rejected', kind: 'change', amount: -k.trades_rejected, running_total: unique - k.trades_rejected },
    { step: 4, stage: 'Trades accepted', kind: 'total', amount: k.trades_accepted, running_total: k.trades_accepted },
  ]
}

export const TICKER: Record<string, string> = {
  '^GSPC': 'S&P 500', '^STOXX50E': 'Euro Stoxx 50', '^N225': 'Nikkei 225', AAPL: 'Apple', MSFT: 'Microsoft', JPM: 'JPMorgan',
  XOM: 'Exxon Mobil', JNJ: 'Johnson & Johnson', 'SAP.DE': 'SAP', 'SIE.DE': 'Siemens', '7203.T': 'Toyota', '8306.T': 'Mitsubishi UFJ',
}
const GROUPS = ['Interest rates', 'FX', 'Equity'] as const
export interface SeriesRow { series: string; name: string; group: (typeof GROUPS)[number]; years: SeriesYear[]; flagged: number; observations: number; filled: number }

/** One row per series, a cell per year, grouped by market and in the order the settings list them. */
export function seriesRows(rows: SeriesYear[]): { years: number[]; series: SeriesRow[] } {
  const years = [...new Set(rows.map(r => r.year))].sort()
  const order = ['Rates USD', 'Rates EUR', 'Rates JPY', 'SOFR', 'FX EURUSD', 'FX USDJPY', 'FX EURJPY', ...Object.keys(TICKER).map(t => `Equity ${t}`)]
  const place = (s: string) => (order.indexOf(s) + order.length + 1) % (order.length + 1)       // unknown series go last
  const sum = (xs: SeriesYear[], f: 'flagged' | 'observations' | 'filled') => xs.reduce((a, x) => a + x[f], 0)
  const series = [...new Set(rows.map(r => r.series))].sort((a, b) => place(a) - place(b)).map((s): SeriesRow => {
    const own = rows.filter(r => r.series === s), id = s.replace(/^(Rates|FX|Equity) /, '')
    const group = s.startsWith('FX') ? 'FX' : s.startsWith('Equity') ? 'Equity' : 'Interest rates'
    const name = group === 'Equity' ? TICKER[id] ?? id : group === 'FX' ? `${id.slice(0, 3)}/${id.slice(3)}` : id === 'SOFR' ? id : `${id} yield curve`
    return { series: s, name, group, years: own, flagged: sum(own, 'flagged'), observations: sum(own, 'observations'), filled: sum(own, 'filled') }
  })
  return { years, series }
}

/** What was in the news on days known to be market shocks. General knowledge, not from the data; other days show nothing. */
const EVENT: Record<string, string> = {
  '2020-03-09': 'Covid spreads and the oil price crashes', '2023-03-13': 'First trading day after Silicon Valley Bank fails',
  '2023-03-15': 'Credit Suisse shares slump', '2024-08-05': 'Yen carry trades unwind',
  '2025-04-04': 'US tariffs hit markets', '2025-04-08': 'US tariffs hit markets',
}
export const eventOn = (date: string) => EVENT[date] ?? ''

const HOST: [string, string][] = [
  ['treasury.gov', 'US Treasury'], ['ecb.europa.eu', 'European Central Bank'], ['mof.go.jp', 'Japan Ministry of Finance'],
  ['newyorkfed.org', 'New York Fed'], ['yahoo.com', 'Yahoo Finance'],
]
export const sourceName = (host: string) => HOST.find(([h]) => host.endsWith(h))?.[1] ?? host
export const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
