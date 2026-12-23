# 4. The optimiser: how big should each desk be?

**Question:** with the Tier 1 capital we have, which mix of desk sizes earns the most?

## The problem
| | |
|---|---|
| **Decision** | `x` = size of each desk as a multiple of today (1 = unchanged, 1.5 = half as big again) |
| **Goal** | maximise revenue = `sum of revenue x x` |
| **Limit 1** | 8.5% x RWA <= Tier 1 budget |
| **Limit 2** | 3% x leverage exposure <= Tier 1 budget |
| **Bounds** | each desk between 0.5 and 1.5: a business cannot halve or grow by half in less than a year |

The Tier 1 budget is what today's book needs ($1,117m, set by leverage). So the question is: **same capital, better mix?**
Settings are in `config.yaml` under `optimiser`.

## Version 1: linear
Scaling a desk scales its trades, so its revenue, RWA and leverage exposure scale with it. Market RWA is the sum of each desk's own charge, as the desks are measured today.
Everything is a straight line, so this is a **linear programme**, solved exactly by `scipy.optimize.linprog` (HiGHS).

## Version 2: diversified
The firm really needs less market RWA than its desks added up, because some positions offset (7% today). Version 2 uses the firm-wide charge for every mix it tries.

That charge is not a straight line, but it has a shortcut. Inside a bucket, `K^2 = ws' R ws`, and `ws` is the desks' weighted sensitivities times their sizes, `W x`. So `K^2 = x' (W' R W) x`: every bucket collapses to a 5 x 5 matrix, worked out once. The charge for any mix then takes microseconds and matches the full calculation exactly.

Solved with `scipy.optimize.minimize` (SLSQP), starting from version 1's answer.

## Shadow prices: what one more dollar of a limit is worth
Each limit's shadow price is the extra annual revenue from loosening it by $1. Version 1 gets it from the solver. Version 2 gets it by re-solving with that limit 1% looser.

Because both limits come from the same Tier 1 capital, an extra $1 of Tier 1 earns `price_RWA / 8.5% + price_leverage / 3%`.

**Desk shares of the firm charge:** the market charge doubles when every desk doubles, so each desk's share `x_d x (change in charge per unit of x_d)` adds up exactly to the total (Euler allocation). Desks that hedge others get a small or negative share.

## Results (USD m)
| Desk | Size today | Linear | Diversified | Revenue today | Revenue, diversified |
|---|---|---|---|---|---|
| Equity derivatives | 1 | 1.50 | 1.50 | 20.8 | 31.2 |
| Credit | 1 | 1.50 | 1.50 | 45.4 | 68.1 |
| FX | 1 | 1.50 | 1.50 | 8.9 | 13.3 |
| Repo | 1 | 0.91 | 0.87 | 42.4 | 36.8 |
| Rates | 1 | 0.70 | 0.87 | 15.1 | 13.2 |
| **Firm** | | | | **132.6** | **162.6** |

- **Revenue rises 23%, from $132.6m to $162.6m, with the same capital.** Return on Tier 1 rises from 11.9% to 14.6%.
- Today leverage is full but 18% of the RWA room is unused. The optimiser shrinks repo, which uses mainly leverage, and grows desks that use mainly RWA.
- Rates shrinks because it earns little on either limit. Diversification makes rates cheaper to keep, so version 2 cuts it less (0.87 against 0.70).
- At the optimum both limits are full. Shadow prices: 0.135 cents a year per $1 of RWA, 0.173 cents per $1 of leverage exposure. **An extra $1 of Tier 1 earns 7.4 cents a year**, half the average 14.6%: the best uses are already taken.

The efficient frontier (report `efficient_frontier`) shows the most revenue for Tier 1 budgets from 80% to 120% of today.

## How it was checked
| Check | Result |
|---|---|
| Two-desk example solved by hand | same answer and shadow prices |
| Firm charge from 5 x 5 matrices, against the full calculation | identical, for the firm, each desk, and random mixes |
| Random search, 120,000 mixes | none beats either answer |
| Version 2 from 8 random starting points | always the same answer |
| Shadow prices: solver against re-solving | identical |
| Revenue per extra $1 of Tier 1: shadow prices against the frontier | both 7.4 cents |
| **Chosen book repriced exactly** (SA-CCR, repo, leverage rerun with trades scaled, agreement terms unchanged) | RWA 99.8% of the limit, leverage 99.9% |

## Assumptions and limits
- **Exposure grows in line with size.** Exactly true for market risk, commitments and most of leverage. For derivatives and repo it is approximate, because margin thresholds and initial margin stay fixed: halving a desk cuts its derivative RWA by up to 7% less than half. At the chosen sizes the effect is small, as the exact repricing shows.
- **Revenue grows in line with size.** In reality margins usually fall as a desk pushes for more business.
- **Only two limits.** Real banks also manage funding (NSFR), liquidity (LCR), concentration, and the G-SIB surcharge. Market RWA still covers delta risk only ([03_rwa_and_leverage.md](03_rwa_and_leverage.md)).
- **The FX desk is unhedged** in the synthetic data. It grows here only because RWA has spare room and FX uses almost no leverage.
- Desk bounds and the Tier 1 budget are management choices, not Basel rules.
