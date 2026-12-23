"""Checks on curves, pricing formulas and trade values. Run run_data.py and run_calc.py first."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
import pricing  # noqa: E402
from curves import Curve, Market  # noqa: E402
from query import run  # noqa: E402
from valuation import value_trade  # noqa: E402

AS_OF = pd.Timestamp(run("SELECT as_of FROM settings")["as_of"][0])
MKT = Market()
FLAT = Curve([1, 30], [0.05, 0.05])


@pytest.mark.parametrize("ccy", ["USD", "JPY"])
def test_curve_reprices_the_published_par_yields(ccy):
    curve = MKT.curve(ccy, AS_OF)
    for tenor in (1, 2, 5, 10, 20, 30):
        assert pricing.bond(curve, MKT.rate(ccy, AS_OF, tenor), tenor) == pytest.approx(1, abs=1e-10)


def test_option_formula_matches_the_textbook():
    # Hull, Options, Futures and Other Derivatives: S=42, K=40, r=10%, vol=20%, 6 months -> 4.76 and 0.81
    df = np.exp(-.10 * .5)
    assert pricing.black(42 / df, 40, .20, .5, df, True) == pytest.approx(4.76, abs=.005)
    assert pricing.black(42 / df, 40, .20, .5, df, False) == pytest.approx(0.81, abs=.005)


def test_call_minus_put_equals_forward():
    c, p = (pricing.black(100, 95, .3, 1.5, .93, w) for w in (True, False))
    assert c - p == pytest.approx(.93 * (100 - 95))
    pay, rec = (pricing.swaption(FLAT, .04, .008, 2, 7, w) for w in (True, False))
    assert pay - rec == pytest.approx(FLAT.annuity(7, 2) * (FLAT.swap_rate(7, 2) - .04))


def test_swap_and_cds_are_worth_nothing_at_the_market_level():
    assert pricing.swap(FLAT, FLAT.swap_rate(5), 5) == pytest.approx(0, abs=1e-12)
    for s in (.005, .02, .10):
        assert pricing.cds(FLAT, s, s, 5) == pytest.approx(0, abs=1e-12)


def test_values_move_the_right_way():
    up = Curve([1, 30], [0.06, 0.06])
    assert pricing.swap(up, .05, 5) > pricing.swap(FLAT, .05, 5)              # payer swap gains when rates rise
    assert pricing.bond(up, .05, 5) < pricing.bond(FLAT, .05, 5)              # bond loses
    assert pricing.cds(FLAT, .01, .03, 5) > 0 > pricing.cds(FLAT, .03, .01, 5)  # protection gains as spreads widen


@pytest.mark.parametrize("product,noise", [("EQ_FORWARD", .0005), ("FX_FORWARD", .0005), ("IRS", .0010)])
def test_new_trades_are_worth_about_zero_on_day_one(product, noise):
    trades = run("SELECT * FROM trades WHERE product = ? ORDER BY trade_id LIMIT 300", [product])
    v = []
    for t in trades.itertuples():
        value, ccy, _, _ = value_trade(t, MKT, t.trade_date, {})
        start = pd.Timestamp(t.trade_date)
        v.append(value * MKT.usd_per(ccy, start) / (t.notional * MKT.usd_per(t.currency, start)))
    assert abs(np.mean(v)) < noise      # strikes contain small random differences, so only the average is ~0


def test_every_trade_has_one_finite_value():
    r = run("SELECT count(*) n, count(DISTINCT trade_id) d, count(*) FILTER (isfinite(value_usd)) ok FROM valuations").iloc[0]
    assert r.n == r.d == r.ok == 5000


def test_option_owner_never_has_a_negative_value():
    assert run("""SELECT * FROM valuations JOIN trades USING (trade_id) WHERE option_type IS NOT NULL
                  AND ((direction = 'LONG' AND value_usd < 0) OR (direction = 'SHORT' AND value_usd > 0))""").empty


def test_netting_never_increases_exposure_and_totals_agree():
    assert run("SELECT * FROM v_netting_set_values WHERE current_exposure_usd > gross_positive_usd + 1e-6").empty
    a = run("SELECT sum(net_value_usd) x FROM v_netting_set_values")["x"][0]
    assert a == pytest.approx(run("SELECT sum(value_usd) x FROM valuations WHERE is_derivative")["x"][0])
