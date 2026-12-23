-- Credit RWA by desk and source, with the average risk weight. USD m.
SELECT source, desk, count(*) AS items, round(sum(exposure) / 1e6) AS exposure, round(sum(rwa) / 1e6) AS rwa,
       round(100 * sum(rwa) / sum(exposure)) AS average_risk_weight_pct
FROM credit_rwa GROUP BY ALL ORDER BY rwa DESC;
