-- Page 2: FX rates and equity prices indexed to 100 on their first date, one value per week (last of the week).
WITH s AS (
    SELECT 'FX' AS kind, pair AS series, date, rate AS level FROM fx
    UNION ALL SELECT 'Equity', ticker, date, adj_close FROM equity),
weekly AS (
    SELECT kind, series, date_trunc('week', date) AS week, arg_max(level, date) AS level, max(date) AS date
    FROM s GROUP BY ALL)
SELECT kind, series, date, 100 * level / first_value(level) OVER (PARTITION BY series ORDER BY date) AS index_level
FROM weekly ORDER BY series, date;
