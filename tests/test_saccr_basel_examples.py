"""The five worked examples published by the Basel Committee (CRE99.20-99.97 and BCBS 279, Annex 4a)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from saccr import saccr  # noqa: E402

COLS = ["asset_class", "subclass", "hedging_set", "entity", "notional", "sign", "option_type", "price", "strike",
        "expiry", "start", "end", "maturity", "value"]
N = None
RATES = [("IR", "ALL", "USD", "USD", 10_000, 1, N, N, N, N, 0, 10, 10, 30),
         ("IR", "ALL", "USD", "USD", 10_000, -1, N, N, N, N, 0, 4, 4, -20),
         ("IR", "ALL", "EUR", "EUR", 5_000, 1, "PUT", .06, .05, 1, 1, 11, 11, 50)]
CREDIT = [("CREDIT", "AA", "CREDIT", "Firm A", 10_000, 1, N, N, N, N, 0, 3, 3, 20),
          ("CREDIT", "BBB", "CREDIT", "Firm B", 10_000, -1, N, N, N, N, 0, 6, 6, -40),
          ("CREDIT", "IG", "CREDIT", "CDX.IG", 10_000, 1, N, N, N, N, 0, 5, 5, 0)]
COMMODITY = [("COMMODITY", "OTHER", "ENERGY", "Crude oil", 10_000, 1, N, N, N, N, 0, .75, .75, -50),
             ("COMMODITY", "OTHER", "ENERGY", "Crude oil", 20_000, -1, N, N, N, N, 0, 2, 2, -30),
             ("COMMODITY", "OTHER", "METALS", "Silver", 10_000, 1, N, N, N, N, 0, 5, 5, 100)]


def calculate(rows, margined=False, mpor=10, th=0, mta=0, nica=0, vm=0):
    t = pd.DataFrame(rows, columns=COLS).assign(netting_set_id="X")
    ns = pd.DataFrame([dict(netting_set_id="X", is_margined=margined, mpor_days=mpor, threshold=th, mta=mta,
                            nica=nica, variation_margin=vm)])
    detail, result = saccr(t, ns)
    return detail, result.iloc[0]


@pytest.mark.parametrize("name,rows,margin,ead", [
    ("1 interest rates", RATES, {}, 569),
    ("2 credit", CREDIT, {}, 381),
    ("3 commodities", COMMODITY, {}, 5406),
    ("4 rates and credit", RATES + CREDIT, {}, 936),
    ("5 margined rates and commodities", RATES + COMMODITY,
     dict(margined=True, mpor=14, th=0, mta=5, nica=150, vm=50), 1879)])
def test_exposure_matches_basel(name, rows, margin, ead):
    assert round(calculate(rows, **margin)[1]["ead"]) == ead


def test_intermediate_steps_match_basel():
    d, r = calculate(RATES)
    assert list(d["adjusted_notional"].round()) == [78694, 36254, 37428]
    assert d["delta"].iloc[2] == pytest.approx(-0.2694, abs=5e-5)
    assert (r["replacement_cost"], round(r["addon"])) == (60, 347)
    _, r = calculate(CREDIT)
    assert (r["replacement_cost"], round(r["addon"]), round(r["multiplier"], 3)) == (0, 282, .965)
    _, r = calculate(RATES + COMMODITY, margined=True, mpor=14, mta=5, nica=150, vm=50)
    assert (r["replacement_cost"], round(r["addon"]), round(r["multiplier"], 3)) == (0, 1401, .958)
