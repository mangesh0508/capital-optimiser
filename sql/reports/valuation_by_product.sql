-- What is each product worth today? Values in USD m; gains and losses are shown separately because they do not cancel in risk.
SELECT p.desk, p.product, count(*) AS trades,
       round(sum(greatest(v.value_usd, 0)) / 1e6, 1)                  AS assets_m,
       round(sum(least(v.value_usd, 0)) / 1e6, 1)                     AS liabilities_m,
       round(sum(v.value_usd) / 1e6, 1)                               AS net_m,
       round(100 * sum(abs(v.value_usd)) / sum(p.notional_usd), 2)    AS avg_size_pct_notional
FROM v_positions p JOIN valuations v USING (trade_id) GROUP BY ALL ORDER BY p.desk, p.product;
