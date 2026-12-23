-- Page 1 heatmap: large market moves flagged, by series and year, with the values each cell holds and how many were
-- carried over a holiday.
WITH all_values AS (
    SELECT 'Rates ' || currency AS series, date, is_outlier, is_filled FROM rates
    UNION ALL SELECT 'FX ' || pair, date, is_outlier, is_filled FROM fx
    UNION ALL SELECT 'Equity ' || ticker, date, is_outlier, is_filled FROM equity
    UNION ALL SELECT 'SOFR', date, is_outlier, is_filled FROM sofr)
SELECT series, year(date) AS year, count(*) FILTER (is_outlier) AS flagged, count(*) AS observations,
       count(*) FILTER (is_filled) AS filled
FROM all_values GROUP BY ALL ORDER BY series, year;
