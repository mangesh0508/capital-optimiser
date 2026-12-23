-- Who do we trade with most, and how concentrated is the book?
WITH c AS (
    SELECT counterparty_id, counterparty_type, counterparty_rating, count(*) AS trades, sum(notional_usd) AS n
    FROM v_positions WHERE counterparty_id IS NOT NULL GROUP BY ALL)
SELECT rank() OVER (ORDER BY n DESC) AS rank, counterparty_id, counterparty_type, counterparty_rating, trades,
       round(n / 1e9, 2)                                                  AS gross_notional_bn,
       round(100 * sum(n) OVER (ORDER BY n DESC) / sum(n) OVER (), 1)     AS cumulative_pct
FROM c ORDER BY rank LIMIT 10;
