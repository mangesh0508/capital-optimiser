-- Page 2: the book on the chosen month-end, by desk and product. USD.
SELECT desk, product, trades, notional_usd, value_usd, revenue AS annual_revenue_usd
FROM history_book WHERE as_of = $as_of::DATE AND ($desk = 'ALL' OR desk = $desk)
ORDER BY desk, notional_usd DESC;
