-- Where does the leverage exposure come from? USD m.
SELECT component, desk, rule, round(exposure / 1e6) AS exposure,
       round(100 * exposure / sum(exposure) OVER (), 1) AS pct_of_firm
FROM leverage_exposure ORDER BY exposure DESC;
