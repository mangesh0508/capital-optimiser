-- What do margin agreements do to exposure? Compares each group with the same trades if nobody posted margin. USD m.
SELECT CASE WHEN is_margined THEN 'margined' ELSE 'not margined' END AS agreement, count(*) AS netting_sets,
       round(sum(ead_unmargined) / 1e6)  AS ead_if_unmargined, round(sum(ead) / 1e6) AS ead,
       round(100 * (1 - sum(ead) / sum(ead_unmargined)), 1) AS reduction_pct,
       count(*) FILTER (basis = 'margined, capped') AS capped_sets
FROM saccr_netting_sets GROUP BY 1 ORDER BY 1;
