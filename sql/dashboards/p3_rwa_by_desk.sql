-- Page 3 stacked bars: RWA by desk and source. Market RWA here is each desk's own charge. USD.
SELECT desk, source, sum(rwa) AS rwa FROM history_credit_rwa
WHERE as_of = $as_of::DATE AND ($desk = 'ALL' OR desk = $desk) GROUP BY ALL
UNION ALL
SELECT scope, 'MARKET', sum(rwa) FROM history_market_rwa
WHERE as_of = $as_of::DATE AND applies AND scope <> 'FIRM' AND ($desk = 'ALL' OR scope = $desk) GROUP BY scope
ORDER BY desk, source;
