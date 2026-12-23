-- Page 4 trend: the desk sizes the optimiser would have chosen at each month-end.
SELECT as_of, version, desk, scale, revenue FROM history_optimiser_desks
WHERE $desk = 'ALL' OR desk = $desk ORDER BY as_of, version, desk;
