-- Page 3 dumbbell: exposure with margin agreements, and the same trades if nobody posted margin. USD.
SELECT CASE WHEN is_margined THEN 'Margined' ELSE 'Not margined' END AS agreement, count(*) AS netting_sets,
       sum(ead_unmargined) AS ead_if_unmargined, sum(ead) AS ead,
       count(*) FILTER (basis = 'margined, capped') AS capped_sets
FROM history_saccr_netting_sets WHERE as_of = $as_of::DATE AND ($desk = 'ALL' OR desk = $desk)
GROUP BY ALL ORDER BY agreement;
