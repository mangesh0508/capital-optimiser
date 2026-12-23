-- Is each limit full, and what would one more dollar of it earn? USD m; shadow price in cents of revenue per $1.
SELECT version, book, limit_name, round(used / 1e6) AS used, round(limit_value / 1e6) AS limit_value,
       round(100 * used / limit_value, 1) AS pct_used, round(100 * shadow_price, 3) AS cents_per_dollar,
       round(revenue / 1e6, 1) AS firm_revenue
FROM optimiser_limits ORDER BY version DESC, book DESC, limit_name DESC;
