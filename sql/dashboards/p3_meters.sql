-- Page 3 meters: Tier 1 capital each limit needs for the book, against the Tier 1 budget. USD.
SELECT version, limit_name, used, limit_value, used / limit_value AS share_used,
       used * CASE limit_name WHEN 'RWA' THEN c.MIN_TIER1_TO_RWA ELSE c.MIN_TIER1_TO_LEVERAGE END AS tier1_needed,
       limit_value * CASE limit_name WHEN 'RWA' THEN c.MIN_TIER1_TO_RWA ELSE c.MIN_TIER1_TO_LEVERAGE END AS tier1_budget
FROM history_optimiser_limits, v_constants c
WHERE as_of = $as_of::DATE AND book = 'today' ORDER BY version, limit_name DESC;
