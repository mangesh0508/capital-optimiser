-- Most revenue the bank can earn for each Tier 1 budget. USD m.
SELECT budget_vs_today, round(tier1_budget / 1e6) AS tier1_budget,
       round(max(revenue) FILTER (version = 'linear') / 1e6, 1)      AS revenue_linear,
       round(max(revenue) FILTER (version = 'diversified') / 1e6, 1) AS revenue_diversified
FROM optimiser_frontier GROUP BY ALL ORDER BY 1;
