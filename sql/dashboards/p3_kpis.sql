-- Page 3 KPI row for the chosen month-end. For the whole firm, market RWA is the firm-wide charge (desks offset);
-- for one desk it is that desk's own charge. USD.
WITH c AS (SELECT * FROM v_constants),
d AS (SELECT * FROM history_desk_resources WHERE as_of = $as_of::DATE AND ($desk = 'ALL' OR desk = $desk)),
e AS (SELECT coalesce(sum(ead), 0) AS ead FROM history_saccr_netting_sets WHERE as_of = $as_of::DATE AND ($desk = 'ALL' OR desk = $desk)),
f AS (SELECT sum(rwa) AS market FROM history_market_rwa WHERE as_of = $as_of::DATE AND scope = 'FIRM' AND applies),
t AS (SELECT sum(revenue) AS revenue, sum(credit_rwa) AS credit_rwa,
             CASE WHEN $desk = 'ALL' THEN any_value(f.market) ELSE sum(d.market_rwa) END AS market_rwa,
             sum(d.market_rwa) AS market_rwa_desks_added, sum(leverage_exposure) AS leverage_exposure
      FROM d, f)
SELECT $desk AS scope, e.ead, t.revenue, t.credit_rwa, t.market_rwa, t.market_rwa_desks_added,
       t.credit_rwa + t.market_rwa AS rwa, t.leverage_exposure,
       (t.credit_rwa + t.market_rwa) * c.MIN_TIER1_TO_RWA AS tier1_for_rwa,
       t.leverage_exposure * c.MIN_TIER1_TO_LEVERAGE      AS tier1_for_leverage,
       CASE WHEN (t.credit_rwa + t.market_rwa) * c.MIN_TIER1_TO_RWA > t.leverage_exposure * c.MIN_TIER1_TO_LEVERAGE
            THEN 'RWA' ELSE 'LEVERAGE' END AS binding_limit,
       t.revenue / greatest((t.credit_rwa + t.market_rwa) * c.MIN_TIER1_TO_RWA,
                            t.leverage_exposure * c.MIN_TIER1_TO_LEVERAGE) AS revenue_on_tier1
FROM t, e, c;
