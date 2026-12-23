-- STEP 8. Credit RWA and leverage exposure. Rules: docs/03_rwa_and_leverage.md. All amounts in USD.

CREATE OR REPLACE VIEW v_constants AS
SELECT max(value) FILTER (name = 'COMMITMENT_CCF') AS COMMITMENT_CCF,
       max(value) FILTER (name = 'FX_MISMATCH_HAIRCUT_10D') AS FX_MISMATCH_HAIRCUT_10D,
       max(value) FILTER (name = 'REPO_HOLDING_DAYS') AS REPO_HOLDING_DAYS,
       max(value) FILTER (name = 'MIN_TIER1_TO_RWA') AS MIN_TIER1_TO_RWA,
       max(value) FILTER (name = 'MIN_TIER1_TO_LEVERAGE') AS MIN_TIER1_TO_LEVERAGE
FROM ref_regulatory_constants;

-- ---------- Repo: what we handed over, what we hold, and how much either could move ----------
CREATE OR REPLACE VIEW v_repo_legs AS
WITH legs AS (
    SELECT p.trade_id, p.netting_set_id, p.desk, p.counterparty_id, p.currency,
           p.product = 'REPO'                                        AS security_lent,
           abs(v.value_usd)                                          AS cash,
           p.collateral_value * f.usd_per_unit                       AS security,
           h.haircut_10d,
           -- Not margined: nothing is topped up until the trade ends, so use its remaining business days
           CASE WHEN n.is_margined THEN 1 ELSE greatest(1, ceil(p.years_to_maturity * 250)) END AS days_between_margin
    FROM v_positions p JOIN valuations v USING (trade_id)
    JOIN netting_sets n ON n.netting_set_id = p.netting_set_id
    JOIN v_fx_to_usd f ON f.currency = p.currency
    LEFT JOIN ref_collateral_haircuts h
      ON h.issuer_type = p.collateral_type
     AND h.rating_group = CASE WHEN p.collateral_rating IN ('AAA', 'AA') THEN 'AAA-AA'
                               WHEN p.collateral_rating IN ('A', 'BBB')  THEN 'A-BBB' ELSE 'BB' END
     AND p.collateral_maturity_years > h.maturity_over_years AND p.collateral_maturity_years <= h.maturity_up_to_years
    WHERE p.product IN ('REPO', 'REVERSE_REPO'))
SELECT legs.*, CASE WHEN security_lent THEN security ELSE cash END AS lent,
       CASE WHEN security_lent THEN cash ELSE security END         AS received,
       CASE WHEN security_lent THEN 1 ELSE -1 END                  AS security_sign,
       haircut_10d * sqrt((days_between_margin + REPO_HOLDING_DAYS - 1) / 10) AS haircut        -- CRE22.59
FROM legs, v_constants;

-- CRE22.65: current gap + 0.4 x net security risk + 0.6 x gross security risk / sqrt(N) + currency risk
CREATE OR REPLACE TABLE repo_exposure AS
WITH ranked AS (SELECT *, max(security) OVER (PARTITION BY netting_set_id) AS largest FROM v_repo_legs),
securities AS (
    SELECT netting_set_id, any_value(desk) AS desk, any_value(counterparty_id) AS counterparty_id, count(*) AS trades,
           sum(lent) AS lent, sum(received) AS received, max(days_between_margin) AS days_between_margin,
           abs(sum(security_sign * security * haircut)) AS net_risk, sum(security * haircut) AS gross_risk,
           count(*) FILTER (security >= largest / 10)   AS securities_counted
    FROM ranked GROUP BY netting_set_id),
currencies AS (
    SELECT netting_set_id, sum(abs(gap)) AS fx_gap
    FROM (SELECT netting_set_id, currency, sum(lent - received) AS gap FROM v_repo_legs WHERE currency <> 'USD' GROUP BY ALL)
    GROUP BY netting_set_id)
SELECT s.*, n.initial_margin_usd AS initial_margin, coalesce(fx_gap, 0) AS fx_gap,
       greatest(0, lent - received - n.initial_margin_usd)          AS current_gap,             -- LEV30.37(2)
       greatest(0, lent - received - n.initial_margin_usd + 0.4 * net_risk + 0.6 * gross_risk / sqrt(securities_counted)
                 + coalesce(fx_gap, 0) * FX_MISMATCH_HAIRCUT_10D
                   * sqrt((days_between_margin + REPO_HOLDING_DAYS - 1) / 10)) AS exposure
FROM securities s JOIN netting_sets n USING (netting_set_id) LEFT JOIN currencies USING (netting_set_id), v_constants;

-- ---------- Credit RWA = exposure x risk weight of the client ----------
CREATE OR REPLACE TABLE credit_rwa AS
WITH exposures AS (
    SELECT 'DERIVATIVES' AS source, desk, counterparty_id, ead AS exposure FROM saccr_netting_sets
    UNION ALL SELECT 'REPO', desk, counterparty_id, exposure FROM repo_exposure
    UNION ALL SELECT 'COMMITMENTS', desk, counterparty_id, notional_usd * COMMITMENT_CCF          -- CRE20.98
              FROM v_positions, v_constants WHERE product = 'LOAN_COMMITMENT')
SELECT e.*, c.counterparty_type, c.rating, w.risk_weight, exposure * w.risk_weight AS rwa
FROM exposures e JOIN counterparties c USING (counterparty_id)
LEFT JOIN ref_credit_risk_weights w ON w.counterparty_type = c.counterparty_type AND w.rating = c.rating;

-- ---------- Credit protection sold (LEV30.31) ----------
-- Protection bought offsets protection sold only on the same name, and only if it lasts at least as long.
-- For each sale's maturity m, compare everything sold for m or longer with everything bought for m or longer.
-- The largest shortfall is the part that cannot be offset.
CREATE OR REPLACE TABLE protection_sold AS
WITH cds AS (
    SELECT desk, underlying, maturity_date, direction,
           sum(CASE direction WHEN 'SHORT' THEN notional_usd ELSE -notional_usd END)
               OVER (PARTITION BY desk, underlying ORDER BY maturity_date DESC) AS shortfall,     -- same date counts together
           CASE direction WHEN 'SHORT' THEN notional_usd ELSE 0 END AS sold
    FROM v_positions WHERE product IN ('CDS_SINGLE', 'CDS_INDEX'))
SELECT desk, underlying, sum(sold) AS sold,
       greatest(0, coalesce(max(shortfall) FILTER (direction = 'SHORT'), 0)) AS not_offset
FROM cds GROUP BY desk, underlying;

-- ---------- Leverage exposure, by component ----------
CREATE OR REPLACE TABLE leverage_exposure AS
SELECT 'Derivatives' AS component, desk, sum(leverage_exposure) AS exposure, 'LEV30.13-30.25' AS rule
    FROM saccr_netting_sets GROUP BY desk
UNION ALL SELECT 'Credit protection sold', desk, sum(not_offset), 'LEV30.30-30.35' FROM protection_sold GROUP BY desk
UNION ALL SELECT 'Bonds and equities', p.desk, sum(greatest(v.value_usd, 0)), 'LEV30.8-30.9'
    FROM v_positions p JOIN valuations v USING (trade_id)
    WHERE p.product IN ('GOVT_BOND', 'CORP_BOND', 'CASH_EQUITY') GROUP BY p.desk
UNION ALL SELECT 'Repo cash lent', desk, sum(cash), 'LEV30.37(1)' FROM v_repo_legs WHERE NOT security_lent GROUP BY desk
UNION ALL SELECT 'Repo counterparty gap', desk, sum(current_gap), 'LEV30.37(2)' FROM repo_exposure GROUP BY desk
UNION ALL SELECT 'Undrawn commitments', desk, sum(notional_usd * COMMITMENT_CCF), 'LEV30.52'
    FROM v_positions, v_constants WHERE product = 'LOAN_COMMITMENT' GROUP BY desk;

-- ---------- Everything a desk uses, next to what it earns ----------
CREATE OR REPLACE VIEW desk_resources AS
WITH credit AS (SELECT desk, sum(rwa) AS credit_rwa FROM credit_rwa GROUP BY desk),
market AS (SELECT scope AS desk, sum(rwa) AS market_rwa FROM market_rwa WHERE applies AND scope <> 'FIRM' GROUP BY scope),
lev AS (SELECT desk, sum(exposure) AS leverage_exposure FROM leverage_exposure GROUP BY desk),
earned AS (SELECT desk, sum(annual_revenue_usd) AS revenue FROM v_positions GROUP BY desk)
SELECT desk, revenue, coalesce(credit_rwa, 0) AS credit_rwa, coalesce(market_rwa, 0) AS market_rwa,
       coalesce(credit_rwa, 0) + coalesce(market_rwa, 0) AS rwa, leverage_exposure,
       (coalesce(credit_rwa, 0) + coalesce(market_rwa, 0)) * MIN_TIER1_TO_RWA AS tier1_for_rwa,
       leverage_exposure * MIN_TIER1_TO_LEVERAGE                             AS tier1_for_leverage
FROM earned LEFT JOIN credit USING (desk) LEFT JOIN market USING (desk) LEFT JOIN lev USING (desk), v_constants;
