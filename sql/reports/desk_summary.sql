-- How big is each desk, and what does it earn?
SELECT desk,
       count(*)                                                             AS trades,
       round(sum(notional_usd) / 1e9, 2)                                    AS gross_notional_bn,
       round(100 * sum(notional_usd) / sum(sum(notional_usd)) OVER (), 1)   AS pct_of_firm,
       round(sum(annual_revenue_usd) / 1e6, 1)                              AS revenue_m,
       round(1e4 * sum(annual_revenue_usd) / sum(notional_usd), 1)          AS revenue_bps,
       round(sum(notional_usd * years_to_maturity) / sum(notional_usd) FILTER (years_to_maturity IS NOT NULL), 1) AS avg_life_years
FROM v_positions GROUP BY desk ORDER BY gross_notional_bn DESC;
