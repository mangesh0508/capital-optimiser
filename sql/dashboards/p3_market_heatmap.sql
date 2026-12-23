-- Page 3 heatmap: market RWA by desk (and the firm as one book) and risk class, under the scenario that applies. USD.
SELECT scope, risk_class, any_value(scenario) AS scenario, sum(rwa) AS rwa
FROM history_market_rwa WHERE as_of = $as_of::DATE AND applies GROUP BY scope, risk_class
ORDER BY scope = 'FIRM', scope, risk_class;
