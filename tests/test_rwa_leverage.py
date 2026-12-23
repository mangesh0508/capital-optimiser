"""Checks on market risk, credit RWA and leverage exposure. Run run_data.py and run_calc.py first."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from curves import Market  # noqa: E402
from market_risk import BP, GIRR_TENORS, SCENARIOS, capital, within_bucket  # noqa: E402
from query import run  # noqa: E402

DATE = pd.Timestamp("2026-12-18")
COLUMNS = ["risk_class", "bucket", "name", "tenor", "curve", "sensitivity"]


def charge(rows, scenario="medium"):
    r = capital(pd.DataFrame(rows, columns=COLUMNS))
    return r.loc[r["scenario"] == scenario, "capital"].sum()


# ---------- market risk, by hand ----------
def test_tenor_shocks_add_up_to_a_parallel_shift():
    curve, t = Market().curve("USD", DATE), np.linspace(.1, 30, 50)
    moved = sum(np.log(curve.bumped(GIRR_TENORS, i, BP).df(t) / curve.df(t)) for i in range(len(GIRR_TENORS)))
    assert np.allclose(moved, -BP * t)


def test_rate_correlations_match_the_published_table():
    m = np.round(within_bucket("GIRR", "USD", pd.DataFrame({"tenor": GIRR_TENORS})), 3)
    assert list(m[0]) == [1, .970, .914, .811, .719, .566, .4, .4, .4, .4]          # MAR21.46, first row
    assert list(m[5]) == [.566, .763, .887, .956, .980, 1, .970, .942, .914, .861]  # and the 5-year row


def test_opposite_positions_cancel_and_one_position_is_weight_times_sensitivity():
    a = ("EQUITY", "8", "AAPL", 0, "SPOT", 1e6)
    assert charge([a]) == pytest.approx(5e5)                                         # 50% weight
    assert charge([a, (*a[:5], -1e6)]) == pytest.approx(0)


def test_two_stocks_two_buckets_by_hand():
    same = charge([("EQUITY", "8", "AAPL", 0, "SPOT", 1e6), ("EQUITY", "8", "MSFT", 0, "SPOT", 1e6)])
    assert same == pytest.approx(5e5 * np.sqrt(2 + 2 * .25))
    apart = charge([("EQUITY", "8", "AAPL", 0, "SPOT", 1e6), ("EQUITY", "5", "JNJ", 0, "SPOT", 1e6)])
    assert apart == pytest.approx(np.sqrt(5e5**2 + 3e5**2 + 2 * .15 * 5e5 * 3e5))


def test_correlation_scenarios():
    assert SCENARIOS["low"](np.array([1, .9, .4])) == pytest.approx([1, .8, .3])
    assert SCENARIOS["high"](np.array([1, .9, .4])) == pytest.approx([1, 1, .5])


def test_firm_charge_benefits_from_diversification_in_every_scenario():
    d = run("""SELECT scenario, sum(capital) FILTER (scope = 'FIRM') firm, sum(capital) FILTER (scope <> 'FIRM') desks
               FROM market_rwa GROUP BY scenario""")
    assert len(d) == 3 and (d["firm"] <= d["desks"]).all()


# ---------- credit RWA and leverage ----------
def test_every_trade_is_counted_exactly_once():
    n = run("""SELECT (SELECT count(*) FROM trades) AS all_trades,
                      (SELECT sum(trades) FROM saccr_netting_sets) + (SELECT sum(trades) FROM repo_exposure)
                      + (SELECT count(*) FROM credit_rwa WHERE source = 'COMMITMENTS')
                      + (SELECT count(*) FROM trades WHERE product IN ('GOVT_BOND', 'CORP_BOND', 'CASH_EQUITY')) AS counted,
                      (SELECT count(*) FROM credit_rwa WHERE risk_weight IS NULL) AS no_weight,
                      (SELECT count(*) FROM v_repo_legs WHERE haircut IS NULL) AS no_haircut""").iloc[0]
    assert n.all_trades == n.counted and n.no_weight == 0 and n.no_haircut == 0


def test_repo_haircuts_follow_the_holding_period():
    h = run("SELECT days_between_margin d, haircut / haircut_10d AS scale FROM v_repo_legs")
    assert np.allclose(h.loc[h["d"] == 1, "scale"], np.sqrt(.5))                    # margined daily: 5 days, not 10
    assert np.allclose(h["scale"], np.sqrt((h["d"] + 4) / 10))


def test_repo_capital_exposure_is_never_below_the_current_gap():
    assert run("SELECT count(*) n FROM repo_exposure WHERE exposure < current_gap").iloc[0, 0] == 0


def test_protection_bought_only_offsets_if_it_lasts_as_long():
    t = run("""SELECT underlying u, direction d, maturity_date m, notional_usd n FROM v_positions
               WHERE product IN ('CDS_SINGLE', 'CDS_INDEX')""")
    result = run("SELECT * FROM protection_sold").set_index("underlying")["not_offset"]
    for name, g in t.groupby("u"):
        bought, left = g[g["d"] == "LONG"].sort_values("m")[["m", "n"]].values.tolist(), 0.0
        for m, n in g[g["d"] == "SHORT"].sort_values("m", ascending=False)[["m", "n"]].values.tolist():
            for b in bought:
                used = min(n, b[1]) if b[0] >= m else 0
                n, b[1] = n - used, b[1] - used
            left += n
        assert result[name] == pytest.approx(left, abs=1), name


def test_desk_totals_agree_with_their_parts():
    a = run("""SELECT (SELECT sum(credit_rwa) FROM desk_resources) - (SELECT sum(rwa) FROM credit_rwa) AS credit,
                      (SELECT sum(leverage_exposure) FROM desk_resources) - (SELECT sum(exposure) FROM leverage_exposure) AS lev,
                      (SELECT count(*) FROM desk_resources) AS desks""").iloc[0]
    assert abs(a.credit) < 1 and abs(a.lev) < 1 and a.desks == 5
