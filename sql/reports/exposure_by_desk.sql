-- From today's value to regulatory exposure, by desk. USD m.
SELECT coalesce(desk, 'TOTAL') AS desk, count(*) AS netting_sets,
       round(sum(greatest(value, 0)) / 1e6)       AS positive_value,
       round(sum(replacement_cost) / 1e6)         AS replacement_cost,
       round(sum(pfe) / 1e6)                      AS pfe,
       round(sum(ead) / 1e6)                      AS ead,
       round(sum(leverage_exposure) / 1e6)        AS leverage_exposure
FROM saccr_netting_sets GROUP BY ROLLUP (desk) ORDER BY grouping(desk), ead DESC;
