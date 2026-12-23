-- Page 1: checks run live against the warehouse. `failed` counts the items that break the rule; 0 is a pass.
WITH m AS (
    SELECT 'Rates ' || currency || ' ' || tenor_years AS series, date, rate AS value, is_filled, true AS may_be_negative FROM rates
    UNION ALL SELECT 'FX ' || pair, date, rate, is_filled, false FROM fx
    UNION ALL SELECT 'Equity ' || ticker, date, close, is_filled, false FROM equity
    UNION ALL SELECT 'SOFR', date, rate, is_filled, true FROM sofr),
span AS (SELECT series, min(date) AS first_date, count(DISTINCT date) AS days,
                count(*) FILTER (date = s.as_of AND NOT is_filled) AS real_today
         FROM m CROSS JOIN settings s GROUP BY series),
calendar AS (SELECT d::DATE AS d FROM settings, generate_series(DATE '2020-01-01', as_of, INTERVAL 1 DAY) g(d) WHERE isodow(d) < 6),
expected AS (SELECT series, any_value(days) AS days, count(*) AS weekdays
             FROM span JOIN calendar ON d >= first_date GROUP BY series),
files AS (SELECT count(*) AS n, count(*) FILTER (sha256(b.content) = f.sha256) AS same
          FROM read_csv('{manifest}', header = true, all_varchar = true) f
          LEFT JOIN read_blob('{raw}/**') b ON replace(b.filename, chr(92), '/') = '{raw}/' || f.file),
received AS (SELECT count(*) AS n, count(DISTINCT trade_id) AS ids FROM raw_trades)
SELECT 1 AS step, 'Raw files' AS area, 'Every downloaded file still matches its fingerprint' AS rule,
       n AS tested, n - same AS failed, 'files' AS unit FROM files
UNION ALL
SELECT 2, 'Trades', 'Every record received is accepted, rejected or a removed duplicate', n,
       abs(ids - (SELECT count(*) FROM trades) - (SELECT count(*) FROM rejected_trades)), 'records' FROM received
UNION ALL
SELECT 3, 'Trades', 'No trade is in the book twice', count(*), count(*) - count(DISTINCT trade_id), 'trades' FROM trades
UNION ALL
SELECT 4, 'Trades', 'Every trade has a positive amount, a known currency and a maturity still to come', count(*),
       count(*) FILTER (NOT coalesce(notional > 0 AND currency IN ('USD', 'EUR', 'JPY')
                        AND (product = 'CASH_EQUITY' OR maturity_date > as_of) AND trade_date <= as_of, false)), 'trades'
FROM trades CROSS JOIN settings
UNION ALL
SELECT 5, 'Trades', 'Every client trade belongs to a known client and agreement', count(*),
       count(*) FILTER (c.counterparty_id IS NULL OR n.netting_set_id IS NULL), 'trades'
FROM trades t LEFT JOIN counterparties c USING (counterparty_id) LEFT JOIN netting_sets n USING (netting_set_id)
WHERE t.counterparty_id IS NOT NULL
UNION ALL
SELECT 6, 'Market data', 'No value is missing, and every price and FX rate is above zero', count(*),
       count(*) FILTER (value IS NULL OR isnan(value) OR (value <= 0 AND NOT may_be_negative)), 'values' FROM m
UNION ALL
SELECT 7, 'Market data', 'No weekday is missing after a series starts', sum(weekdays)::BIGINT, sum(weekdays - days)::BIGINT, 'weekdays' FROM expected
UNION ALL
SELECT 8, 'Market data', 'Every series has a real value, not a carried one, on the valuation date', count(*),
       count(*) FILTER (real_today = 0), 'series' FROM span
ORDER BY step;
