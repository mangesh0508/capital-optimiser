# 1. Trade valuation

**Question:** what is each trade worth on 18 December 2026?

**Why it comes first:** the exposure rules start from today's value. CRE52.10 defines replacement cost, for a client without
margin, as the larger of (a) the current market value of the derivatives less collateral held, and (b) zero. It is
measured per *netting set*: all trades under one legal agreement, where gains and losses offset.

Basel says *what* to measure, not *how* to price. The formulas below are standard market models.

## Step A - Discount curves (`src/curves.py`)
A discount factor `df(t)` is today's value of 1 paid in `t` years.

| Currency | Published as | Treatment |
|---|---|---|
| USD, JPY | par yields | bootstrapped to zero rates |
| EUR | zero rates, continuously compounded | used directly |

**Bootstrapping.** A par bond is worth exactly 100. Knowing the earlier discount factors, solve for the next one:
`df_n = (1 - y/2 * (df_1 + ... + df_n-1)) / (1 + y/2)`.
Below six months a yield is treated as simple interest: `df = 1 / (1 + y*t)`.

## Step B - Formulas (`src/pricing.py`)
Value to the holder. `F` = forward price, `K` = strike, `T` = years left, `A` = annuity (sum of period length x df).

| Product | Value of a LONG position | Market level compared with the strike |
|---|---|---|
| Interest rate swap (pay fixed) | `1 - df(T) - K*A` | par swap rate `(1 - df(T)) / A` |
| Swaption | Bachelier (normal) model on the forward swap rate | forward swap rate |
| Government bond | coupons and principal, discounted | par yield |
| Corporate bond | the same, with a credit spread added to the discount rate | par yield + spread |
| FX forward | `(F - K) * df` , `F = spot * df_base / df_quote` | forward rate |
| FX option | Black-Scholes on the forward (Garman-Kohlhagen) | forward rate |
| Equity forward | `(F - K) * df` , `F = spot * exp(-dividend yield*T) / df` | forward price |
| Equity option | Black-Scholes on the forward | forward price |
| Cash equity | shares x price | spot |
| Credit default swap (buyer) | `(market spread - spread paid) * risky annuity` | market spread |
| Repo, reverse repo | cash plus interest so far | - |
| Undrawn loan commitment | 0 (it enters later, as off-balance sheet) | - |

SHORT is the same value with the sign reversed. Everything is converted to USD at the ECB rate of the day.

**Why a normal model for swaptions?** Euro and yen rates have been at or below zero, where the usual lognormal model fails.

## Step C - Netting (`sql/02_valuation_views.sql`)
Exposure without netting adds up every gain. With netting, gains and losses inside a netting set offset first, and
only a positive total counts: `max(sum of values, 0)`. Collateral is deducted in the next step (SA-CCR).

## How it was checked
| Check | Result |
|---|---|
| Curves reprice the published par yields | exact |
| Curve against QuantLib's own bootstrap | USD zero rates within 0.6 bp from 1 to 30 years |
| Option formula against Hull's textbook example | 4.76 and 0.81 |
| All 4,320 derivatives and bonds repriced in QuantLib | average gap under 0.4 bp of notional for every product |
| Swaps and forwards valued on their own trade date | about zero on average |

QuantLib was given the same curves, forwards and volatilities, so that comparison tests the formulas, not those inputs.
The largest gap is 7 bp, on a bond maturing on 31 August: the two libraries place month-end coupons a few days apart.
For CDS, QuantLib worked out its own default rate from the market spread.

The checks exposed real errors in two earlier CDS formulas. The first ignored defaults during a quarter, which undervalued
risky names. The second gave a small value to a CDS bought at the market spread, which must be worth zero.

## Assumptions and limits
- **Volatility is realised, not implied.** Quoted option volatilities are not freely available, so the last year's actual
  volatility is used, with no smile. This is the biggest approximation for options.
- **Government curves** stand in for swap curves, with one curve per currency for both forecasting and discounting.
- **Credit spreads and index dividend yields are assumed** (`config.yaml`). Recovery is 40%.
- Interest accrued since the last swap payment is left out of swap values. Bonds include a full next coupon.
- Yen rates below one year are held flat at the one-year level, the shortest one published.
- Options are treated as European. No credit or funding value adjustments (CVA, FVA).
