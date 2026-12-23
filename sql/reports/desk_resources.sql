-- What does each desk use, and what does it earn on it? USD m.
-- The FIRM row uses the firm-wide market charge, where desks partly offset each other.
WITH firm AS (SELECT sum(rwa) AS market FROM market_rwa WHERE scope = 'FIRM' AND applies),
rows AS (
    SELECT desk, revenue, credit_rwa, market_rwa, leverage_exposure FROM desk_resources
    UNION ALL SELECT 'FIRM', sum(revenue), sum(credit_rwa), any_value(firm.market), sum(leverage_exposure)
              FROM desk_resources, firm)
SELECT desk, round(revenue / 1e6, 1) AS revenue, round(credit_rwa / 1e6) AS credit_rwa, round(market_rwa / 1e6) AS market_rwa,
       round((credit_rwa + market_rwa) / 1e6) AS total_rwa, round(leverage_exposure / 1e6) AS leverage_exposure,
       round((credit_rwa + market_rwa) * MIN_TIER1_TO_RWA / 1e6)   AS tier1_for_rwa,
       round(leverage_exposure * MIN_TIER1_TO_LEVERAGE / 1e6)      AS tier1_for_leverage,
       CASE WHEN (credit_rwa + market_rwa) * MIN_TIER1_TO_RWA > leverage_exposure * MIN_TIER1_TO_LEVERAGE
            THEN 'RWA' ELSE 'LEVERAGE' END                         AS binding_limit,
       round(100 * revenue / greatest((credit_rwa + market_rwa) * MIN_TIER1_TO_RWA,
                                      leverage_exposure * MIN_TIER1_TO_LEVERAGE), 1) AS revenue_on_tier1_pct
FROM rows, v_constants ORDER BY desk = 'FIRM', leverage_exposure DESC;
