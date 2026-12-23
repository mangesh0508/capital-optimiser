-- Net the derivative trades inside each netting set. If a client defaults, gains and losses under the
-- same legal agreement offset, so the amount at risk today is max(net value, 0) (CRE52.10, before collateral).
CREATE OR REPLACE VIEW v_netting_set_values AS
SELECT p.netting_set_id, any_value(p.desk) AS desk, any_value(p.counterparty_id) AS counterparty_id, count(*) AS trades,
       sum(v.value_usd)                 AS net_value_usd,
       sum(greatest(v.value_usd, 0))    AS gross_positive_usd,
       greatest(sum(v.value_usd), 0)    AS current_exposure_usd
FROM v_positions p JOIN valuations v USING (trade_id)
WHERE v.is_derivative GROUP BY p.netting_set_id;
