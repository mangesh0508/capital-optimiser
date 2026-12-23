# 3. RWA and leverage exposure

A bank must pass two tests at the same time:

| Test | Formula | Minimum Tier 1 capital |
|---|---|---|
| Risk-based | Tier 1 / **RWA** | 8.5% (6% minimum + 2.5% buffer; RBC20, RBC30) |
| Leverage ratio | Tier 1 / **leverage exposure** | 3% (LEV20) |

RWA weights each position by its risk. Leverage exposure ignores risk and measures size.
The test that needs more capital is the **binding** one. Leverage binds when RWA is below 3 / 8.5 = 35% of leverage exposure.

## Part 1 - Credit RWA: the client may not pay
`RWA = exposure x risk weight of the client`

| Source | Exposure | Rule |
|---|---|---|
| Derivatives | EAD from SA-CCR ([02_saccr.md](02_saccr.md)) | CRE52 |
| Repo | formula below | CRE22.65 |
| Undrawn loan commitments | 40% x undrawn amount | CRE20.98 |

Risk weights depend on client type and rating (CRE20): for example 0% for an AA sovereign, 30% for an A bank, 75% for a BBB corporate, 100% for an unrated corporate.

**Repo exposure per client**, with everything under one agreement:

> `E* = max(0, lent - received + 0.4 x net risk + 0.6 x gross risk / sqrt(N) + currency gap x 8%)`

- **Lent** and **received** include both cash and securities.
- **Risk** of a security = value x haircut. Lent securities count as plus and received ones as minus for *net* risk; *gross* adds them all.
- **N** = number of securities worth at least a tenth of the largest one.
- Haircuts (CRE22.49) assume 10 days. With daily margining, repo needs 5 days, so they shrink by `sqrt(5/10)` (CRE22.57-59). Without margining we use the remaining life of the trade, so they grow. The 8% for currency gaps (CRE22.52) is scaled the same way.

*Example, CP005 (USD m):* lent 888.2 - received 882.0 = 6.2. Add 0.4 x 23.2 = 9.3, then 0.6 x 40.6 / sqrt(7) = 9.2, then 17.0 x 8% x sqrt(0.5) = 1.0. **Exposure = 25.6.**

## Part 2 - Market RWA: prices may move against us
FRTB standardised approach, delta part (MAR21). `RWA = 12.5 x capital charge`

**Step A - Sensitivity:** move one input slightly, revalue every trade, record the change (MAR21.19-21.24).

| Risk | Move | Inputs |
|---|---|---|
| Interest rates | 0.01% | 10 maturities per currency |
| Credit spread | 0.01% | 5 maturities per issuer, bonds and CDS separately |
| Equity | 1% | each stock or index |
| FX | 1% | each currency against USD |

**Step B - Weight:** multiply by Basel's stress size. Rates 1.1-1.7%, FX 15% (both divided by sqrt(2) for major currencies, MAR21.44 and 21.88), credit spreads 0.5-12%, equity 15-70%.

**Step C - Combine** (MAR21.4):
- inside a bucket: `K = sqrt(sum of rho x WS_k x WS_l)`
- across buckets: `charge = sqrt(sum of K^2 + sum of gamma x S_b x S_c)`

| | rho, inside a bucket | gamma, across buckets |
|---|---|---|
| Rates | `max(exp(-3% x gap / shorter maturity), 40%)` | 50% between currencies |
| Credit spread | 35% other issuer, 65% other maturity, 99.9% bond against CDS (indices: 80% other index) | by sector and rating, MAR21.57 Table 5 |
| Equity | 15-25% large companies, 80% indices | 15%; 45% stock against index |
| FX | one input per bucket | 60% |

**Step D - Three scenarios** (MAR21.6-7): repeat with correlations as given, higher (x 1.25, at most 100%) and lower (`max(2 x rho - 1, 75% x rho)`). The scenario with the largest total applies. Hedged books suffer when correlations are low, one-way books when they are high.

Each desk is measured alone, as the rule requires, and the firm is measured as one book. The firm needs 8,741 against 9,366 for the desks added up: **a diversification benefit of 7%**.

## Part 3 - Leverage exposure: how big are we?

| Component | What counts | Rule |
|---|---|---|
| Derivatives | SA-CCR with little credit for collateral | LEV30.13-30.25 |
| Credit protection sold | full notional, less matching protection bought | LEV30.30-30.35 |
| Bonds and equities | market value of what we own; short positions do not reduce it | LEV30.8-30.9 |
| Repo cash lent | full amount, whatever the collateral | LEV30.37(1) |
| Repo counterparty gap | `max(0, lent - received)` per client, no haircuts | LEV30.37(2) |
| Undrawn commitments | 40% of the undrawn amount | LEV30.52 |

**Matching credit protection:** protection bought offsets protection sold only on the same name, and only if it lasts at least as long. For each maturity `m`, compare everything sold for `m` or longer with everything bought for `m` or longer; the largest shortfall cannot be offset. Of $5,781m sold, $2,976m is left.

## Results (USD m)

| Desk | Credit RWA | Market RWA | Leverage exposure | Tier 1 for RWA | Tier 1 for leverage | Binding |
|---|---|---|---|---|---|---|
| Repo | 348 | 0 | 24,172 | 30 | 725 | Leverage |
| Credit | 712 | 1,160 | 6,370 | 159 | 191 | Leverage |
| Rates | 475 | 4,144 | 5,322 | 393 | 160 | RWA |
| Equity derivatives | 312 | 1,290 | 1,002 | 136 | 30 | RWA |
| FX | 157 | 2,772 | 353 | 249 | 11 | RWA |
| **Firm** | **2,005** | **8,741** | **37,219** | **913** | **1,117** | **Leverage** |

## How it was checked
| Check | Result |
|---|---|
| Sensitivities derived again with closed-form formulas | desk and firm RWA within 0.06% |
| Charge recomputed from one matrix of all inputs | identical |
| Repo, credit RWA and leverage recomputed with separate code | identical |
| Rate correlations against the published table (MAR21.46) | match |
| Every trade counted exactly once | yes |

The sensitivity check used our curves, volatilities and spreads, so it tests the formulas, not those inputs.

## Assumptions and limits
- **Market RWA is the delta part only.** Vega, curvature, the default risk charge and the residual risk add-on are left out. This understates desks with options (equity, FX, rates) and with bonds and CDS (credit).
- **CVA risk and operational risk are left out**, so total RWA is lower than a real bank's.
- The synthetic desks do not hedge. The FX desk is short $2.2bn of currency, where a real desk would hold far less, so its market RWA is high for its size.
- Bonds and equities are assumed to be funded in their own currency, so they carry no FX risk.
- Repo and loan commitments are in the banking book: credit risk only, no market risk.
- Each issuer has one spread for all maturities, so its sensitivity is placed at the maturity of the trade.
- Securities lent under repo are assumed to come from reverse repo, so they are not a second asset.
- Each repo's collateral is treated as a separate security. Daily margining is assumed where an agreement exists.
- Bank clients get the standard risk weight, not the lower one allowed for exposures up to three months.
- Optional relief not used: reducing sold protection by its losses (LEV30.31) and removing its future exposure (LEV30.35).
