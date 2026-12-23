-- Page 1 KPI row: how much came in, what was kept, and how fresh it is.
WITH m AS (SELECT * FROM read_csv('{manifest}', header = true, all_varchar = true))
SELECT (SELECT count(*) FROM m)                                         AS source_files,
       (SELECT sum(bytes::BIGINT) FROM m)                                     AS source_bytes,
       (SELECT max(downloaded_utc) FROM m)                 AS last_refresh_utc,
       (SELECT count(*) FROM raw_trades)                                AS records_received,
       (SELECT count(*) FROM trades)                                    AS trades_accepted,
       (SELECT count(*) FROM rejected_trades)                           AS trades_rejected,
       (SELECT count(*) FROM raw_trades) - (SELECT count(DISTINCT trade_id) FROM raw_trades) AS duplicates_removed,
       (SELECT count(*) FROM rates) + (SELECT count(*) FROM fx) + (SELECT count(*) FROM equity) + (SELECT count(*) FROM sofr) AS market_values,
       (SELECT count(*) FILTER (is_filled) FROM rates) + (SELECT count(*) FILTER (is_filled) FROM fx)
         + (SELECT count(*) FILTER (is_filled) FROM equity) + (SELECT count(*) FILTER (is_filled) FROM sofr)   AS market_values_filled,
       (SELECT count(*) FILTER (is_outlier) FROM rates) + (SELECT count(*) FILTER (is_outlier) FROM fx)
         + (SELECT count(*) FILTER (is_outlier) FROM equity) + (SELECT count(*) FILTER (is_outlier) FROM sofr) AS market_moves_flagged;
