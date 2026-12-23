-- Page 3: leverage exposure by component and desk (LEV30). USD.
SELECT component, desk, rule, exposure, exposure / sum(exposure) OVER () AS share_of_total
FROM history_leverage_exposure WHERE as_of = $as_of::DATE AND ($desk = 'ALL' OR desk = $desk)
ORDER BY exposure DESC;
