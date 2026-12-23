-- Market risk RWA under the scenario that applies. The firm needs less than the sum of its desks. USD m.
SELECT scope, any_value(scenario) AS scenario, round(sum(rwa) / 1e6) AS total,
       round(sum(rwa) FILTER (risk_class = 'GIRR') / 1e6) AS rates, round(sum(rwa) FILTER (risk_class = 'CSR') / 1e6) AS credit_spread,
       round(sum(rwa) FILTER (risk_class = 'EQUITY') / 1e6) AS equity, round(sum(rwa) FILTER (risk_class = 'FX') / 1e6) AS fx
FROM market_rwa WHERE applies GROUP BY scope ORDER BY scope = 'FIRM', total DESC;
