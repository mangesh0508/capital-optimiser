-- Page 1: why trades were rejected, largest first.
SELECT reject_reason AS reason, count(*) AS trades
FROM rejected_trades GROUP BY reject_reason ORDER BY trades DESC, reason;
