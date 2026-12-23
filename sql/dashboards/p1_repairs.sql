-- Page 1: records whose format was repaired rather than rejected, counted in the feed as received.
SELECT 'Date written day first' AS repair, count(*) AS records, 'trades' AS feed FROM raw_trades WHERE trade_date LIKE '%/%' OR maturity_date LIKE '%/%'
UNION ALL SELECT 'Commas in the amount', count(*), 'trades' FROM raw_trades WHERE notional LIKE '%,%'
UNION ALL SELECT 'Untidy currency code', count(*), 'trades' FROM raw_trades WHERE currency <> upper(trim(currency))
UNION ALL SELECT 'Blank client rating, set to not rated', count(*), 'clients' FROM raw_counterparties WHERE rating IS NULL OR trim(rating) = ''
ORDER BY records DESC;
