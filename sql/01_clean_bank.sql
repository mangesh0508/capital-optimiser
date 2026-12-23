-- STEP 4 - CLEAN THE BANK DATA
-- raw_* tables hold the feed as text, exactly as received. Nothing is deleted silently:
-- a trade ends up either in `trades` or in `rejected_trades` with a reason.

CREATE OR REPLACE TABLE counterparties AS
SELECT DISTINCT
    trim(counterparty_id)                       AS counterparty_id,
    trim(name)                                  AS name,
    upper(trim(counterparty_type))              AS counterparty_type,
    coalesce(upper(trim(rating)), 'NR')         AS rating,          -- blank rating = not rated
    region
FROM raw_counterparties;

CREATE OR REPLACE TABLE netting_sets AS
SELECT netting_set_id, counterparty_id, desk,
       is_margined::BOOLEAN AS is_margined, threshold_usd::DOUBLE AS threshold_usd,
       min_transfer_usd::DOUBLE AS min_transfer_usd, initial_margin_usd::DOUBLE AS initial_margin_usd
FROM raw_netting_sets;

-- 1) Repair formats: spaces, lower case, thousands commas, two date styles
CREATE OR REPLACE TEMP TABLE typed AS
SELECT
    trim(trade_id)                                              AS trade_id,
    version::INTEGER                                            AS version,
    product, desk, direction,
    upper(trim(currency))                                       AS currency,
    try_cast(replace(notional, ',', '') AS DOUBLE)              AS notional,
    coalesce(try_strptime(trade_date, '%Y-%m-%d'),
             try_strptime(trade_date, '%d/%m/%Y'))::DATE        AS trade_date,
    coalesce(try_strptime(maturity_date, '%Y-%m-%d'),
             try_strptime(maturity_date, '%d/%m/%Y'))::DATE     AS maturity_date,
    try_cast(underlying_end_date AS DATE)                       AS underlying_end_date,
    underlying,
    try_cast(strike AS DOUBLE)                                  AS strike,
    try_cast(quantity AS DOUBLE)                                AS quantity,
    option_type, reference_rating,
    try_cast(try_cast(frtb_bucket AS DOUBLE) AS INTEGER)        AS frtb_bucket,
    collateral_type, collateral_rating,
    try_cast(collateral_maturity_years AS DOUBLE)               AS collateral_maturity_years,
    try_cast(collateral_value AS DOUBLE)                        AS collateral_value,
    counterparty_id,
    try_cast(revenue_bps AS DOUBLE)                             AS revenue_bps
FROM raw_trades;

-- 2) Keep only the latest version of each trade; this also removes exact duplicates
CREATE OR REPLACE TEMP TABLE latest AS
SELECT * EXCLUDE (rn)
FROM (SELECT *, row_number() OVER (PARTITION BY trade_id ORDER BY version DESC) AS rn FROM typed)
WHERE rn = 1;

-- 3) Validate. The first rule broken is the reason recorded.
CREATE OR REPLACE TEMP TABLE checked AS
SELECT t.*,
    CASE
        WHEN t.notional IS NULL                                          THEN 'missing notional'
        WHEN t.notional <= 0                                             THEN 'notional not positive'
        WHEN t.currency NOT IN ('USD', 'EUR', 'JPY')                     THEN 'unknown currency'
        WHEN t.trade_date IS NULL                                        THEN 'unreadable trade date'
        WHEN t.trade_date > s.as_of                                      THEN 'trade date in the future'
        WHEN t.maturity_date IS NULL AND t.product <> 'CASH_EQUITY'      THEN 'missing maturity'
        WHEN t.maturity_date <= t.trade_date                             THEN 'maturity before trade date'
        WHEN t.maturity_date <= s.as_of                                  THEN 'already matured'
        WHEN t.counterparty_id IS NULL
             AND t.product NOT IN ('GOVT_BOND', 'CORP_BOND', 'CASH_EQUITY') THEN 'missing counterparty'
        WHEN t.counterparty_id IS NOT NULL AND c.counterparty_id IS NULL THEN 'unknown counterparty'
    END AS reject_reason
FROM latest t
CROSS JOIN settings s
LEFT JOIN counterparties c USING (counterparty_id);

CREATE OR REPLACE TABLE rejected_trades AS
SELECT * FROM checked WHERE reject_reason IS NOT NULL ORDER BY trade_id;

CREATE OR REPLACE TABLE trades AS
SELECT * EXCLUDE (reject_reason),
       CASE WHEN counterparty_id IS NOT NULL THEN counterparty_id || '-' || desk END AS netting_set_id
FROM checked WHERE reject_reason IS NULL ORDER BY trade_id;

-- 4) One enriched view, in USD on the valuation date, used by every report and calculation
CREATE OR REPLACE VIEW v_fx_to_usd AS
WITH r AS (SELECT pair, rate FROM fx, settings WHERE date = as_of)
SELECT 'USD' AS currency, 1.0::DOUBLE AS usd_per_unit
UNION ALL SELECT 'EUR', rate     FROM r WHERE pair = 'EURUSD'
UNION ALL SELECT 'JPY', 1 / rate FROM r WHERE pair = 'USDJPY';

CREATE OR REPLACE VIEW v_positions AS
SELECT t.*,
       CASE t.direction WHEN 'LONG' THEN 1 ELSE -1 END                          AS sign,
       e.close                                                                  AS spot,
       coalesce(t.quantity * e.close, t.notional) * f.usd_per_unit              AS notional_usd,  -- shares at today's price
       t.notional * f.usd_per_unit * t.revenue_bps / 1e4                        AS annual_revenue_usd,
       date_diff('day', s.as_of, t.maturity_date) / 365.25                      AS years_to_maturity,
       c.counterparty_type, c.rating AS counterparty_rating, c.region
FROM trades t
CROSS JOIN settings s
JOIN v_fx_to_usd f USING (currency)
LEFT JOIN equity e ON e.ticker = t.underlying AND e.date = s.as_of
LEFT JOIN counterparties c USING (counterparty_id);

-- 5) The trade archive: trades no longer in today's book (matured, or older than the book shows).
--    Used only to replay past month-ends (step 10). Same repairs and checks, except the as-of rules.
CREATE OR REPLACE TABLE trade_archive AS
SELECT trade_id, version::INTEGER AS version, product, desk, direction, upper(trim(currency)) AS currency,
       try_cast(notional AS DOUBLE) AS notional, trade_date::DATE AS trade_date, maturity_date::DATE AS maturity_date,
       try_cast(underlying_end_date AS DATE) AS underlying_end_date, underlying, try_cast(strike AS DOUBLE) AS strike,
       try_cast(quantity AS DOUBLE) AS quantity, option_type, reference_rating,
       try_cast(try_cast(frtb_bucket AS DOUBLE) AS INTEGER) AS frtb_bucket, collateral_type, collateral_rating,
       try_cast(collateral_maturity_years AS DOUBLE) AS collateral_maturity_years,
       try_cast(collateral_value AS DOUBLE) AS collateral_value, a.counterparty_id,
       try_cast(revenue_bps AS DOUBLE) AS revenue_bps,
       CASE WHEN a.counterparty_id IS NOT NULL THEN a.counterparty_id || '-' || desk END AS netting_set_id
FROM raw_trade_archive a LEFT JOIN counterparties c USING (counterparty_id)
WHERE try_cast(notional AS DOUBLE) > 0 AND maturity_date::DATE > trade_date::DATE
  AND (a.counterparty_id IS NULL OR c.counterparty_id IS NOT NULL);

-- The book on any date: today's trades booked by then, plus archive trades alive and still shown then.
-- A trade is shown until 95% of its life has passed, and for at most 5 years (the generator's rule).
CREATE OR REPLACE MACRO book_on(d) AS TABLE
SELECT * FROM trades WHERE trade_date <= d
UNION ALL BY NAME
SELECT * FROM trade_archive
WHERE trade_date <= d AND maturity_date > d
  AND date_diff('day', trade_date, d) < least(0.95 * date_diff('day', trade_date, maturity_date), 5 * 365);
