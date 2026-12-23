-- Page 2 trend: book size by desk at each month-end. USD.
SELECT as_of, desk, sum(trades) AS trades, sum(notional_usd) AS notional_usd, sum(value_usd) AS value_usd
FROM history_book WHERE $desk = 'ALL' OR desk = $desk
GROUP BY as_of, desk ORDER BY as_of, desk;
