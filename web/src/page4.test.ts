import { expect, test } from 'vitest'
import type { Optimised } from './api'
import { pct, signed, toCsv, usd, usdM } from './format'
import { headline, moves } from './pages/summary'

const result = (over: Partial<Optimised>, scales = [1.5, 1.5, 1.5, 0.87, 0.87], used = [1, 1]): Optimised => ({
  version: 'diversified', budget_vs_today: 1, tier1_today: 1.117e9, tier1_budget: 1.117e9,
  revenue_today: 132.6e6, revenue: 162.6e6, return_on_tier1_today: .119, return_on_tier1: .146, tier1_shadow_price: .074, elapsed_ms: 1,
  desks: (['CREDIT', 'EQD', 'FX', 'RATES', 'REPO'] as const).map((desk, i) => ({
    desk, lower: .5, upper: 1.5, scale: scales[i], revenue_today: 1, revenue: 1, credit_rwa: 1, market_rwa_today: 1, market_rwa: 1, leverage_exposure: 1 })),
  limits: (['RWA', 'Leverage'] as const).map((limit_name, i) => ({ limit_name, used_today: 1, used: 1, limit_value: 1, share_used: used[i], shadow_price: 0 })),
  ...over,
})

test('money is rounded once, with real minus signs', () => {
  expect(usd(162.6e6)).toBe('$162.6m')
  expect(usd(1.1166e9, 2)).toBe('$1.12bn')
  expect(usd(-2.5e6)).toBe('−$2.5m')
  expect(usd(1350)).toBe('$1,350')
  expect([usdM(893.26e6), usdM(1.1166e9)]).toEqual(['$893m', '$1,117m'])
  expect(usd(-0.2)).toBe('$0')
  expect(pct(-0.031)).toBe('−3.1%')
})

test('changes always show their direction, and none when nothing changed', () => {
  expect(signed(.227, x => pct(x))).toBe('+22.7%')
  expect(signed(-.05, x => pct(x))).toBe('−5.0%')
  expect(signed(-.00001, x => pct(x))).toBe('0.0%')
})

test('CSV quotes commas, quotes and blanks', () => {
  expect(toCsv([{ a: 'x,y', b: 1 }, { a: 'say "hi"', b: null }])).toBe('a,b\n"x,y",1\n"say ""hi""",')
  expect(toCsv([])).toBe('')
})

test('the headline follows the numbers, up, down and level', () => {
  expect(headline(result({}))).toBe('With the same Tier 1 capital, the best mix earns $162.6m a year, $30.0m more than today')
  expect(headline(result({ budget_vs_today: .8, revenue: 120e6 }))).toBe('With 80% of today’s Tier 1 capital, the best mix earns $120.0m a year, $12.6m less than today')
  expect(headline(result({ revenue: 132.6e6 }))).toContain('earns what the bank earns today')
})

test('the advice names the desks and the full limits', () => {
  expect(moves(result({}))).toBe('Grow FX, Equity derivatives and Credit. Shrink Rates and Repo. Both limits are then full.')
  expect(moves(result({}, [1, 1, 1, 1, .8], [.9, 1]))).toBe('Shrink Repo. Only the leverage limit is then full.')
  expect(moves(result({}, [1.5, 1.5, 1.5, 1.5, 1.5], [.9, .9]))).toContain('Neither limit is full')
})
