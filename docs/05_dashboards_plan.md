# 5. Dashboards: the plan

Agreed on 22 Dec 2026: **React + FastAPI**, four pages, and a **real 12-month history** so trends are genuine.

## Architecture
```
data/warehouse.duckdb  (read-only)
        |
FastAPI  api/            one endpoint per chart, plain SQL from sql/dashboards/; POST /optimise reruns the optimiser
        |  JSON
React    web/            Vite + TypeScript, Recharts; one filter row per page (month, desk); light and dark mode
```
- The API only reads. The single exception, `/optimise`, computes in memory and writes nothing.
- Every chart has a **table view** toggle and a CSV download.
- Colours follow the dataviz rules: one hue for magnitudes, fixed colours per desk (a desk keeps its colour on every page and under every filter), status colours only for limit breaches, palette checked with the validator. No dual-axis charts.

## Step 0: a real history (before any chart) - DONE, see [06_history.md](06_history.md)
Today the bank only holds trades alive on 18 Dec 2026, so earlier dates would show a book that seems to grow.
1. **Generate trades that have already matured**, from a separate random stream, so today's 5,000 trades and every result so far stay identical.
2. **Credit spreads per month-end**: a monthly path per rating, labelled ASSUMED (no free public source).
3. **Rerun valuation, SA-CCR, market risk, credit RWA, leverage and the optimiser** for 13 dates: each month-end from Dec 2025 to Nov 2026, plus 18 Dec 2026. Results gain an `as_of` column.
4. **Checks:** today's figures unchanged, every trade alive on a date counted once, and the monthly totals reconcile with the per-date tables.

## Page 1 - Data pipeline and quality
*Can I trust the numbers?* Strongest page for data-analyst roles.

| Chart | Form | Source |
|---|---|---|
| Files, records in, trades accepted, rejected, last refresh | KPI row | `data/raw/manifest.csv`, `trades`, `rejected_trades` |
| Pipeline: raw records to duplicates removed to accepted | stepped flow with counts | cleaning log |
| Rejected trades by reason | ranked horizontal bars, one hue | `rejected_trades` |
| Flagged market moves by series and year | heatmap, one hue | `is_outlier` columns |
| Source freshness (address, time, fingerprint) | table | manifest |

## Page 2 - Market and book
*What does the bank hold, and what has the market done?*

| Chart | Form | Source |
|---|---|---|
| Yield curves today against a year ago, per currency | small multiples, today highlighted, a year ago in grey | `rates` |
| FX and equity indices since 2020 | lines indexed to 100, one axis | `fx`, `equity` |
| Realised volatility over time | line | `equity`, `fx` |
| Notional and value by desk and product | ranked bars; value as bars either side of zero | `v_positions`, `valuations` |
| Maturity ladder | columns by bucket, one hue | `maturity_ladder` |
| Book size by desk, month by month | stacked columns | history |

## Page 3 - Exposure and capital
*How much capital does each desk use, and which limit binds?*

| Chart | Form | Source |
|---|---|---|
| EAD, RWA, leverage exposure, Tier 1 needed, binding limit | KPI row | `desk_resources` |
| From positive value to EAD: netting, collateral, future exposure, x 1.4 | waterfall | `saccr_netting_sets` |
| Margin effect: EAD with and without margining | dumbbell per agreement type | `margin_effect` |
| Top 10 clients, with cumulative share | ranked bars and table | `top_exposures` |
| RWA by desk, split into derivatives, repo, commitments, market | stacked horizontal bars | `credit_rwa`, `market_rwa` |
| Market RWA, desk by risk class | heatmap, one hue | `market_rwa` |
| Leverage exposure by component | ranked bars | `leverage_components` |
| Tier 1 needed for each limit against the budget | meter list | `desk_resources` |
| RWA by desk over time; leverage by desk over time | two separate line charts | history |
| Click a client: its agreements and trades, with delta and effective notional | drill-down table | `saccr_trades` |

## Page 4 - Optimiser and what-if
*Same capital, better mix?*

| Chart | Form | Source |
|---|---|---|
| Controls: Tier 1 budget (80-120%), desk bounds, linear or diversified | one control row; rerun in under a second | `POST /optimise` |
| Revenue and return on Tier 1, today against optimal | KPI row | result |
| Desk sizes, today against optimal | dumbbell | `optimiser_desks` |
| RWA and leverage used at the optimum | meters | `optimiser_limits` |
| Value of $1 more of each limit, and of Tier 1 | stat tiles | shadow prices |
| Efficient frontier, with today's book marked | line plus a point | `optimiser_frontier` |
| Each desk's share of the firm market charge (can be negative) | bars either side of zero | Euler allocation |
| What the optimiser would have said each month | desk sizes over time | history |

## Order of work and checks
| Step | Done when |
|---|---|
| 0. History | checks above pass; all current tests unchanged |
| 1. API - DONE, see [07_api.md](07_api.md) | every endpoint has a test that its numbers equal the SQL reports |
| 2. All four pages - DONE, see [08_web_app.md](08_web_app.md) | each page rendered and screenshot-checked in light and dark mode, palette validated, table views present |
| 3. Package - DONE, see [README](../README.md) | one command starts both; README with screenshots |

## Open question for later
**Public deployment:** Yahoo prices may not be republished. Before the app goes public, the equity charts must show something we may share (returns, volatility, or an official index source). Running locally is fine as is.
