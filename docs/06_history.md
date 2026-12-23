# 6. The 12-month history

Run after the other two steps: `python run_history.py` (about 50 seconds).

## Why it is needed
The bank file holds only the trades alive on 18 Dec 2026. Replaying a past date with those alone would
show a book that grows over time, because the trades that have matured since are missing
(survivorship). So the past needs the trades that were alive then and are gone now.

## 1. The trade archive (`data/raw/bank/trade_archive.csv`, table `trade_archive`)
- **What:** 13,535 trades that are not in today's book but were in some month-end book since 31 Dec 2025:
  trades that have matured, plus positions older than the 5 years the book shows.
- **Same builder as today's trades** (`make_trade` in `src/generate.py`): strikes and fixed rates come
  from the real market on each trade date.
- **Separate random stream** (seed + 2). Today's `trades.csv` is byte for byte unchanged, so every
  earlier result is unchanged too.
- **How many: a steady state.** The generator shows each trade until 95% of its life has passed, for at most
  5 years (`max_age`). If a desk books `r` trades a year of one tenor, the book holds `r × max_age` of them.
  Today's count gives `r = count / max_age`, and trade dates are drawn at that rate (a Poisson count).
  Short repos dominate the archive because they turn over many times a year.
- **Cleaning:** the same type repairs and checks as the main feed, except the "already matured" rule.
  All 13,535 pass.

## 2. The book on any date (SQL macro `book_on(d)` in `sql/01_clean_bank.sql`)
Today's trades booked by `d`, plus archive trades booked by `d`, not matured by `d`, and still within the
same 95% / 5-year window. On 18 Dec 2026 it returns exactly today's 5,000 trades.

## 3. Credit spreads by month (`credit_spread_history`) - ASSUMED
There is no free public source of single-name spreads. Each issuer's spread is today's spread times
`exp(market + rating + own)`, three random walks run backwards from today (8%, 5% and 4% a month), so the
series ends exactly at today's spreads. Rates, FX, equity and volatility are the real public history.

## 4. The replay (`src/history.py`)
For each of 13 dates (the last business day of each month from Dec 2025 to Nov 2026, then 18 Dec 2026):
1. copy the warehouse to `data/history/<date>/`;
2. in the copy, set the valuation date, replace `trades` with `book_on(date)` and `credit_spreads` with that month's;
3. run steps 5 to 9 (valuation, SA-CCR, market risk, credit RWA and leverage, optimiser) in a separate process,
   pointed at the copy through `CAPOPT_WAREHOUSE` and `CAPOPT_AS_OF`. **No calculation code changes.**
4. save the results as Parquet; the main warehouse gets `history_*` tables with an `as_of` column.

Six dates run at a time. Tables: `history_book`, `history_desk_resources`, `history_market_rwa`,
`history_saccr_netting_sets`, `history_credit_rwa`, `history_leverage_exposure`, `history_optimiser_desks`,
`history_optimiser_limits`, `history_optimiser_frontier`.

## 5. Checks
| Check | Result |
|---|---|
| Today's bank files after adding the archive | byte for byte identical |
| Replay of 18 Dec 2026 against today's tables (8 tables, to the cent) | 0 differences |
| Each trade at most once per date; none matured or not yet booked | true on all 13 dates |
| Book size | 4,865 to 5,028 trades, no drift |
| Desk totals against their parts (credit RWA, leverage, market RWA, revenue) | gap $0 every month |
| Independent SA-CCR code on 31 Dec 2025 and 30 Jun 2026 | identical to the cent |
| Independent repo, loan, derivative RWA and leverage code on 30 Jun 2026 | identical |
| Independent FRTB sensitivities and RWA on 30 Jun 2026 | within 0.07% |
| Tests | `tests/test_history.py` (8) |

**Negative rates:** in Dec 2025 and Jun 2026 some EUR and JPY swaption strikes are below zero. The engine
already shifts such a currency's prices and strikes up alike (CRE52.40 FAQ 2); the independent check needed
the same shift added, and then agreed exactly.

## 6. What the history shows (report `history_firm`)
- **Leverage binds in every month.** It is not a one-day accident of 18 December.
- **The optimiser would have raised revenue 23-26% in every month**, so the size of the gain is stable over time.
- **The advice for Rates is not stable.** FX, equity derivatives and credit always grow to the 1.5x limit and repo always
  shrinks (0.72x to 0.87x), but the best size for Rates moves between 0.81x and 1.50x. One month is not enough to resize it.
- **FX RWA swings between $1.0bn and $2.9bn.** The synthetic FX desk is unhedged, so its market charge
  follows the spot rate. This supports adding FX hedges before trusting the FX answer.
- Repo leverage moves between $18.6bn and $24.2bn as short repos roll over.

## Simplifications
- Counterparties, ratings and netting-set terms are held at today's values in every month.
- Revenue rates (bps) per trade are fixed at booking; desk revenue moves only with the book.
- Spreads are assumed (above); everything else in the market is real.
