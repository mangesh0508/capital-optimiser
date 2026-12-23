-- Page 4 dumbbell: each desk today (size 1) and at the optimum, for both versions. USD.
SELECT version, desk, scale, revenue / scale AS revenue_today, revenue, credit_rwa, market_rwa, leverage_exposure
FROM history_optimiser_desks WHERE as_of = $as_of::DATE ORDER BY version, desk;
