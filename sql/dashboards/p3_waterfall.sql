-- Page 3 waterfall: from trade values to EAD (CRE52.1). Each step's amount, and the running total after it. USD.
WITH n AS (
    SELECT n.*, g.gross_positive_value
    FROM history_saccr_netting_sets n
    JOIN history_netting_gross g USING (as_of, netting_set_id)
    WHERE n.as_of = $as_of::DATE AND ($desk = 'ALL' OR n.desk = $desk)),
s AS (SELECT sum(gross_positive_value) AS gross, sum(greatest(value, 0)) AS net_positive,
             sum(replacement_cost) AS rc, sum(pfe) AS pfe, sum(ead) AS ead FROM n),
steps AS (
    SELECT 1 AS step, 'Trades worth more than zero' AS stage, gross AS amount, 'total' AS kind FROM s
    UNION ALL SELECT 2, 'Netting within each agreement', net_positive - gross, 'change' FROM s
    UNION ALL SELECT 3, 'Collateral and margin terms', rc - net_positive, 'change' FROM s
    UNION ALL SELECT 4, 'Replacement cost', rc, 'total' FROM s
    UNION ALL SELECT 5, 'Potential future exposure', pfe, 'change' FROM s
    UNION ALL SELECT 6, 'Basel factor (x 1.4)', ead - rc - pfe, 'change' FROM s
    UNION ALL SELECT 7, 'Exposure at default (EAD)', ead, 'total' FROM s)
SELECT step, stage, kind, amount,
       sum(CASE WHEN kind = 'change' THEN amount ELSE 0 END) OVER (ORDER BY step)
         + first_value(amount) OVER (ORDER BY step) AS running_total
FROM steps WHERE amount IS NOT NULL ORDER BY step;          -- repo has no derivatives: no steps
