# 8. The dashboard pages

React, TypeScript, Vite and Recharts, in `web/`. `python start.py` builds the pages when they are missing or out of date,
then serves them with the API on http://localhost:8000. While changing pages, run
`npm run dev` in `web/` beside the API and open http://localhost:5173.

## Page 1 - Data pipeline and quality: *can I trust the numbers?*
![Data quality page](images/page1-light.png)

All data comes from `GET /api/page1/...`. It describes today's load, so it has no filters.
| Part | What it shows | Query |
|---|---|---|
| Headline, tiles | how many checks pass; records kept; market values; how fresh the data is | `p1_checks`, `p1_kpis` |
| Data checks | eight rules, tested live against the warehouse each time the page loads | `p1_checks` |
| From records to trades | received, less duplicates and older versions, less rejected, = accepted | `p1_kpis` |
| Rejected trades | by the first rule broken; select one to see its trades | `p1_rejections`, `p1_rejected_trades` |
| Repaired, not rejected | formats fixed: day-first dates, commas, currency codes, blank ratings | `p1_repairs` |
| Days with the most flags | the six days with most flagged values | `p1_flag_days` |
| Large market moves | flags by series and year, and the share of values carried over a holiday | `p1_outliers` |
| Where the data came from | each file's source, size and SHA-256 fingerprint | `p1_sources` |

- **A check that cannot fail proves nothing.** For each of the eight, a test plants a fault in a temporary copy of the data
  and confirms that the check catches it.
- **Flagged is not wrong.** A move is flagged when it is over 8 times the series' usual daily size, measured so that a
  crisis does not inflate "usual" (median absolute deviation). It is kept either way.
- **News notes are background knowledge** typed into the page for known market shocks. They do not come from the data.
- **The errors in the trade feed were planted on purpose** by the generator, to give the cleaning something to find.

## Page 2 - Market and book: *what does the bank hold, and what has the market done?*
![Market and book page](images/page2-light.png)

Filters: date (any of the 13), desk, and which exchange rate, share or index the two market charts follow.
| Part | What it shows | Query |
|---|---|---|
| Headline, tiles | size of the book and its largest desk; 10-year yields against a year earlier; value, trades, revenue | `p2_book_history`, `p2_book`, `p2_curves` |
| What the bank holds | each product's notional, and its net value either side of zero | `p2_book` |
| Book size, month by month | notional by desk at each of the 13 dates | `p2_book_history` |
| When the trades end | notional by time left; today's book only, and the page says so on a past date | `p2_maturity` |
| Yield curves | USD, EUR and JPY on the chosen date and a year earlier, on the same axes | `p2_curves` |
| Market since 2020 | the chosen series indexed to 100, the others of its kind in grey | `p2_indexed` |
| Volatility | standard deviation of 60 trading days of log moves, times the square root of 252 | `p2_volatility` |

- **Notional is not risk.** It is the face amount that payments are worked out from. Swaps are the largest line by notional
  and worth close to nothing on balance; page 3 shows what the book could lose.
- **Repo's net value is cash.** Reverse repo is cash lent and repo is cash borrowed, so each is close to its notional.
- **The curves are not all the same kind.** The US and Japan publish par yields, the ECB zero-coupon yields. Compare each
  currency with itself a year earlier; the gap between currencies is only approximate.
- **Volatility leaves holidays out.** A carried-over value looks like a day with no move, which would make markets look
  calmer than they were. The option valuation leaves them out too.
- **It opens on USD/JPY** because ECB exchange rates may be shared. Shares and indices come from Yahoo Finance, whose
  prices may not be republished, so the online version leaves their price chart out ([09_hosting.md](09_hosting.md)).

## Page 3 - Exposure and capital: *what uses the capital, and which limit binds?*
![Exposure and capital page](images/page3-light.png)

Two filters, date (13) and desk, drive the whole page. All data comes from `GET /api/page3/...`.
| Part | What it shows | Query |
|---|---|---|
| Headline, tiles | which limit sets the Tier 1 needed; RWA, leverage exposure, EAD | `p3_kpis`, `p3_history` |
| From trade values to exposure | trades worth more than zero -> netting -> collateral -> replacement cost -> future exposure -> x1.4 | `p3_waterfall` |
| Tier 1 each limit needs | 8.5% of RWA against 3% of leverage exposure | `p3_kpis` |
| What margining saves | EAD as it is, against the same agreements with no margin | `p3_margin` |
| Where RWA comes from | desk by source: credit RWA by type, market RWA by risk class | `p3_rwa_by_desk`, `p3_market_heatmap` |
| Leverage exposure | components, with the Basel paragraph on hover | `p3_leverage` |
| Largest client exposures | top 10; select one for its agreements and trades | `p3_top_clients`, `p3_client_trades` |
| Month by month | RWA and leverage exposure by desk | `p3_history` |

- **"Desks offset each other"** is the firm's market charge minus the desks' charges added up. It is negative because some
  desks' risks cancel out. Credit RWA has no such saving: each client's charge simply adds.
- **The collateral step can add exposure.** For a margined client, replacement cost is at least the most that can go
  uncollected before margin is called (CRE52.18), so a desk with small trade values, such as Credit, can show a small plus.
- **Client detail is for today only.** Trade detail is not stored for past dates, and the page says so.

## Page 4 - Optimiser and what-if: *same capital, better mix?*
![Optimiser page](images/page4-light.png)

| Part | What it shows | Source |
|---|---|---|
| Headline | the finding in words, written from the numbers | `POST /api/optimise` |
| Controls | Tier 1 budget (80-120% of today), market risk firm-wide or desk by desk, smallest and largest size per desk | - |
| Tiles | revenue, return on Tier 1, budget, what $1 more of Tier 1 earns | `POST /api/optimise` |
| Desk sizes | today against the best mix, inside the allowed range | `POST /api/optimise` |
| Limits used | RWA and leverage at the best mix, today's book marked, what $1m more room earns | `POST /api/optimise` |
| Efficient frontier | most revenue at each budget, for the chosen desk limits | `POST /api/frontier` |
| Share of market RWA | each desk's part of the firm-wide charge (Euler); can be negative | `POST /api/optimise` |
| Month by month | best sizes at 13 dates, always at that month's capital and the default desk limits | `GET /api/page4/p4_history` |

"Firm-wide" is the diversified version in [04_optimiser.md](04_optimiser.md); "desk by desk" is the linear one.

## Rules every page follows
- **Colour means a desk.** Each desk has one colour everywhere; anything about the whole firm is drawn in black or white.
  The five colours pass the colour-blind and contrast checks in dark mode. In light mode four are below 3:1 contrast, so
  every mark also has its name and value beside it.
- **No number is typed in.** Headline and advice are built from the API's answer, and rounding happens only in `format.ts`.
- **Every chart has a table and a CSV** holding the same rows, and the same details on hover and keyboard focus.
- **Old answers never pass for new ones.** While a rerun is loading, or if the settings are impossible, the figures are
  dimmed, and the page says why. A late reply to an earlier setting is dropped.

## Checks
- `npm test`: rounding, CSV, headlines, and that page 3's RWA table adds up to the firm.
- Page 2 in a real browser: the tiles and every product's value match the API for 3 dates across all 6 desk choices.
- Page 1 in a real browser: each rejection reason lists exactly the API's trades, the flags add up to the total, and a
  forced failure changes the headline, the tile and the check's row.
- Page 3 in a real browser: headline, RWA total and client list equal the API for 3 dates x 6 desk choices.
- Page 4 in a real browser: every control's result equals a direct API call (budget, both versions, desk limits, reset);
  impossible limits, junk typing, the server being off, keyboard use, CSV download; light, dark and 375 px wide.
