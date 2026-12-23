"""Checks on the optimiser. Run run_data.py and run_calc.py first."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from common import load_config  # noqa: E402
from optimiser import Problem, load_inputs  # noqa: E402
from query import run  # noqa: E402


@pytest.fixture(scope="module")
def problem():
    return Problem(*load_inputs(), load_config())


def test_two_desk_example_solved_by_hand():
    """Max 10a + 6b with 100a + 20b <= 150 (RWA) and 100a + 200b <= 300 (leverage), 0 <= a, b <= 2.
    Both limits bind: a = 4/3, b = 5/6. Shadow prices solve 100y1 + 100y2 = 10 and 20y1 + 200y2 = 6."""
    p = Problem.__new__(Problem)
    p.desks = pd.DataFrame({"revenue": [10, 6], "rwa": [100, 20], "leverage_exposure": [100, 200]})
    p.bounds, p.budget = [(0, 2)] * 2, 1.0
    p.limits = lambda budget: (150, 300)
    x, prices = p.linear()
    assert x == pytest.approx([4 / 3, 5 / 6]) and prices == pytest.approx([7 / 90, 2 / 90])


def test_firm_charge_from_small_matrices_matches_the_engine(problem):
    eng = run("SELECT scope, sum(rwa) r FROM market_rwa WHERE applies GROUP BY scope").set_index("scope")["r"]
    n = len(problem.names)
    assert problem.market.rwa(np.ones(n)) == pytest.approx(eng["FIRM"])
    for i, desk in enumerate(problem.names):
        assert problem.market.rwa(np.eye(n)[i]) == pytest.approx(eng.get(desk, 0.0), abs=1e-3)


def test_market_charge_doubles_when_every_desk_doubles(problem):
    x = np.linspace(.6, 1.4, len(problem.names))
    assert problem.market.rwa(2 * x) == pytest.approx(2 * problem.market.rwa(x))


def test_desk_shares_add_up_to_the_firm_charge(problem):
    x = np.linspace(.6, 1.4, len(problem.names))
    assert problem.market.contributions(x).sum() == pytest.approx(problem.market.rwa(x), rel=1e-6)


def test_answers_respect_every_limit_and_bound():
    lim = run("SELECT * FROM optimiser_limits WHERE book = 'optimal'")
    assert (lim["used"] <= lim["limit_value"] * (1 + 1e-6)).all()
    d = run("SELECT * FROM optimiser_desks")
    assert d["scale"].between(.5 - 1e-9, 1.5 + 1e-9).all()


def test_optimiser_beats_today_and_diversification_helps():
    r = run("SELECT version, book, max(revenue) r FROM optimiser_limits GROUP BY ALL").set_index(["version", "book"])["r"]
    assert r["linear", "optimal"] > r["linear", "today"] and r["diversified", "optimal"] >= r["linear", "optimal"] - 1


def test_more_capital_never_earns_less():
    f = run("SELECT version, revenue FROM optimiser_frontier ORDER BY version, budget_vs_today")
    for _, g in f.groupby("version"):
        assert (np.diff(g["revenue"]) > 0).all()


def test_shadow_prices_agree_with_re_solving(problem):
    assert problem.linear()[1] == pytest.approx(problem.shadow_prices("linear"), rel=1e-3)
