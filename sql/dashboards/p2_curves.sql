-- Page 2 small multiples: each currency's curve on the chosen date and one year earlier (last day on or before).
WITH d AS (SELECT $as_of::DATE AS today),
dates AS (
    SELECT currency, max(date) FILTER (date <= today) AS on_date,
           max(date) FILTER (date <= today - INTERVAL 1 YEAR) AS year_ago
    FROM rates, d GROUP BY currency)
SELECT r.currency, any_value(r.rate_type) AS rate_type, r.tenor_years,
       max(r.rate) FILTER (r.date = x.on_date)  AS rate,
       max(r.rate) FILTER (r.date = x.year_ago) AS rate_year_ago,
       any_value(x.on_date) AS date, any_value(x.year_ago) AS date_year_ago
FROM rates r JOIN dates x USING (currency)
WHERE r.date IN (x.on_date, x.year_ago)
GROUP BY r.currency, r.tenor_years ORDER BY r.currency, r.tenor_years;
