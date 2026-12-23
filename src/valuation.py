"""STEP 5 - VALUE EVERY TRADE on the valuation date. See docs/01_valuation.md for the rules."""
import duckdb
import pandas as pd

import pricing
from common import ROOT, WAREHOUSE, load_config
from curves import Market

DERIVATIVES = {"IRS", "SWAPTION", "FX_FORWARD", "FX_OPTION", "EQ_FORWARD", "EQ_OPTION", "CDS_SINGLE", "CDS_INDEX"}


def value_trade(t, mkt, date, spreads):
    """Return (value in local currency, currency, market level to compare with the strike, volatility)."""
    date, p, ccy = pd.Timestamp(date), t.product, t.currency
    years = (t.maturity_date - date).days / 365.25 if pd.notna(t.maturity_date) else None
    sign = 1 if t.direction == "LONG" else -1
    n, k = sign * t.notional, t.strike
    call, curve = t.option_type == "CALL", mkt.curve(ccy, date)

    if p == "IRS":
        return n * pricing.swap(curve, k, years), ccy, curve.swap_rate(years), None
    if p == "SWAPTION":
        end = (t.underlying_end_date - date).days / 365.25
        vol = mkt.vol(float(round(end - years)), date, ccy)
        return n * pricing.swaption(curve, k, vol, years, end, call), ccy, curve.swap_rate(end, years), vol
    if p == "GOVT_BOND":
        s = spreads.get(t.underlying, 0.0)                 # government bonds trade on the curve itself
        return n * pricing.bond(curve, k, years, s), ccy, curve.swap_rate(years), None
    if p == "CORP_BOND":
        s = spreads[t.underlying]
        return n * pricing.bond(curve, k, years, s), ccy, curve.swap_rate(years) + s, None
    if p in ("CDS_SINGLE", "CDS_INDEX"):
        s = spreads[t.underlying]
        return n * pricing.cds(curve, k, s, years), ccy, s, None
    if p in ("FX_FORWARD", "FX_OPTION"):                   # notional in base currency, value in quote currency
        quote, f = t.underlying[3:], mkt.forward(t.underlying, date, years)
        df = mkt.curve(quote, date).df(years)
        if p == "FX_FORWARD":
            return n * (f - k) * df, quote, f, None
        vol = mkt.vol(t.underlying, date)
        return n * pricing.black(f, k, vol, years, df, call), quote, f, vol
    if p in ("EQ_FORWARD", "EQ_OPTION"):
        f, q = mkt.forward(t.underlying, date, years), sign * t.quantity
        if p == "EQ_FORWARD":
            return q * (f - k) * curve.df(years), ccy, f, None
        vol = mkt.vol(t.underlying, date)
        return q * pricing.black(f, k, vol, years, curve.df(years), call), ccy, f, vol
    if p == "CASH_EQUITY":
        s = mkt.spot(t.underlying, date)
        return sign * t.quantity * s, ccy, s, None
    if p in ("REPO", "REVERSE_REPO"):                      # cash lent or borrowed plus interest so far
        return n * (1 + k * (date - t.trade_date).days / 360), ccy, None, None
    if p == "LOAN_COMMITMENT":                             # nothing drawn yet, so nothing to value
        return 0.0, ccy, None, None
    raise ValueError(f"no pricing rule for {p}")


def value_book(trades, mkt, date, spreads):
    rows = []
    for t in trades.itertuples():
        value, ccy, level, vol = value_trade(t, mkt, date, spreads)
        rows.append((t.trade_id, t.product in DERIVATIVES, ccy, value, value * mkt.usd_per(ccy, date), level, vol))
    return pd.DataFrame(rows, columns=["trade_id", "is_derivative", "value_currency", "value_local", "value_usd",
                                       "market_level", "volatility"])


def value_all():
    """Value the book today, and on the previous business day (needed for margin calls and daily PnL)."""
    as_of, mkt = pd.Timestamp(load_config()["as_of"]), Market()
    before = as_of - pd.offsets.BDay(1)
    with duckdb.connect(str(WAREHOUSE)) as con:
        trades = con.execute("SELECT * FROM trades").df()
        spreads = dict(con.execute("SELECT entity, spread FROM credit_spreads").fetchall())
        df = value_book(trades, mkt, as_of, spreads)
        old = value_book(trades[trades["trade_date"] <= before], mkt, before, spreads)
        df = df.merge(old[["trade_id", "value_usd"]].rename(columns={"value_usd": "previous_value_usd"}), how="left")
        con.execute("CREATE OR REPLACE TABLE valuations AS SELECT * FROM df")
        con.execute((ROOT / "sql/02_valuation_views.sql").read_text(encoding="utf-8"))
    return df
