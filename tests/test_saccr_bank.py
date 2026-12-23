"""Checks on the SA-CCR results for the bank. Run run_data.py and run_calc.py first."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from exposure import variation_margin  # noqa: E402
from query import run  # noqa: E402
from saccr import saccr  # noqa: E402

NS = run("SELECT * FROM saccr_netting_sets")
T = run("SELECT * FROM saccr_trades")
INPUTS = ["netting_set_id", "asset_class", "subclass", "hedging_set", "entity", "notional", "sign", "option_type",
          "price", "strike", "expiry", "start", "end", "maturity", "value"]
SETS = ["netting_set_id", "is_margined", "mpor_days", "threshold", "mta", "nica", "variation_margin"]


def test_every_derivative_is_included_once_and_values_agree():
    n = run("SELECT count(*) n, sum(value_usd) v FROM valuations WHERE is_derivative").iloc[0]
    assert len(T) == n.n == NS["trades"].sum() and T["trade_id"].is_unique
    assert NS["value"].sum() == pytest.approx(n.v)


def test_exposure_rules_hold_for_every_netting_set():
    assert np.allclose(NS["ead"], 1.4 * (NS["replacement_cost"] + NS["pfe"]))
    assert (NS["ead"] <= NS["ead_unmargined"] * (1 + 1e-12)).all()             # cap
    assert (NS["replacement_cost"] >= 0).all() and NS["multiplier"].between(.05, 1).all()
    assert (NS["leverage_exposure"] >= 1.4 * NS["addon"] - 1e-6).all()


def test_deltas_have_the_right_sign_and_size():
    linear = T["option_type"].isna()
    assert (T.loc[linear, "delta"] == T.loc[linear, "sign"]).all()
    o = T[~linear]
    assert (np.sign(o["delta"]) == o["sign"] * np.where(o["option_type"] == "CALL", 1, -1)).all()
    assert (o["delta"].abs() <= 1).all()


def test_negative_rates_still_give_a_delta():
    t = T[T["option_type"].notna() & (T["asset_class"] == "IR")].head(3).copy()
    t["strike"] = [-.002, .001, .01]
    d, _ = saccr(t[INPUTS], NS[SETS])
    assert np.isfinite(d["delta"]).all()


def test_margin_calls():
    #            above threshold, inside threshold, we owe, too small to move
    got = variation_margin(np.array([12e6, 3e6, -8e6, 5.05e6]), 5e6, 1e5)
    assert list(got) == [7e6, 0, -3e6, 0]


def test_without_margin_exposure_scales_with_size():
    """The optimiser relies on this: doubling a desk doubles its exposure."""
    ns = NS[~NS["is_margined"]]
    t = T[T["netting_set_id"].isin(ns["netting_set_id"])]
    double = t[INPUTS].assign(notional=2 * t["notional"], value=2 * t["value"])
    _, r = saccr(double, ns[SETS])
    assert np.allclose(r.set_index("netting_set_id")["ead"], 2 * ns.set_index("netting_set_id")["ead"])
