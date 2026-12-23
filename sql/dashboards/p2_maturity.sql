-- Page 2: when today's book runs off. Gross notional in USD by desk and maturity bucket (today only).
WITH b AS (
    SELECT desk, notional_usd,
           CASE WHEN years_to_maturity IS NULL THEN '5 no maturity'
                WHEN years_to_maturity <= 0.25 THEN '1 up to 3m' WHEN years_to_maturity <= 1 THEN '2 3m to 1y'
                WHEN years_to_maturity <= 5 THEN '3 1y to 5y' ELSE '4 over 5y' END AS b
    FROM v_positions WHERE $desk = 'ALL' OR desk = $desk)
SELECT desk, substr(b, 3) AS bucket, b[1]::INTEGER AS bucket_order, sum(notional_usd) AS notional_usd, count(*) AS trades
FROM b GROUP BY desk, b ORDER BY desk, bucket_order;
