"""STEP 6 - SA-CCR: the Basel standard measure of derivative exposure. Rules: docs/02_saccr.md.

    EAD = 1.4 x (replacement cost + potential future exposure)

The functions take a table with one row per trade and do not know where it came from, so Basel's
own worked examples and our bank run through exactly the same code.

Trade columns: netting_set_id, asset_class, subclass, hedging_set, entity, notional (USD), sign,
option_type, price, strike, expiry, start, end, maturity (years), value (USD)
Netting set columns: is_margined, mpor_days, threshold, mta, nica, variation_margin (USD, + = received)
"""
import numpy as np
import pandas as pd
from scipy.stats import norm

from common import REFERENCE

ALPHA, FLOOR, BUSINESS_DAYS = 1.4, 0.05, 250
MIN_MATURITY = 10 / BUSINESS_DAYS
RATE_FLOOR = 0.001      # lowest shifted rate when rates are zero or negative (CRE52.40 FAQ2)


def parameters():
    p = pd.read_csv(REFERENCE / "saccr_parameters.csv").drop(columns="source")
    p[["asset_class", "kind"]] = p["asset_class"].str.split("_", expand=True)   # CREDIT_SINGLE -> CREDIT, SINGLE
    p.loc[p["asset_class"] == "EQUITY", "subclass"] = p["kind"]                 # equities: SINGLE or INDEX
    return p.drop(columns="kind")


# ---------- one trade ----------
def supervisory_duration(start, end):
    """CRE52.34: longer contracts are more sensitive, with a 5% discount rate. At least ten business days."""
    return np.maximum((np.exp(-0.05 * start) - np.exp(-0.05 * end)) / 0.05, MIN_MATURITY)


def supervisory_delta(t):
    """CRE52.39-40: +1 long or -1 short; options are scaled by how likely they are to be exercised."""
    price, strike = t["price"].astype(float).copy(), t["strike"].astype(float).copy()
    option = t["option_type"].notna()
    ir = option & (t["asset_class"] == "IR")
    # FAQ2: if any rate in a currency is not positive, shift all options in that currency by the same amount
    lowest = np.minimum(price, strike)[ir].groupby(t.loc[ir, "hedging_set"]).transform("min")
    shift = (RATE_FLOOR - lowest).where(lowest <= 0, 0.0)
    price.loc[ir], strike.loc[ir] = price[ir] + shift, strike[ir] + shift
    s = t["option_volatility"] * np.sqrt(t["expiry"].astype(float))
    with np.errstate(divide="ignore", invalid="ignore"):
        d1 = np.log(price / strike) / s + s / 2
    call = norm.cdf(d1)
    delta = np.where(t["option_type"] == "CALL", call, -norm.cdf(-d1))      # bought put loses when prices rise
    return t["sign"] * np.where(option, delta, 1.0)


def effective_notional(t, margined, mpor_days):
    """CRE52.30: D = adjusted notional x delta x maturity factor. Returns D with and without margining."""
    duration = np.where(t["asset_class"].isin(["IR", "CREDIT"]), supervisory_duration(t["start"], t["end"]), 1.0)
    adjusted = t["notional"] * duration
    delta = supervisory_delta(t)
    mf_unmargined = np.sqrt(np.clip(t["maturity"].astype(float), MIN_MATURITY, 1))          # CRE52.48
    mf_margined = 1.5 * np.sqrt(mpor_days / BUSINESS_DAYS)                                  # CRE52.52
    return pd.DataFrame({"adjusted_notional": adjusted, "delta": delta, "mf_unmargined": mf_unmargined,
                         "maturity_factor": np.where(margined, mf_margined, mf_unmargined)}, index=t.index)


# ---------- one netting set ----------
def add_ons(t, d):
    """Turn effective notionals `d` into add-ons: one row per netting set, one column per asset class."""
    t = t.assign(d=d)
    out = []

    ir = t[t["asset_class"] == "IR"]                                                        # CRE52.57
    if len(ir):
        bucket = np.where(ir["end"] < 1, 1, np.where(ir["end"] <= 5, 2, 3))
        b = ir.assign(bucket=bucket).pivot_table(index=["netting_set_id", "hedging_set"], columns="bucket",
                                                 values="d", aggfunc="sum").reindex(columns=[1, 2, 3]).fillna(0)
        en = np.sqrt(b[1]**2 + b[2]**2 + b[3]**2 + 1.4 * b[1] * b[2] + 1.4 * b[2] * b[3] + 0.6 * b[1] * b[3])
        out.append((en * ir["supervisory_factor"].iloc[0]).groupby("netting_set_id").sum().rename("addon_ir"))

    fx = t[t["asset_class"] == "FX"]                                                        # CRE52.59
    if len(fx):
        en = fx.groupby(["netting_set_id", "hedging_set"])["d"].sum().abs()
        out.append((en * fx["supervisory_factor"].iloc[0]).groupby("netting_set_id").sum().rename("addon_fx"))

    for asset_class in ("CREDIT", "EQUITY", "COMMODITY"):                                   # CRE52.61, 66, 70
        g = t[t["asset_class"] == asset_class]
        if len(g):
            keys = ["netting_set_id", "hedging_set", "entity"]
            e = g.groupby(keys).agg(d=("d", "sum"), sf=("supervisory_factor", "first"), rho=("correlation", "first"))
            a = e["d"] * e["sf"]
            parts = pd.DataFrame({"systematic": e["rho"] * a, "specific": (1 - e["rho"]**2) * a**2})
            parts = parts.groupby(["netting_set_id", "hedging_set"]).sum()
            hs = np.sqrt(parts["systematic"]**2 + parts["specific"])
            out.append(hs.groupby("netting_set_id").sum().rename(f"addon_{asset_class.lower()}"))
    res = pd.concat(out, axis=1).fillna(0.0)
    res["addon"] = res.sum(axis=1)                                # no offsetting between asset classes, CRE52.25
    return res


def multiplier(v, c, addon):
    """CRE52.23: below 1 when we hold spare collateral or the trades are losing money. Never below 5%."""
    with np.errstate(divide="ignore", invalid="ignore"):
        m = FLOOR + (1 - FLOOR) * np.exp(np.minimum((v - c) / (2 * (1 - FLOOR) * addon), 0))
    return np.where(v - c >= 0, 1.0, np.where(addon > 0, np.minimum(m, 1), 1.0))


def saccr(trades, netting_sets):
    """Return (trade detail, netting set results), for risk-based capital and for the leverage ratio."""
    t = trades.merge(parameters(), on=["asset_class", "subclass"], how="left", validate="many_to_one")
    if t["supervisory_factor"].isna().any():
        raise ValueError("no supervisory factor for " + str(t.loc[t["supervisory_factor"].isna(), "subclass"].unique()))
    ns = netting_sets.set_index("netting_set_id")
    own = ns.loc[t["netting_set_id"]].reset_index(drop=True)
    t = pd.concat([t, effective_notional(t, own["is_margined"], own["mpor_days"])], axis=1)
    base = t["adjusted_notional"] * t["delta"]
    t["effective_notional"] = base * t["maturity_factor"]

    r = ns.join(t.groupby("netting_set_id").agg(trades=("value", "size"), value=("value", "sum")), how="inner")
    r = r.join(add_ons(t, t["effective_notional"]))
    r["addon_unmargined"] = add_ons(t, base * t["mf_unmargined"])["addon"]
    v, nica, vm = r["value"], r["nica"], r["variation_margin"]

    # Unmargined basis: only independent collateral counts (CRE52.10)
    rc_u = np.maximum(v - nica, 0)
    mult_u = multiplier(v, nica, r["addon_unmargined"])
    ead_u = ALPHA * (rc_u + mult_u * r["addon_unmargined"])
    # Margined basis: the worst gap that would still not trigger a margin call (CRE52.18)
    c = nica + vm
    rc_m = np.maximum.reduce([v - c, r["threshold"] + r["mta"] - nica, np.zeros(len(r))])
    mult_m = multiplier(v, c, r["addon"])
    ead_m = ALPHA * (rc_m + mult_m * r["addon"])

    # A margined set can never count for more than the same set without margining (cap, CRE52.2).
    # The parts below follow whichever basis was used, so EAD = 1.4 x (RC + PFE) always holds.
    use_margined = r["is_margined"].astype(bool) & (ead_m <= ead_u)
    r["basis"] = np.where(use_margined, "margined", np.where(r["is_margined"], "margined, capped", "unmargined"))
    r["replacement_cost"] = np.where(use_margined, rc_m, rc_u)
    r["multiplier"] = np.where(use_margined, mult_m, mult_u)
    r["pfe"] = r["multiplier"] * np.where(use_margined, r["addon"], r["addon_unmargined"])
    r["ead"] = ALPHA * (r["replacement_cost"] + r["pfe"])
    r["ead_unmargined"] = ead_u

    # Leverage ratio: only cash variation margin reduces RC, and the multiplier is 1 (LEV30.16, 30.22, 30.25)
    r["leverage_rc"] = np.maximum(v - vm, 0)
    r["leverage_exposure"] = ALPHA * (r["leverage_rc"] + r["addon"])
    return t, r.reset_index()
