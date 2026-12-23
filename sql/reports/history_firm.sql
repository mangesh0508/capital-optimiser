-- The firm month by month: size, resources, which limit binds, and what the optimiser would gain. USD m.
WITH firm AS (
    SELECT as_of, sum(revenue) revenue, sum(credit_rwa) credit_rwa, sum(leverage_exposure) leverage_exposure
    FROM history_desk_resources GROUP BY as_of),
market AS (SELECT as_of, sum(rwa) market_rwa FROM history_market_rwa WHERE scope = 'FIRM' AND applies GROUP BY as_of),
opt AS (SELECT as_of, max(revenue) FILTER (book = 'optimal') best, max(revenue) FILTER (book = 'today') now
        FROM history_optimiser_limits WHERE version = 'diversified' GROUP BY as_of),
book AS (SELECT as_of, sum(trades) trades FROM history_book GROUP BY as_of)
SELECT as_of, trades, round(revenue / 1e6, 1) AS revenue, round((credit_rwa + market_rwa) / 1e6) AS rwa,
       round(leverage_exposure / 1e6) AS leverage_exposure,
       CASE WHEN (credit_rwa + market_rwa) * 0.085 > leverage_exposure * 0.03 THEN 'RWA' ELSE 'LEVERAGE' END AS binding_limit,
       round(100 * (best / now - 1), 1) AS optimiser_gain_pct
FROM firm JOIN market USING (as_of) JOIN opt USING (as_of) JOIN book USING (as_of) ORDER BY as_of;
