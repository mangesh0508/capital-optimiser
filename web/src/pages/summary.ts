import type { Bounds, Optimised } from '../api'
import { DESK_NAME, DESKS, inDeskOrder } from '../desks'
import { usd } from '../format'

export const DEFAULT_RANGE: [number, number] = [0.5, 1.5]          // config.yaml, optimiser.desk_scale
export const MAX_SIZE = 3
export const defaultBounds = () => Object.fromEntries(DESKS.map(d => [d, [...DEFAULT_RANGE]])) as Bounds
export const isDefault = (b: Bounds) => DESKS.every(d => b[d][0] === DEFAULT_RANGE[0] && b[d][1] === DEFAULT_RANGE[1])

const list = (names: string[]) => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`

/** The page's headline, written from the numbers so it can never disagree with the charts. */
export function headline(r: Optimised): string {
  const budget = Math.round(100 * r.budget_vs_today)
  const lead = budget === 100 ? 'With the same Tier 1 capital' : `With ${budget}% of today’s Tier 1 capital`
  const change = r.revenue - r.revenue_today
  if (Math.abs(change) < 5e4) return `${lead}, the best mix earns what the bank earns today: ${usd(r.revenue)}`
  return `${lead}, the best mix earns ${usd(r.revenue)} a year, ${usd(Math.abs(change))} ${change > 0 ? 'more' : 'less'} than today`
}

export function moves(r: Optimised): string {
  const pick = (test: (x: number) => boolean) => list(inDeskOrder(r.desks).filter(d => test(d.scale)).map(d => DESK_NAME[d.desk]))
  const up = pick(x => x > 1.005), down = pick(x => x < 0.995)
  const full = r.limits.filter(l => l.share_used > 0.9995).map(l => (l.limit_name === 'RWA' ? 'RWA' : 'leverage'))
  const say = [up && `Grow ${up}.`, down && `Shrink ${down}.`]
  say.push(full.length === 2 ? 'Both limits are then full.' : full.length === 1 ? `Only the ${full[0]} limit is then full.`
    : 'Neither limit is full: the desk limits stop it first.')
  return say.filter(Boolean).join(' ')
}
