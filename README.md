# Capital and leverage optimiser

A bank has a fixed amount of capital and two limits on how it may use it. **How big should each trading desk be to earn the most?**

This project answers that end to end: public market data and a simulated bank go in, the Basel rules for exposure, RWA and
leverage are applied trade by trade, and an optimiser picks the best mix of desks. Four dashboard pages show every step.

**Result: with the same $1,117m of Tier 1 capital, the best mix earns $162.6m a year instead of $132.6m, 23% more.**

> The bank, its trades, clients and revenues are **simulated**. Market data and Basel parameters are real and public.

[![Optimiser page](docs/images/top4.png)](docs/images/page4-light.png)

| Data quality | Market and book | Exposure and capital |
|---|---|---|
| [![Data quality page](docs/images/top1.png)](docs/images/page1-light.png) | [![Market and book page](docs/images/top2.png)](docs/images/page2-light.png) | [![Exposure and capital page](docs/images/top3.png)](docs/images/page3-light.png) |

Select a picture to see the whole page. Dark versions are in [docs/images](docs/images).

## Run it
You need [Python](https://www.python.org) 3.12 or later, [Node.js](https://nodejs.org) 22.12 or later, and an internet connection
for the first run:
```
git clone https://github.com/mangesh0508/capital-optimiser.git
cd capital-optimiser
python start.py
```
`start.py` installs the packages inside the project folder, downloads the market data, runs every calculation, builds the pages and opens
http://localhost:8000. The first run takes about 5 minutes; after that it starts in seconds. Press Ctrl+C to stop.

| To | Use |
|---|---|
| apply a change to `config.yaml` | `python start.py --rebuild` |
| download the market data again | `python start.py --refresh` |
| use another port | `python start.py --port 8001` |
| run the tests | `.venv\Scripts\python -m pytest` and `npm --prefix web test` |
| see a report as text | `.venv\Scripts\python src/query.py optimal_allocation` |
| try the API | http://localhost:8000/docs |

On macOS or Linux, use `.venv/bin/python`. Built and tested on Windows 11 with Python 3.14 and Node 26.

## What it finds
- **Leverage, not RWA, sets the capital this bank needs:** $1,117m of Tier 1 against $913m, and it does so at all 13 dates tested.
- **Repo looks almost free on one limit and expensive on the other.** It is 3% of the desks' RWA but 65% of leverage exposure.
- **The best mix** grows FX, equity derivatives and credit, and shrinks rates and repo. Both limits are then full.
- **One more dollar of Tier 1 would earn 7.4 cents a year,** about half the 14.6% average return, because the best uses are already taken.
- **The gain holds up over time, the advice for rates does not.** The gain is 23% to 26% at every date, but the best size for
  rates moves between 0.81 and 1.50 times its size on the day.

## How the numbers are checked
| Check | Result |
|---|---|
| SA-CCR engine against Basel's five published examples | all match |
| SA-CCR, credit RWA and leverage recomputed with separately written code | identical |
| Market RWA recomputed with closed-form sensitivities | within 0.07% |
| 120,000 random desk mixes against the optimiser's answer | none is better |
| Dashboard queries against the SQL reports or the stored data | equal, tested for each page |
| Eight live data checks, each with a planted fault to prove it can fail | all caught |
| Automated tests | 116 Python, 20 web |

## What it leaves out
- **Revenues are assumed** and grow in line with desk size. Real margins usually shrink as a desk pushes for more business.
- **Market RWA is the FRTB delta charge only:** no vega, curvature or default risk. CVA and operational risk are also left out.
- **The desks do not hedge.** This matters most for FX, whose RWA is overstated.
- **Only two limits.** Real banks also manage funding, liquidity and concentration.

## How it works
```
public websites --> data/raw (unchanged) --> data/clean (tidy parquet) --+
synthetic bank  --> data/raw/bank (messy text) ------- SQL cleaning -----+--> data/warehouse.duckdb --> reports
Basel tables    --> data/reference (with paragraph numbers) -------------+
```

| Step | Code | What it does |
|---|---|---|
| Extract | `src/extract.py` | Downloads 24 public files; `data/raw/manifest.csv` logs address, time and fingerprint |
| Clean market data | `src/clean_market.py` | One layout, decimal units, weekday calendar, short gaps filled, large moves flagged |
| Generate bank | `src/generate.py` | 50 counterparties and 5,000 trades struck off the real market on their trade date, plus planted faults |
| Clean bank data | `sql/01_clean_bank.sql` | Repairs formats, keeps latest versions, rejects bad trades with a reason |
| Value trades | `src/curves.py`, `src/pricing.py`, `src/valuation.py` | Prices every trade; rules in [docs/01_valuation.md](docs/01_valuation.md) |
| SA-CCR exposure | `src/saccr.py`, `src/exposure.py` | Exposure per netting set, matching Basel's worked examples; rules in [docs/02_saccr.md](docs/02_saccr.md) |
| Market RWA | `src/market_risk.py` | FRTB delta charge from revalued sensitivities; rules in [docs/03_rwa_and_leverage.md](docs/03_rwa_and_leverage.md) |
| Credit RWA, leverage | `sql/03_credit_and_leverage.sql` | Repo, loans, credit protection sold, and the resources each desk uses |
| Optimiser | `src/optimiser.py` | Desk sizes that earn the most within RWA and leverage limits, with shadow prices; rules in [docs/04_optimiser.md](docs/04_optimiser.md) |
| History | `src/history.py`, `run_history.py` | Replays every step at 13 dates with matured trades included; rules in [docs/06_history.md](docs/06_history.md) |
| Dashboard API | `api/`, `sql/dashboards/`, `run_api.py` | One read-only endpoint per chart and a live what-if optimiser; see [docs/07_api.md](docs/07_api.md) |
| Start | `start.py` | Does whatever is missing from the steps above, then serves the dashboard |
| Dashboard | `web/` | React and TypeScript pages; see [docs/08_web_app.md](docs/08_web_app.md) |
| Query | `src/query.py`, `sql/reports/` | Ready-made reports or any SQL |

## Sources
| Data | Source |
|---|---|
| USD par yields | US Treasury |
| EUR AAA government zero curve, FX rates | European Central Bank |
| JPY government par yields | Japan Ministry of Finance |
| SOFR | Federal Reserve Bank of New York |
| Equity prices | Yahoo Finance (unofficial interface, personal use; raw prices are not committed) |
| Regulatory parameters | Basel Framework, bis.org: CRE20, CRE22, CRE52, CRE99, LEV20, LEV30, MAR21, RBC20, RBC30 |

## Main tables
| Table | One row is |
|---|---|
| `trades` / `rejected_trades` | an accepted trade / a refused trade with `reject_reason` |
| `v_positions` | a trade with USD notional, revenue, remaining life and counterparty details |
| `counterparties`, `netting_sets` | a client; a client-desk legal agreement with its margin terms |
| `valuations` | today's value of a trade, with the market level and volatility used |
| `saccr_netting_sets`, `saccr_trades` | exposure of a netting set, with every component; each trade's delta and effective notional |
| `sensitivities`, `market_rwa` | the effect of one input on one trade; the charge per desk, risk and scenario |
| `credit_rwa`, `repo_exposure`, `leverage_exposure` | an exposure with its risk weight; a repo client; a leverage component per desk |
| `desk_resources` | a desk, with revenue, RWA, leverage exposure and the capital each needs |
| `optimiser_desks`, `optimiser_limits`, `optimiser_frontier` | a desk's optimal size; a limit with its shadow price; the best revenue for one capital budget |
| `rates`, `sofr`, `fx`, `equity` | one series on one day, with `is_filled` and `is_outlier` |
| `ref_*` | a Basel parameter with its source paragraph |

## Assumptions
- Everything about the bank in `config.yaml` (sizes, revenue margins) and the credit spreads in `generate.py` is assumed.
- Government curves stand in for swap curves. USD and JPY are par yields and EUR is a zero curve, so they must be converted before pricing.
- Each netting set belongs to one desk, so desks can be scaled independently.
- `LONG` gains when the main risk factor rises; for options and bonds it means we own them. For a CDS that means the credit spread, so LONG is the protection buyer.
- Outliers are flagged, not removed: most are real events such as March 2020.
