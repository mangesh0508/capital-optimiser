# Capital and leverage optimiser

A bank has a fixed amount of capital and two limits on how it may use it. **How big should each trading desk be to earn the most?**

This project answers that end to end: public market data and a simulated bank go in, the Basel rules for exposure, RWA and
leverage are applied trade by trade, and an optimiser picks the best mix of desks. Four dashboard pages show every step.

**Result: with the same $1,117m of Tier 1 capital, the best mix earns $162.6m a year instead of $132.6m, 23% more.**

**[Open the live dashboard](https://capital-optimiser.onrender.com)** (free hosting: if nobody has used it recently, the first page takes about a minute)

> The bank, its trades, clients and revenues are **simulated**. Market data and Basel parameters are real and public.

![Best desk sizes and limits used](docs/images/desk_sizes.png)

**Built with:** Python (NumPy, SciPy, pandas), SQL, DuckDB, FastAPI, React and TypeScript.

**On this page:** [The problem](#the-problem-in-plain-words) · [Findings](#what-it-finds) · [Dashboard](#the-dashboard-page-by-page) · [Run it](#run-it) · [Checks](#how-the-numbers-are-checked) · [How it works](#how-it-works)

## The problem in plain words
Every trade uses up some of a bank's capital. Regulators measure that in two ways, and the bank must satisfy both:

| Limit | What it counts | Example |
|---|---|---|
| **Risk-weighted assets (RWA)** | exposure, adjusted for how risky it is | a loan to a weak company counts for more than one to a strong company |
| **Leverage exposure** | exposure at close to full size, whatever the risk | lending $1bn against safe collateral still counts as $1bn |

A desk can look cheap on one limit and expensive on the other. So the question is not "which desk earns the most?" but **"which mix of desks earns the most for the capital it uses?"**

The project answers it in four steps:
1. **Value** 5,000 trades (swaps, options, bonds, credit default swaps and repo) with real market data.
2. **Measure exposure:** what each client could owe if it defaulted, using Basel's SA-CCR formula.
3. **Turn exposure into RWA and leverage exposure** for each desk.
4. **Optimise:** find the desk sizes, between half and one and a half times today's, that earn the most without breaking either limit.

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

## The dashboard, page by page
It is a web app: every chart has a table view and a CSV download, and there is a dark mode ([pictures](docs/images)).

### 1. Data quality: can the numbers be trusted?
![Data checks](docs/images/data_checks.png)

The bank's trade file has planted errors, as a real one would have. This page accounts for every record: of 5,220 received, 5,000 were accepted, 140 were duplicates or older versions, and 80 were rejected with a reason. Eight checks run each time the page loads. [See the whole page](docs/images/page1-light.png).

### 2. Market and book: what does the bank hold?
![What the bank holds](docs/images/book.png)

Notional is the face amount of a trade; net value is what it is worth today. Swaps show why the difference matters: $57.8bn of notional is worth only −$91.2m.

![Yield curves](docs/images/yield_curves.png)

Real government yield curves for three currencies, against a year earlier. They are used to price the trades. [See the whole page](docs/images/page2-light.png).

### 3. Exposure and capital: what does each desk use?
![From trade values to exposure](docs/images/exposure.png)

**Read the left chart from top to bottom.** Trades in the bank's favour are worth $2.9bn. Netting (offsetting a client's gains and losses) and collateral cut that to $577m. SA-CCR then adds what could build up later, and multiplies by 1.4, to reach $1.9bn. On the right, leverage needs more Tier 1 capital than RWA, so leverage sets the amount.

![Where RWA comes from](docs/images/rwa.png)

RWA by desk and by type of risk. Interest rates on the Rates desk are the largest single source. The firm needs $625m less RWA than its desks added up, because some of their risks cancel out.

![Leverage exposure and largest clients](docs/images/leverage_clients.png)

Repo cash lent is by far the largest part of leverage exposure, although the repo desk has the smallest RWA. Selecting a client shows its trades. [See the whole page](docs/images/page3-light.png).

### 4. Optimiser: what should change?
The picture at the top of this README is this page. Hollow dots are today's desk sizes, coloured dots the best ones. Moving the Tier 1 slider or a desk's limits runs the optimiser again.

![Efficient frontier](docs/images/frontier.png)

The line is the most the bank could earn at each capital budget. Today's book, the hollow dot, is $30m a year below it. [See the whole page](docs/images/page4-light.png).

## How the numbers are checked
| Check | Result |
|---|---|
| SA-CCR engine against Basel's five published examples | all match |
| SA-CCR, credit RWA and leverage recomputed with separately written code | identical |
| Market RWA recomputed with closed-form sensitivities | within 0.07% |
| 120,000 random desk mixes against the optimiser's answer | none is better |
| Dashboard queries against the SQL reports or the stored data | equal, tested for each page |
| Eight live data checks, each with a planted fault to prove it can fail | all caught |
| Automated tests | 118 Python, 20 web |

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
| Online version | `src/publish.py`, `render.yaml` | A small data file without share prices, and the settings to host it; see [docs/09_hosting.md](docs/09_hosting.md) |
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
| Equity prices | Yahoo Finance (unofficial interface, personal use; raw prices are not committed or shown online) |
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
