-- How big should each desk be? Today against both versions of the optimiser. USD m.
SELECT desk, round(max(scale) FILTER (version = 'linear'), 2)      AS size_linear,
       round(max(scale) FILTER (version = 'diversified'), 2)       AS size_diversified,
       round(max(revenue / scale) FILTER (version = 'linear') / 1e6, 1) AS revenue_today,
       round(max(revenue) FILTER (version = 'diversified') / 1e6, 1)    AS revenue_diversified,
       round(max(credit_rwa + market_rwa) FILTER (version = 'diversified') / 1e6) AS rwa_diversified,
       round(max(leverage_exposure) FILTER (version = 'diversified') / 1e6)       AS leverage_diversified
FROM optimiser_desks GROUP BY desk ORDER BY size_diversified DESC;
