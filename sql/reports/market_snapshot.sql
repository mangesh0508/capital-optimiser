-- Where is the market now, against one month and one year ago? ASOF JOIN takes the last value on or before a date.
WITH m AS (
    SELECT date, currency || ' ' || tenor_years::INTEGER || 'Y yield %' AS series, rate * 100 AS value FROM rates WHERE tenor_years IN (2, 10)
    UNION ALL SELECT date, 'SOFR %', rate * 100 FROM sofr
    UNION ALL SELECT date, pair, rate FROM fx
    UNION ALL SELECT date, ticker, close FROM equity WHERE kind = 'INDEX'),
want AS (SELECT DISTINCT series, as_of, as_of - INTERVAL 1 MONTH AS m1, as_of - INTERVAL 1 YEAR AS y1 FROM m, settings)
SELECT w.series, round(a.value, 3) AS latest, round(b.value, 3) AS month_ago, round(c.value, 3) AS year_ago
FROM want w
ASOF JOIN m a ON w.series = a.series AND w.as_of >= a.date
ASOF JOIN m b ON w.series = b.series AND w.m1 >= b.date
ASOF JOIN m c ON w.series = c.series AND w.y1 >= c.date
ORDER BY w.series;
