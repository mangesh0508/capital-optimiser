-- Page 4 meters and tiles: each limit, today and at the optimum, with the value of $1 more of it. USD.
SELECT version, book, limit_name, used, limit_value, used / limit_value AS share_used, shadow_price, revenue
FROM history_optimiser_limits WHERE as_of = $as_of::DATE ORDER BY version, book DESC, limit_name DESC;
