-- Page 3 trends: each desk's RWA and leverage exposure at each month-end (market RWA = the desk's own charge). USD.
SELECT as_of, desk, revenue, credit_rwa, market_rwa, rwa, leverage_exposure, tier1_for_rwa, tier1_for_leverage
FROM history_desk_resources WHERE $desk = 'ALL' OR desk = $desk ORDER BY as_of, desk;
