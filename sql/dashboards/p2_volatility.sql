-- Page 2: realised volatility, annualised, over the previous 60 trading days; one value per week.
-- Holidays, where the last value was carried over, are left out, as in the option valuation (src/curves.py).
WITH s AS (
    SELECT 'FX' AS kind, pair AS series, date, rate AS level FROM fx WHERE NOT is_filled
    UNION ALL SELECT 'Equity', ticker, date, adj_close FROM equity WHERE NOT is_filled),
r AS (SELECT kind, series, date, ln(level / lag(level) OVER (PARTITION BY series ORDER BY date)) AS ret FROM s),
v AS (SELECT kind, series, date,
             stddev_samp(ret) OVER (PARTITION BY series ORDER BY date ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) * sqrt(252) AS volatility,
             count(ret) OVER (PARTITION BY series ORDER BY date ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS n
      FROM r)
SELECT kind, series, max(date) AS date, arg_max(volatility, date) AS volatility
FROM v WHERE n = 60 GROUP BY kind, series, date_trunc('week', date) ORDER BY series, date;
