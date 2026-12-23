-- Does every record received have a known outcome?
SELECT 'received in the feed' AS outcome, count(*) AS records FROM raw_trades
UNION ALL SELECT 'removed: duplicate or older version',
       (SELECT count(*) FROM raw_trades) - (SELECT count(DISTINCT trade_id) FROM raw_trades)
UNION ALL SELECT * FROM (SELECT 'rejected: ' || reject_reason, count(*) FROM rejected_trades GROUP BY 1 ORDER BY 1)
UNION ALL SELECT 'accepted', count(*) FROM trades;
