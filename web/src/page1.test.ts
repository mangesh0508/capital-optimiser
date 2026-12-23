import { expect, test } from 'vitest'
import { bytes, utc, whole } from './format'
import { eventOn, flow, headline, seriesRows, sourceName, type Check, type Kpis, type SeriesYear } from './pages/qualityData'

const check = (step: number, failed: number): Check => ({ step, area: 'Trades', rule: `Rule ${step} holds`, tested: 10, failed, unit: 'trades' })

test('the headline never says all pass when one fails', () => {
  expect(headline([check(1, 0), check(2, 0)])).toContain('All 2 data checks pass')
  expect(headline([check(1, 0), check(2, 3)])).toBe('1 of 2 data checks fails. Not true today: “Rule 2 holds”')
  expect(headline([check(1, 1), check(2, 3)])).toBe('2 of 2 data checks fail. Not true today: “Rule 1 holds”, “Rule 2 holds”')
})

test('the flow ends at the accepted trades', () => {
  const steps = flow({ records_received: 5220, duplicates_removed: 140, trades_rejected: 80, trades_accepted: 5000 } as Kpis)
  expect(steps.map(s => s.running_total)).toEqual([5220, 5080, 5000, 5000])
})

const cell = (series: string, year: number, flagged: number): SeriesYear => ({ series, year, flagged, observations: 100, filled: 5 })
test('series are grouped in a fixed order, named, and summed; an unknown one goes last', () => {
  const { years, series } = seriesRows([cell('Equity NEW', 2021, 1), cell('Equity ^GSPC', 2020, 2), cell('Equity ^GSPC', 2021, 3), cell('FX EURUSD', 2020, 0), cell('Rates USD', 2020, 4)])
  expect(years).toEqual([2020, 2021])
  expect(series.map(s => s.name)).toEqual(['USD yield curve', 'EUR/USD', 'S&P 500', 'NEW'])
  expect(series[2]).toMatchObject({ flagged: 5, observations: 200, filled: 10 })
})

test('small helpers', () => {
  expect([whole(5220), whole(-140), bytes(6386950), bytes(17912)]).toEqual(['5,220', '−140', '6.4 MB', '18 kB'])
  expect(utc('2026-12-21T18:57:55+00:00')).toBe('21 Dec 2026, 18:57 UTC')
  expect([sourceName('data-api.ecb.europa.eu'), sourceName('x.org'), eventOn('1999-01-01')]).toEqual(['European Central Bank', 'x.org', ''])
})
