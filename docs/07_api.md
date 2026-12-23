# 7. The dashboard API

`python start.py` prepares the data and starts it. To start only the server, once everything is built: `python run_api.py`.
Interactive docs, where every endpoint can be tried: http://127.0.0.1:8000/docs

## Design
- **One endpoint per chart**, `GET /api/page<n>/<chart>`. Each runs one SQL file in `sql/dashboards/` (same name),
  so every number on a dashboard can be traced to a readable query.
- **Read-only.** Every query opens the warehouse with `read_only=True`. A test calls every endpoint and checks the
  warehouse file is untouched.
- **Two endpoints calculate:** `POST /api/optimise` and `POST /api/frontier` rerun the optimiser in memory for a chosen budget and desk bounds,
  and write nothing. The API builds the optimiser's desk-by-desk matrices once at start-up; a rerun then takes about
  0.01 s (linear) or 0.14 s (diversified, including shadow prices).
- **Full precision in USD.** The pages round for display; the API never does.
- **Filters**, only where a chart takes them, validated (422 if wrong):
  `as_of` (one of the 13 month-ends, default 18 Dec 2026), `desk` (RATES, FX, EQD, CREDIT, REPO or ALL),
  `counterparty_id` (drill-down, e.g. CP003). `format=csv` downloads the same rows as a file.
- Desks are always listed in one fixed order, so each keeps its colour on every page.
- `GET /api/meta` lists the dates, desks and every chart's address; the React app builds its filters from it.

## Response
```json
{"chart": "p3_margin", "page": 3, "title": "Exposure with and without margining", "unit": "USD", "note": "",
 "params": {"as_of": "2026-12-18", "desk": "ALL"},
 "columns": ["agreement", "netting_sets", "ead_if_unmargined", "ead", "capped_sets"],
 "rows": [{"agreement": "Margined", "netting_sets": 124, "ead_if_unmargined": 1813306909.5, "ead": 773360561.8, "capped_sets": 45}, ...]}
```

## Endpoints
| Page | Chart | Filters | What it returns |
|---|---|---|---|
| 1 | `p1_kpis` | - | files, bytes, last refresh, records in, accepted, rejected, duplicates, market values filled and flagged |
| 1 | `p1_pipeline` | - | records at each cleaning stage and how many each removed |
| 1 | `p1_rejections` | - | rejected trades by reason |
| 1 | `p1_outliers` | - | flagged large moves by series and year, with values held and carried over holidays |
| 1 | `p1_checks` | - | eight data rules tested live: items tested and failed |
| 1 | `p1_repairs` | - | records whose format was repaired, by kind |
| 1 | `p1_rejected_trades` | - | every rejected trade with its reason |
| 1 | `p1_flag_days` | - | the six days with most flagged market values |
| 1 | `p1_sources` | - | each raw file's source, download time, size and SHA-256 |
| 2 | `p2_curves` | as_of | each curve on the date and one year earlier |
| 2 | `p2_indexed` | - | FX and equity indexed to 100, weekly |
| 2 | `p2_volatility` | - | realised volatility over 60 trading days (holidays left out), annualised, weekly |
| 2 | `p2_book` | as_of, desk | trades, notional, value and revenue by desk and product |
| 2 | `p2_maturity` | desk | today's notional by maturity bucket |
| 2 | `p2_book_history` | desk | book size by desk at each month-end |
| 3 | `p3_kpis` | as_of, desk | EAD, RWA (credit, market), leverage exposure, Tier 1 for each limit, binding limit, return |
| 3 | `p3_waterfall` | as_of, desk | trade values -> netting -> collateral -> replacement cost -> + PFE -> x 1.4 -> EAD |
| 3 | `p3_margin` | as_of, desk | EAD with margining and if nobody posted margin |
| 3 | `p3_top_clients` | as_of, desk | top 10 clients by EAD with cumulative share |
| 3 | `p3_rwa_by_desk` | as_of, desk | RWA by desk and source (derivatives, repo, commitments, market) |
| 3 | `p3_market_heatmap` | as_of | market RWA by desk (and firm) and risk class |
| 3 | `p3_leverage` | as_of, desk | leverage exposure by component, with its LEV30 paragraph |
| 3 | `p3_meters` | as_of | Tier 1 each limit needs against the budget |
| 3 | `p3_history` | desk | RWA and leverage by desk at each month-end |
| 3 | `p3_client_trades` | counterparty_id | one client's trades with SA-CCR delta, maturity factor and effective notional (today) |
| 4 | `p4_allocation` | as_of | desk sizes today and at the optimum, both versions |
| 4 | `p4_limits` | as_of | limits used, today and optimal, with shadow prices |
| 4 | `p4_frontier` | as_of | most revenue for each Tier 1 budget |
| 4 | `p4_history` | desk | optimal desk sizes at each month-end |
| 4 | `POST /api/frontier` | body | live frontier for chosen desk bounds (the stored one assumes the defaults) |
| 4 | `POST /api/optimise` | body | live rerun: sizes, revenue, return on Tier 1, limits, shadow prices, Euler market shares |

`POST /api/optimise` body (all optional):
```json
{"version": "diversified", "tier1_budget_vs_today": 1.1, "desk_bounds": {"FX": [0.5, 1.0]}}
```
Budget must be 0.8 to 1.2; bounds 0 <= lower <= upper <= 3. If no sizes fit, it answers 422 with the reason.

**Today only:** the client drill-down, the maturity ladder and the live optimiser use today's book, because
trade-level SA-CCR results and sensitivities are kept only for today. Every other page-3 and page-4 chart works
for any month-end.

## A chart added for the waterfall
The history now also keeps, per netting set, the sum of trade values above zero before netting
(`history_netting_gross`), so the waterfall can show the netting step in every month. A test checks its net value
equals the netting set's value in every month.

## Checks (`tests/test_api.py`, 40 tests)
- Every chart answers for every month-end; every desk filter returns only that desk; CSV equals JSON.
- Each chart's numbers equal the existing SQL report for the same question: data quality, valuation by product,
  maturity ladder, desk resources (firm and each desk), exposure by desk, margin effect, top exposures, credit and
  market RWA, leverage components, history by desk, optimal allocation, limits and shadow prices, efficient frontier.
- The waterfall's steps add up to EAD, and its first step equals the trade-level total.
- The live optimiser reproduces the stored answers (sizes to 1e-6, shadow prices), matches the efficient frontier at
  other budgets, keeps within the limits and bounds, and its Euler shares add up to the firm market RWA.
- Wrong filters and impossible bounds are refused; the warehouse is unchanged after every call.
