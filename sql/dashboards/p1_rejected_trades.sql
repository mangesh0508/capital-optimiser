-- Page 1 drill-down: every rejected trade, with the first rule it broke.
SELECT reject_reason AS reason, trade_id, product, desk, currency, notional, trade_date, maturity_date, counterparty_id
FROM rejected_trades ORDER BY reason, trade_id;
