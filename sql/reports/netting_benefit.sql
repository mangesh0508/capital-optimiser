-- How much does netting reduce today's exposure on each derivatives desk?
SELECT desk, count(*) AS netting_sets, round(sum(gross_positive_usd) / 1e6, 1) AS exposure_without_netting_m,
       round(sum(current_exposure_usd) / 1e6, 1) AS exposure_with_netting_m,
       round(100 * (1 - sum(current_exposure_usd) / sum(gross_positive_usd)), 1) AS reduction_pct
FROM v_netting_set_values GROUP BY desk ORDER BY exposure_with_netting_m DESC;
