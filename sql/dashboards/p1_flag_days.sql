-- Page 1: the days on which most values made a flagged move. Real shocks hit many series at once; a typing error hits one.
WITH m AS (
    SELECT date, is_outlier, 'Rates ' || currency AS series FROM rates
    UNION ALL SELECT date, is_outlier, 'FX ' || pair FROM fx
    UNION ALL SELECT date, is_outlier, 'Equity ' || ticker FROM equity
    UNION ALL SELECT date, is_outlier, 'SOFR' FROM sofr)
SELECT date, count(*) AS flagged, count(DISTINCT series) AS series
FROM m WHERE is_outlier GROUP BY date ORDER BY flagged DESC, date LIMIT 6;
