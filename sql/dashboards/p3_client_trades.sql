-- Page 3 drill-down: one client's trades as SA-CCR sees them, today. USD.
SELECT n.netting_set_id, n.desk, n.is_margined, t.trade_id, p.product, t.asset_class, t.hedging_set,
       t.notional, t.value, t.delta, t.maturity_factor, t.supervisory_factor, t.effective_notional,
       n.replacement_cost AS set_replacement_cost, n.pfe AS set_pfe, n.ead AS set_ead
FROM saccr_trades t JOIN saccr_netting_sets n USING (netting_set_id) JOIN trades p USING (trade_id)
WHERE n.counterparty_id = $counterparty_id ORDER BY n.desk, abs(t.effective_notional) DESC;
