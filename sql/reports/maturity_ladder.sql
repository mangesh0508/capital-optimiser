-- When does each desk's book run off? Gross notional in USD bn.
SELECT desk,
       round(sum(notional_usd) FILTER (years_to_maturity <= 0.25) / 1e9, 2)                             AS up_to_3m,
       round(sum(notional_usd) FILTER (years_to_maturity > 0.25 AND years_to_maturity <= 1) / 1e9, 2)   AS m3_to_1y,
       round(sum(notional_usd) FILTER (years_to_maturity > 1 AND years_to_maturity <= 5) / 1e9, 2)      AS y1_to_5y,
       round(sum(notional_usd) FILTER (years_to_maturity > 5) / 1e9, 2)                                 AS over_5y,
       round(sum(notional_usd) FILTER (years_to_maturity IS NULL) / 1e9, 2)                             AS no_maturity
FROM v_positions GROUP BY desk ORDER BY desk;
