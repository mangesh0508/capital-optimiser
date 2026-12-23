"""STEP 6 - Run SA-CCR on the bank: describe each derivative the way Basel wants it, work out the
collateral held, and store the results."""
import duckdb
import numpy as np
import pandas as pd

from common import ROOT, WAREHOUSE, load_config
from curves import Market
from saccr import saccr

ASSET_CLASS = {"IRS": "IR", "SWAPTION": "IR", "FX_FORWARD": "FX", "FX_OPTION": "FX", "EQ_FORWARD": "EQUITY",
               "EQ_OPTION": "EQUITY", "CDS_SINGLE": "CREDIT", "CDS_INDEX": "CREDIT"}


def fx_notional(t, mkt, date):
    """CRE52.35: the foreign currency leg in USD. If neither leg is USD, the larger of the two."""
    base, quote = t.underlying[:3], t.underlying[3:]
    base_leg = t.notional * mkt.usd_per(base, date)
    quote_leg = t.notional * t.strike * mkt.usd_per(quote, date)
    return quote_leg if base == "USD" else base_leg if quote == "USD" else max(base_leg, quote_leg)


def describe(trades, mkt, cfg):
    """Translate our trades into the columns SA-CCR needs."""
    date, rows = pd.Timestamp(cfg["as_of"]), []
    for t in trades.itertuples():
        a = ASSET_CLASS[t.product]
        years = (t.maturity_date - date).days / 365.25
        start, end, hedging_set, subclass = 0.0, years, a, "ALL"
        if a == "IR":
            hedging_set, notional = t.currency, t.notional * mkt.usd_per(t.currency, date)
            if t.product == "SWAPTION":          # physically settled, so it lasts until the swap ends (CRE52.31)
                start, end = years, (t.underlying_end_date - date).days / 365.25
        elif a == "FX":
            hedging_set, notional = t.underlying, fx_notional(t, mkt, date)
        elif a == "EQUITY":                      # CRE52.36: shares x current price
            subclass = cfg["equities"][t.underlying][1]
            notional = t.quantity * mkt.spot(t.underlying, date) * mkt.usd_per(t.currency, date)
        else:
            subclass, notional = t.reference_rating, t.notional
        rows.append((t.trade_id, t.netting_set_id, a, subclass, hedging_set, t.underlying, notional,
                     1 if t.direction == "LONG" else -1, t.option_type, t.market_level, t.strike, years,
                     start, end, end, t.value_usd))
    return pd.DataFrame(rows, columns=["trade_id", "netting_set_id", "asset_class", "subclass", "hedging_set", "entity",
                                       "notional", "sign", "option_type", "price", "strike", "expiry", "start", "end",
                                       "maturity", "value"])


def variation_margin(value, threshold, mta):
    """Cash that has changed hands: the part of the value above the threshold, if worth moving. + = received."""
    call = np.sign(value) * np.maximum(np.abs(value) - threshold, 0)
    return np.where(np.abs(call) >= mta, call, 0.0)


def run_exposure():
    cfg, mkt = load_config(), Market()
    with duckdb.connect(str(WAREHOUSE)) as con:
        trades = con.execute("""SELECT * FROM trades JOIN valuations USING (trade_id)
                                WHERE is_derivative ORDER BY trade_id""").df()
        trades["option_type"] = trades["option_type"].astype(object).where(trades["option_type"].notna(), None)
        ns = con.execute("""
            SELECT n.netting_set_id, n.counterparty_id, n.desk, n.is_margined, n.threshold_usd AS threshold,
                   n.min_transfer_usd AS mta, n.initial_margin_usd AS nica, sum(coalesce(v.previous_value_usd, 0)) AS yesterday
            FROM netting_sets n JOIN trades t USING (netting_set_id) JOIN valuations v USING (trade_id)
            WHERE v.is_derivative GROUP BY ALL ORDER BY 1""").df()
        ns["mpor_days"] = cfg["margin_period_of_risk_days"]
        # Collateral held today answers yesterday's margin call
        ns["variation_margin"] = np.where(ns["is_margined"], variation_margin(ns["yesterday"], ns["threshold"], ns["mta"]), 0.0)
        detail, result = saccr(describe(trades, mkt, cfg), ns.drop(columns="yesterday"))  # noqa: F841 (read by SQL)
        con.execute("CREATE OR REPLACE TABLE saccr_trades AS SELECT * FROM detail")
        con.execute("CREATE OR REPLACE TABLE saccr_netting_sets AS SELECT * FROM result")
    return detail, result
