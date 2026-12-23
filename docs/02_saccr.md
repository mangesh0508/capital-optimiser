# 2. SA-CCR: derivative exposure

**Question:** if a client defaults, how much could we lose on our derivatives with them?

SA-CCR (Standardised Approach for Counterparty Credit Risk) is the Basel answer. It is calculated per netting set:

> **EAD = 1.4 x (RC + PFE)**
> RC = replacement cost, what we would lose today. PFE = potential future exposure, how much that could grow
> before the position is closed. 1.4 ("alpha") is a safety margin set by Basel.

## Part 1 - Replacement cost
`V` = net value of the trades. `C` = collateral held. `NICA` = independent collateral (initial margin) held.

| | Formula | Rule |
|---|---|---|
| No margin agreement | `max(V - C, 0)` | CRE52.10 |
| Margin agreement | `max(V - C, TH + MTA - NICA, 0)` | CRE52.18 |

`TH + MTA - NICA` (threshold + minimum transfer amount - independent collateral) is the largest loss that could build up without triggering a margin call.
Small netting sets with large thresholds would look worse with margining than without, so Basel caps EAD at the unmargined figure (CRE52.2). This applies to 45 of our 124 margined sets.

## Part 2 - Potential future exposure
`PFE = multiplier x add-on`

### Step A - Effective notional of each trade: `D = d x delta x MF` (CRE52.30)

**Adjusted notional `d`: how big is the trade?**

| Asset class | Formula | Rule |
|---|---|---|
| Rates, credit | notional x supervisory duration `(exp(-0.05 S) - exp(-0.05 E)) / 0.05` | CRE52.34 |
| FX | foreign currency leg in USD (the larger leg if neither is USD) | CRE52.35 |
| Equity | shares x current price | CRE52.36 |

`S` and `E` are the start and end of the period the contract refers to. Our swaptions are physically settled, so they run until the underlying swap ends (CRE52.31-32).

**Delta: which direction, and how much does it react?** (CRE52.39-40)
+1 for long, -1 for short. For options, `d1 = ln(P/K) / (vol x sqrt(T)) + 0.5 x vol x sqrt(T)`:

| | Bought | Sold |
|---|---|---|
| Call | `+N(d1)` | `-N(d1)` |
| Put | `-N(-d1)` | `+N(-d1)` |

The volatility here is fixed by Basel (table below), not our own. If rates in a currency are zero or negative, all prices and strikes in it are shifted up equally (CRE52.40 FAQ2).

**Maturity factor `MF`: how long are we exposed?**

| | Formula | Rule |
|---|---|---|
| No margin | `sqrt(min(M, 1 year))`, M at least 10 business days | CRE52.48 |
| Margin | `1.5 x sqrt(MPOR / 250)`; daily margining: MPOR = 10 days, so MF = 0.30 | CRE52.50-52 |

This is why margining matters: it assumes positions are closed in about two weeks, not a year.

### Step B - Combine trades, letting opposite positions offset

| Asset class | Trades that offset fully | Partial offset | Rule |
|---|---|---|---|
| Rates | same currency and maturity bucket (<1y, 1-5y, >5y) | between buckets: 70% neighbours, 30% ends | CRE52.57 |
| FX | same currency pair | none | CRE52.59 |
| Credit, equity | same issuer or index | between names, through correlation | CRE52.61, 52.66 |

- Rates: `0.5% x sqrt(D1^2 + D2^2 + D3^2 + 1.4 D1 D2 + 1.4 D2 D3 + 0.6 D1 D3)` per currency
- FX: `4% x |sum of D|` per pair
- Credit and equity: `sqrt( (sum of rho x A)^2 + sum of (1 - rho^2) x A^2 )`, where `A = factor x sum of D` per name
- Asset classes are simply added, with no offset between them (CRE52.25)

### Step C - Multiplier (CRE52.23)
`min(1, 5% + 95% x exp( (V - C) / (1.9 x add-on) ))`
It falls below 1 when we hold spare collateral or the trades are losing money. It never falls below 5%.

### Supervisory parameters (CRE52.72)
| | Factor | Correlation | Option volatility |
|---|---|---|---|
| Rates | 0.5% | - | 50% |
| FX | 4% | - | 15% |
| Credit single name: AAA-AA / A / BBB / BB / B / CCC | 0.38 / 0.42 / 0.54 / 1.06 / 1.6 / 6% | 50% | 100% |
| Credit index: investment / speculative grade | 0.38 / 1.06% | 80% | 80% |
| Equity single name / index | 32 / 20% | 50 / 80% | 120 / 75% |

## The leverage ratio version (LEV30.13-30.25)
Same formula, with stricter treatment of collateral:

| | Risk-based capital | Leverage ratio |
|---|---|---|
| Variation margin | reduces RC | reduces RC, only if cash and other conditions are met |
| Initial margin received | reduces RC | ignored |
| Multiplier | 5% to 100% | always 100% |
| Threshold term in RC, unmargined cap | yes | no |

The reason: the leverage ratio is meant to be a simple backstop, so it gives little credit for collateral.

## Example from the book: CP003, Rates desk, no margin agreement
Net value of 31 trades: $45.91m, so RC = 45.91. Add-on = 19.28. The value is positive, so the multiplier is 1.
**EAD = 1.4 x (45.91 + 19.28) = $91.27m**

## How it was checked
| Check | Result |
|---|---|
| Basel's five worked examples (CRE99, BCBS 279) | 569, 381, 5,406, 936 and 1,879: all match, including intermediate steps |
| All 200 netting sets recomputed with separate code | identical |
| Doubling an unmargined netting set doubles its EAD | holds |

## Assumptions and limits
- One netting set per client and desk. Real agreements usually cover all desks, which would offset more.
- All margin agreements are daily, two-way and use the same threshold and minimum transfer amount for both sides.
- Variation margin is cash and answers the **previous day's** value, so new gains today are not yet covered. We assume it meets the leverage ratio conditions (LEV30.24).
- Initial margin is cash received from the client. Any we post is held in a segregated account, so it does not count.
- No central clearing. In practice most standard swaps are cleared, with lower risk weights.
- The extra leverage charge for credit protection sold (LEV30.30-30.35) is in [03_rwa_and_leverage.md](03_rwa_and_leverage.md).
