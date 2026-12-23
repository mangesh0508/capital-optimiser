-- Page 4: most revenue for each Tier 1 budget (budget_vs_today = 1 is today's), for both versions. USD.
SELECT budget_vs_today, tier1_budget, version, revenue
FROM history_optimiser_frontier WHERE as_of = $as_of::DATE ORDER BY version, budget_vs_today;
