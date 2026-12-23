-- Page 3: the 10 clients with the largest exposure, and their cumulative share of the total. USD.
WITH c AS (
    SELECT counterparty_id, sum(ead) AS ead, sum(replacement_cost) AS replacement_cost, count(*) AS netting_sets
    FROM history_saccr_netting_sets WHERE as_of = $as_of::DATE AND ($desk = 'ALL' OR desk = $desk)
    GROUP BY counterparty_id)
SELECT rank() OVER (ORDER BY ead DESC, counterparty_id) AS rank, counterparty_id, p.counterparty_type, p.rating,
       ead, replacement_cost, netting_sets,
       sum(ead) OVER (ORDER BY ead DESC, counterparty_id) / sum(ead) OVER () AS cumulative_share
FROM c JOIN counterparties p USING (counterparty_id)
ORDER BY rank LIMIT 10;
