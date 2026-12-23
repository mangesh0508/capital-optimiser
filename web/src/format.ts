/** The API sends full-precision USD; rounding happens only here. */
const minus = (s: string) => s.replace('-', '−')

export function usd(x: number, digits = 1): string {
  const a = Math.abs(x)
  const sign = x < 0 && a >= 0.5 ? '−' : ''
  if (a >= 1e9) return `${sign}$${(a / 1e9).toFixed(digits)}bn`
  if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(digits)}m`
  return `${sign}$${Math.round(a).toLocaleString('en-US')}`
}
/** RWA and leverage: two decimals in billions, none in millions. */
export const usdBig = (x: number) => usd(x, Math.abs(x) >= 1e9 ? 2 : 0)
/** Tier 1 always reads in millions, so budgets either side of $1bn compare at a glance. */
export const usdM = (x: number) => `$${Math.round(x / 1e6).toLocaleString('en-US')}m`
export const pct = (x: number, digits = 1) => minus(`${(100 * x).toFixed(digits)}%`)
export const size = (x: number) => `${x.toFixed(2)}×`
/** Always signed, for changes. A change that rounds to zero carries no sign. */
export const signed = (x: number, show: (x: number) => string) => {
  const s = show(Math.abs(x))
  return x === 0 || s === show(0) ? s : `${x > 0 ? '+' : '−'}${s}`
}
export const month = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', { month: 'short', year: '2-digit', timeZone: 'UTC' })
export const day = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })

export const whole = (x: number) => minus(Math.round(x).toLocaleString('en-US'))
export const bytes = (x: number) => (x >= 1e6 ? `${(x / 1e6).toFixed(1)} MB` : `${Math.round(x / 1e3)} kB`)
/** A moment, in UTC: 21 Dec 2026, 18:57 UTC. */
export const utc = (iso: string) => {
  const t = new Date(iso).toISOString()
  return `${day(t.slice(0, 10))}, ${t.slice(11, 16)} UTC`
}

export type Row = Record<string, string | number | null>
export function toCsv(rows: Row[]): string {
  if (!rows.length) return ''
  const cell = (v: string | number | null) => {
    const s = v === null ? '' : String(v)
    return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s
  }
  const cols = Object.keys(rows[0])
  return [cols.join(','), ...rows.map(r => cols.map(c => cell(r[c])).join(','))].join('\n')
}
