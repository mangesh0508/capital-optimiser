import { expect, test } from 'vitest'
import { usdBig } from './format'
import { headline, heatRows, shares, type Kpis, type MarketRwa, type MonthRow, type SourceRwa } from './pages/capitalData'

const kpis = (over: Partial<Kpis>): Kpis => ({
  scope: 'ALL', ead: 1, credit_rwa: 1, market_rwa: 1, rwa: 1, leverage_exposure: 1,
  tier1_for_rwa: 913e6, tier1_for_leverage: 1117e6, binding_limit: 'LEVERAGE', ...over,
})

test('the headline names the limit that binds, for the firm and for a desk', () => {
  expect(headline(kpis({}))).toBe('Leverage sets how much capital the bank needs: $1,117m of Tier 1, against $913m for RWA')
  expect(headline(kpis({ scope: 'RATES', binding_limit: 'RWA', tier1_for_rwa: 393e6, tier1_for_leverage: 160e6 })))
    .toBe('RWA sets how much capital Rates needs: $393m of Tier 1, against $160m for leverage')
})

test('large amounts: two decimals in billions, none in millions', () => {
  expect([usdBig(37.219e9), usdBig(564.41e6), usdBig(0)]).toEqual(['$37.22bn', '$564m', '$0'])
})

const months: MonthRow[] = [
  { as_of: 'x', desk: 'REPO', rwa: 3, leverage_exposure: 65 }, { as_of: 'x', desk: 'RATES', rwa: 97, leverage_exposure: 35 }]
test('shares pick the biggest leverage user, or the chosen desk', () => {
  expect(shares('ALL', months)).toBe('Repo is 65% of the firm’s leverage exposure but 3% of the desks’ RWA.')
  expect(shares('RATES', months)).toContain('Rates is 35% of the firm’s leverage exposure but 97%')
  expect(shares('FX', months)).toBe('')
})

const credit: SourceRwa[] = [
  { desk: 'RATES', source: 'DERIVATIVES', rwa: 10 }, { desk: 'RATES', source: 'MARKET', rwa: 100 }, { desk: 'REPO', source: 'REPO', rwa: 5 }]
const market: MarketRwa[] = [
  { scope: 'RATES', risk_class: 'GIRR', scenario: 'high', rwa: 100 }, { scope: 'CREDIT', risk_class: 'GIRR', scenario: 'low', rwa: 40 },
  { scope: 'FIRM', risk_class: 'GIRR', scenario: 'high', rwa: 120 }]
test('the heat table adds up: desks plus offset equals the firm, and market is not counted twice', () => {
  const rows = heatRows(credit, market, 'ALL')
  const total = (d: string) => rows.find(r => r.desk === d)!.total
  expect(rows).toHaveLength(7)
  expect(total('RATES')).toBe(110)
  expect(total('OFFSET')).toBe(-20)
  expect(total('FIRM')).toBe(135)
  expect(rows.slice(0, 6).reduce((s, r) => s + r.total, 0)).toBe(total('FIRM'))
})
test('one desk shows only its own row', () => {
  expect(heatRows(credit, market, 'RATES').map(r => r.desk)).toEqual(['RATES'])
})
