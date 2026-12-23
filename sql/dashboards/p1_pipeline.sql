-- Page 1 flow: every trade record received ends up in exactly one place.
SELECT 1 AS step, 'Records received' AS stage, count(*) AS records, NULL::BIGINT AS removed FROM raw_trades
UNION ALL
SELECT 2, 'After duplicates and older versions removed', count(DISTINCT trade_id),
       count(*) - count(DISTINCT trade_id) FROM raw_trades
UNION ALL
SELECT 3, 'Accepted after validation', (SELECT count(*) FROM trades), (SELECT count(*) FROM rejected_trades)
ORDER BY step;
