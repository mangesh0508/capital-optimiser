"""Checks on the 12-month history. Run run_data.py, run_calc.py and run_history.py first."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from common import load_config  # noqa: E402
from generate import history_dates  # noqa: E402
from query import run  # noqa: E402

TODAY = str(load_config()["as_of"])
DATES = [d.date() for d in history_dates(load_config())]


def test_thirteen_dates_last_business_days_then_today():
    got = list(run("SELECT DISTINCT as_of FROM history_desk_resources ORDER BY 1")["as_of"].dt.date)
    assert got == DATES and len(got) == 13
    assert all(pd.Timestamp(d).weekday() < 5 for d in got)


def test_book_today_is_exactly_todays_trades():
    n = run(f"""SELECT (SELECT count(*) FROM book_on(DATE '{TODAY}')) book,
                       (SELECT count(*) FROM trades) live,
                       (SELECT count(*) FROM book_on(DATE '{TODAY}') WHERE trade_id LIKE 'A%') archive""").iloc[0]
    assert n.book == n.live and n.archive == 0


def test_every_book_holds_only_live_trades_once():
    for d in DATES:
        b = run(f"SELECT trade_id, trade_date, maturity_date FROM book_on(DATE '{d}')")
        assert b["trade_id"].is_unique
        assert (b["trade_date"].dt.date <= d).all() and (b["maturity_date"].isna() | (b["maturity_date"].dt.date > d)).all()


def test_book_size_is_steady_rather_than_growing():
    n = run("SELECT as_of, sum(trades) n FROM history_book GROUP BY 1")["n"]
    assert n.min() > 0.95 * 5000 and n.max() < 1.05 * 5000


def test_replay_of_today_equals_todays_results():
    cols = "desk, round(revenue, 2), round(credit_rwa, 2), round(market_rwa, 2), round(leverage_exposure, 2)"
    a = run(f"SELECT {cols} FROM desk_resources EXCEPT SELECT {cols} FROM history_desk_resources WHERE as_of = '{TODAY}'")
    b = run(f"SELECT {cols} FROM history_desk_resources WHERE as_of = '{TODAY}' EXCEPT SELECT {cols} FROM desk_resources")
    assert a.empty and b.empty


def test_each_month_adds_up_from_its_parts():
    g = run("""SELECT d.as_of, sum(d.credit_rwa) - any_value(c.r) AS credit, sum(d.leverage_exposure) - any_value(l.e) AS lev
               FROM history_desk_resources d
               JOIN (SELECT as_of, sum(rwa) r FROM history_credit_rwa GROUP BY 1) c USING (as_of)
               JOIN (SELECT as_of, sum(exposure) e FROM history_leverage_exposure GROUP BY 1) l USING (as_of)
               GROUP BY d.as_of""")
    assert (g["credit"].abs() < 1).all() and (g["lev"].abs() < 1).all()


def test_spread_history_ends_at_todays_spreads():
    gap = run(f"""SELECT max(abs(h.spread - s.spread)) g FROM credit_spread_history h JOIN credit_spreads s USING (entity)
                  WHERE h.date = '{TODAY}'""")["g"][0]
    assert gap == pytest.approx(0, abs=1e-12)


def test_archive_survives_cleaning_whole():
    n = run("SELECT (SELECT count(*) FROM raw_trade_archive) raw, (SELECT count(*) FROM trade_archive) clean").iloc[0]
    assert n.raw == n.clean > 10_000
