"""Checks on the finished data layer. Run `python run_data.py` first, then `pytest`."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from common import RAW, load_config  # noqa: E402
from generate import make_counterparties, make_netting_sets, make_trades  # noqa: E402
from query import run  # noqa: E402

CFG = load_config()


# ---------- bank data ----------
def test_cleaning_recovers_every_good_trade_exactly():
    truth = pd.read_parquet(RAW / "bank/_answer_key_trades.parquet").sort_values("trade_id").reset_index(drop=True)
    got = run("SELECT * FROM trades ORDER BY trade_id")
    assert list(got["trade_id"]) == list(truth["trade_id"])
    for c in ["product", "desk", "direction", "currency", "underlying", "option_type", "counterparty_id", "netting_set_id"]:
        assert (got[c].fillna("-") == truth[c].fillna("-")).all(), c
    for c in ["notional", "strike", "quantity", "collateral_value", "revenue_bps"]:
        np.testing.assert_allclose(got[c].astype(float), truth[c].astype(float), rtol=1e-9, err_msg=c)
    for c in ["trade_date", "maturity_date", "underlying_end_date"]:
        a, b = pd.to_datetime(got[c]), pd.to_datetime(truth[c])
        assert ((a == b) | (a.isna() & b.isna())).all(), c


def test_every_planted_fault_is_rejected_for_the_right_reason():
    got = dict(run("SELECT reject_reason, count(*) FROM rejected_trades GROUP BY 1").values)
    f = CFG["faults"]
    assert got == {"missing notional": f["missing_notional"], "notional not positive": f["negative_notional"],
                   "maturity before trade date": f["maturity_before_trade"],
                   "unknown counterparty": f["unknown_counterparty"], "already matured": f["already_matured"]}


def test_counterparty_ratings_are_repaired():
    truth = pd.read_parquet(RAW / "bank/_answer_key_counterparties.parquet").sort_values("counterparty_id")
    assert list(run("SELECT rating FROM counterparties ORDER BY counterparty_id")["rating"]) == list(truth["rating"])


def test_no_trade_is_lost_or_multiplied_in_the_positions_view():
    r = run("SELECT count(*) n, count(DISTINCT trade_id) d, count(notional_usd) v, min(notional_usd) m FROM v_positions").iloc[0]
    assert r.n == r.d == r.v == 5000 and r.m > 0


def test_each_netting_set_belongs_to_one_desk_and_exists():
    assert run("""SELECT * FROM trades t LEFT JOIN netting_sets n USING (netting_set_id)
                  WHERE t.netting_set_id IS NOT NULL AND (n.desk IS NULL OR n.desk <> t.desk)""").empty


def test_same_seed_gives_the_same_bank():
    rng = np.random.default_rng(CFG["seed"])
    cpty = make_counterparties(CFG, rng)
    make_netting_sets(cpty, rng)
    again = make_trades(CFG, cpty, rng)
    truth = pd.read_parquet(RAW / "bank/_answer_key_trades.parquet")
    np.testing.assert_allclose(again["notional"], truth["notional"])
    assert (again["trade_date"].values == truth["trade_date"].values).all()


# ---------- market data ----------
@pytest.mark.parametrize("table,key", [("rates", "currency, tenor_years"), ("fx", "pair"), ("equity", "ticker"), ("sofr", "'x'")])
def test_series_are_unique_current_and_on_weekdays(table, key):
    assert run(f"SELECT 1 FROM {table} GROUP BY date, {key} HAVING count(*) > 1").empty
    assert run(f"SELECT 1 FROM {table} WHERE dayofweek(date) IN (0, 6)").empty
    last = run(f"SELECT max(date) AS d FROM {table} GROUP BY {key}")["d"]
    assert (pd.to_datetime(last) == pd.Timestamp(CFG["as_of"])).all()


def test_treasury_values_match_the_published_file():
    raw = pd.read_csv(RAW / f"ust/{CFG['as_of'].year}.csv", index_col="Date")
    day = raw.loc[CFG["as_of"].strftime("%m/%d/%Y")]
    got = dict(run("SELECT tenor_years, rate FROM rates, settings WHERE currency = 'USD' AND date = as_of").values)
    for label, tenor in {"3 Mo": .25, "2 Yr": 2, "10 Yr": 10, "30 Yr": 30}.items():
        assert got[tenor] == pytest.approx(day[label] / 100)


def test_values_are_in_sensible_units():
    r = run("SELECT min(rate) lo, max(rate) hi FROM rates").iloc[0]
    assert -0.02 < r.lo and r.hi < 0.10              # decimals, not percent
    x = run("""SELECT max(abs(j.rate - e.rate * u.rate) / j.rate) AS gap FROM fx j JOIN fx e USING (date) JOIN fx u USING (date)
               WHERE j.pair = 'EURJPY' AND e.pair = 'EURUSD' AND u.pair = 'USDJPY'""")["gap"][0]
    assert x < 1e-9                                  # the three FX rates agree with each other


def test_filling_is_limited_to_short_holiday_gaps():
    g = run("SELECT currency, tenor_years, date, is_filled FROM rates ORDER BY 1, 2, 3")
    runs = g.groupby(["currency", "tenor_years"])["is_filled"].apply(lambda s: s.groupby((~s).cumsum()).sum().max())
    assert runs.max() <= CFG["max_forward_fill_days"]


# ---------- Basel tables ----------
def test_every_position_finds_its_basel_parameters():
    assert run("""SELECT DISTINCT counterparty_type, rating FROM counterparties c
                  LEFT JOIN ref_credit_risk_weights r USING (counterparty_type, rating) WHERE r.risk_weight IS NULL""").empty
    assert run("""SELECT DISTINCT reference_rating FROM trades LEFT JOIN ref_saccr_parameters p ON p.subclass = reference_rating
                  WHERE product LIKE 'CDS%' AND p.supervisory_factor IS NULL""").empty
