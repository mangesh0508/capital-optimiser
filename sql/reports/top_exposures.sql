-- Which clients would hurt most if they defaulted? USD m, all desks together.
SELECT rank() OVER (ORDER BY sum(ead) DESC) AS rank, counterparty_id, counterparty_type, rating,
       round(sum(ead) / 1e6, 1) AS ead, round(sum(replacement_cost) / 1e6, 1) AS replacement_cost,
       round(100 * sum(sum(ead)) OVER (ORDER BY sum(ead) DESC) / sum(sum(ead)) OVER (), 1) AS cumulative_pct
FROM saccr_netting_sets JOIN counterparties USING (counterparty_id)
GROUP BY counterparty_id, counterparty_type, rating ORDER BY rank LIMIT 10;
