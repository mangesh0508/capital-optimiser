-- How have each desk's resources moved month by month? USD m.
SELECT as_of, desk, round(revenue / 1e6, 1) AS revenue, round(rwa / 1e6) AS rwa, round(leverage_exposure / 1e6) AS leverage_exposure
FROM history_desk_resources ORDER BY desk, as_of;
