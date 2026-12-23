import { expect, test } from 'vitest'
import { curveTicks, headline, ladder, shareTicks, tenorName, tracks, yieldMoves, type BookMonth, type Bucket, type CurvePoint, type MarketPoint } from './pages/marketData'

const held = (desk: BookMonth['desk'], notional_usd: number): BookMonth => ({ as_of: '2026-12-18', desk, trades: 1, notional_usd, value_usd: 0 })
test('the headline names the largest desk, or compares the chosen one with the bank', () => {
  const month = [held('FX', 25e9), held('RATES', 75e9)]
  expect(headline('ALL', month)).toBe('The bank holds $100.0bn of trades, and 75% of that is Rates')
  expect(headline('FX', month)).toBe('FX holds $25.0bn of trades, 25% of the bank’s book')
  expect(headline('ALL', [])).toBe('Market and book')
})

const point = (currency: CurvePoint['currency'], tenor_years: number, rate: number | null, rate_year_ago: number | null): CurvePoint =>
  ({ currency, rate_type: 'PAR', tenor_years, rate, rate_year_ago, date: '2026-12-18', date_year_ago: '2025-12-18' })
test('yield moves are signed percentage points, and a missing year is left out', () => {
  expect(yieldMoves([point('JPY', 10, 0.01, 0.0125), point('USD', 10, 0.0498, 0.0412), point('EUR', 10, 0.03, null)]))
    .toBe('10-year yields against a year earlier, in percentage points: USD +0.86, JPY −0.25.')
})

test('the curve axis covers every value, negative ones too', () => {
  expect(curveTicks([point('USD', 1, 0.021, -0.004)])).toEqual([-0.01, 0, 0.01, 0.02, 0.03])
  expect([tenorName(1 / 12), tenorName(0.125), tenorName(1), tenorName(30)]).toEqual(['1 month', '1.5 months', '1 year', '30 years'])
})

test('volatility ticks are round and reach above the highest value', () => {
  expect(shareTicks(0.183)).toEqual([0, 0.05, 0.1, 0.15, 0.2])
  expect(shareTicks(0.91)).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1])
  expect(shareTicks(0)).toEqual([0, 0.01])
})

test('the ladder adds desks up within each bucket, soonest first', () => {
  const b = (desk: Bucket['desk'], bucket: string, bucket_order: number, notional_usd: number): Bucket => ({ desk, bucket, bucket_order, notional_usd, trades: 2 })
  const r = ladder([b('FX', '1y to 5y', 3, 5), b('FX', 'up to 3m', 1, 1), b('RATES', '1y to 5y', 3, 7)])
  expect(r.map(x => [x.bucket, x.notional, x.trades])).toEqual([['Up to 3 months', 1, 2], ['1 to 5 years', 12, 4]])
  expect(r[1].desks.map(d => d.desk)).toEqual(['RATES', 'FX'])
})

test('a market chart holds only the chosen kind, with the chosen series last', () => {
  const p = (kind: MarketPoint['kind'], series: string, date: string, index_level: number): MarketPoint => ({ kind, series, date, index_level })
  const { keys, data } = tracks([p('FX', 'USDJPY', '2020-01-10', 101), p('FX', 'USDJPY', '2020-01-03', 100), p('FX', 'EURUSD', '2020-01-03', 99), p('Equity', '7203.T', '2020-01-03', 5)], 'USDJPY', 'index_level')
  expect(keys).toEqual(['s0', 's1'])
  expect(data.map(d => [d.date, d.s0, d.s1])).toEqual([['2020-01-03', 99, 100], ['2020-01-10', undefined, 101]])
})
