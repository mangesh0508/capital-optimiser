"""The API serves exactly the numbers in the warehouse. Each endpoint is checked against the SQL report
that already answers the same question (reports round to USD m, so the API's figures are rounded alike)."""
import io
import os
import sys
import warnings
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from api.charts import CHARTS  # noqa: E402
from api.main import DESKS, app  # noqa: E402
from common import MANIFEST, WAREHOUSE  # noqa: E402
from query import report, run  # noqa: E402

M = 1e6
ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def api():
    with TestClient(app) as client:
        yield client


def rows(api, name, **params):
    page = name[1]
    r = api.get(f"/api/page{page}/{name}", params=params)
    assert r.status_code == 200, r.text
    return pd.DataFrame(r.json()["rows"])


def m(x, digits=0):
    return round(x / M, digits)


# ---------- every chart answers ----------
def test_every_chart_answers_for_every_month(api):
    dates = api.get("/api/meta").json()["dates"]
    assert len(dates) == 13
    for c in CHARTS:
        if c.name == "p3_client_trades":
            continue
        for d in (dates if "as_of" in c.params else [None]):
            assert not rows(api, c.name, **({"as_of": d} if d else {})).empty, (c.name, d)


def test_every_desk_filter_keeps_only_that_desk(api):
    for c in CHARTS:
        if "desk" not in c.params:
            continue
        for desk in DESKS:
            df = rows(api, c.name, desk=desk)
            if "desk" in df:
                assert set(df["desk"]) <= {desk}, (c.name, desk)


def test_csv_download_holds_the_same_rows(api):
    j = rows(api, "p4_frontier")
    r = api.get("/api/page4/p4_frontier", params={"format": "csv"})
    assert r.headers["content-type"].startswith("text/csv")
    pd.testing.assert_frame_equal(pd.read_csv(io.StringIO(r.text)), j, check_dtype=False)


def test_bad_filters_are_refused(api):
    assert api.get("/api/page3/p3_kpis", params={"as_of": "2026-01-15"}).status_code == 422
    assert api.get("/api/page3/p3_kpis", params={"desk": "MUNI"}).status_code == 422
    assert api.get("/api/page3/p3_client_trades", params={"counterparty_id": "1; DROP"}).status_code == 422
    assert api.get("/api/page3/p3_client_trades", params={"counterparty_id": "CP999"}).status_code == 404


# ---------- page 1 ----------
def test_pipeline_and_rejections_match_data_quality_report(api):
    q = report("data_quality").set_index("outcome")["records"]
    p = rows(api, "p1_pipeline").set_index("step")
    assert p.loc[1, "records"] == q["received in the feed"]
    assert p.loc[2, "removed"] == q["removed: duplicate or older version"]
    assert p.loc[3, "records"] == q["accepted"]
    rej = rows(api, "p1_rejections").set_index("reason")["trades"]
    assert rej.to_dict() == {k.removeprefix("rejected: "): v for k, v in q.items() if k.startswith("rejected: ")}
    k = rows(api, "p1_kpis").iloc[0]
    assert k.records_received == k.trades_accepted + k.trades_rejected + k.duplicates_removed


# ---------- page 2 ----------
def test_book_matches_valuation_report(api):
    b = rows(api, "p2_book").set_index(["desk", "product"])
    v = report("valuation_by_product").set_index(["desk", "product"])
    b = b.reindex(v.index)
    assert len(b) == len(v) and (b["trades"] == v["trades"]).all()
    assert ((b["value_usd"] / M).round(1) == v["net_m"]).all()


def test_maturity_ladder_matches_report(api):
    a = rows(api, "p2_maturity").pivot_table(index="desk", columns="bucket", values="notional_usd", aggfunc="sum").fillna(0)
    r = report("maturity_ladder").set_index("desk").fillna(0)
    for col, bucket in [("up_to_3m", "up to 3m"), ("m3_to_1y", "3m to 1y"), ("y1_to_5y", "1y to 5y"), ("over_5y", "over 5y")]:
        assert ((a.get(bucket, 0) / 1e9).round(2) == r[col]).all(), bucket


def test_book_trend_adds_up_to_the_book_every_month(api):
    trend = rows(api, "p2_book_history").set_index(["as_of", "desk"])
    dates = api.get("/api/meta").json()["dates"]
    assert set(trend.index.get_level_values(0)) == set(dates)
    for d in dates:
        book = rows(api, "p2_book", as_of=d).groupby("desk")[["trades", "notional_usd", "value_usd"]].sum()
        np.testing.assert_allclose(trend.loc[d].loc[book.index, book.columns].astype(float), book, rtol=1e-9, atol=1e-3)


@pytest.mark.parametrize("as_of", ["2026-12-18", "2026-02-27", "2025-12-31"])
def test_curves_are_the_stored_rates_on_both_dates(api, as_of):
    c = rows(api, "p2_curves", as_of=as_of)
    raw = run("SELECT currency, tenor_years, date, rate FROM rates")
    raw["date"] = pd.to_datetime(raw["date"])
    for currency, own in c.groupby("currency"):
        series = raw[raw["currency"] == currency].pivot(index="date", columns="tenor_years", values="rate")
        for column, on in [("rate", pd.Timestamp(as_of)), ("rate_year_ago", pd.Timestamp(as_of) - pd.DateOffset(years=1))]:
            want = series[series.index <= on].iloc[-1]
            got = own.set_index("tenor_years")[column].astype(float)
            np.testing.assert_allclose(got, want.reindex(got.index), rtol=0, atol=1e-15)


def test_index_and_volatility_recomputed_from_prices(api):
    raw = pd.concat([run("SELECT pair AS series, date, rate AS level, is_filled FROM fx"), run("SELECT ticker AS series, date, adj_close AS level, is_filled FROM equity")])
    raw["date"] = pd.to_datetime(raw["date"])
    index, vol = rows(api, "p2_indexed"), rows(api, "p2_volatility")
    assert set(index["series"]) == set(vol["series"]) == set(raw["series"])
    for s, own in raw.groupby("series"):
        level = own.set_index("date")["level"].sort_index()
        traded = own[~own["is_filled"]].set_index("date")["level"].sort_index()      # holidays left out
        i, v = (d[d["series"] == s].assign(date=lambda x: pd.to_datetime(x["date"])).set_index("date") for d in (index, vol))
        np.testing.assert_allclose(i["index_level"], 100 * level[i.index] / level[i.index[0]], rtol=1e-12)
        want = np.log(traded).diff().rolling(60).std() * np.sqrt(252)
        np.testing.assert_allclose(v["volatility"], want[v.index], rtol=1e-6)
        assert len(v) == want.dropna().resample("W").last().count()


# ---------- page 3 ----------
def test_kpis_match_desk_resources_report(api):
    r = report("desk_resources").set_index("desk")
    e = report("exposure_by_desk").set_index("desk")
    for desk in DESKS + ["ALL"]:
        k, want = rows(api, "p3_kpis", desk=desk).iloc[0], r.loc["FIRM" if desk == "ALL" else desk]
        assert (m(k.revenue, 1), m(k.credit_rwa), m(k.market_rwa), m(k.rwa), m(k.leverage_exposure)) == \
               (want.revenue, want.credit_rwa, want.market_rwa, want.total_rwa, want.leverage_exposure)
        assert (m(k.tier1_for_rwa), m(k.tier1_for_leverage), k.binding_limit) == \
               (want.tier1_for_rwa, want.tier1_for_leverage, want.binding_limit)
        key = "TOTAL" if desk == "ALL" else desk
        assert m(k.ead) == (e.loc[key, "ead"] if key in e.index else 0)       # repo has no derivatives


def test_waterfall_adds_up_to_ead(api):
    w = rows(api, "p3_waterfall").set_index("step")
    e = report("exposure_by_desk").set_index("desk").loc["TOTAL"]
    assert m(w.loc[2, "running_total"]) == e.positive_value
    assert (m(w.loc[4, "amount"]), m(w.loc[5, "amount"]), m(w.loc[7, "amount"])) == (e.replacement_cost, e.pfe, e.ead)
    assert w.loc[7, "running_total"] == pytest.approx(w.loc[7, "amount"], rel=1e-12)
    gross = run("SELECT sum(greatest(value, 0)) g FROM saccr_trades")["g"][0]
    assert w.loc[1, "amount"] == pytest.approx(gross, rel=1e-12)


def test_netting_summary_agrees_with_each_netting_set_every_month():
    gap = run("""SELECT max(abs(g.net_value - n.value)) gap FROM history_netting_gross g
                 JOIN history_saccr_netting_sets n USING (as_of, netting_set_id)""")["gap"][0]
    assert gap < 1e-4


def test_margin_effect_matches_report(api):
    a = rows(api, "p3_margin").set_index("agreement")
    r = report("margin_effect").set_index("agreement")
    for mine, theirs in (("Margined", "margined"), ("Not margined", "not margined")):
        assert (a.loc[mine, "netting_sets"], m(a.loc[mine, "ead"]), m(a.loc[mine, "ead_if_unmargined"]),
                a.loc[mine, "capped_sets"]) == tuple(r.loc[theirs, ["netting_sets", "ead", "ead_if_unmargined", "capped_sets"]])


def test_top_clients_match_report(api):
    a, r = rows(api, "p3_top_clients"), report("top_exposures")
    assert list(a["counterparty_id"]) == list(r["counterparty_id"])
    assert list((a["ead"] / M).round(1)) == list(r["ead"])
    assert list((100 * a["cumulative_share"]).round(1)) == list(r["cumulative_pct"])


def test_rwa_and_heatmap_match_reports(api):
    a = rows(api, "p3_rwa_by_desk")
    credit = report("credit_rwa_by_source").set_index(["source", "desk"])["rwa"]
    for x in a[a.source != "MARKET"].itertuples():
        assert m(x.rwa) == credit[x.source, x.desk]
    market = report("market_rwa_by_desk").set_index("scope")["total"]
    for x in a[a.source == "MARKET"].itertuples():
        assert m(x.rwa) == market[x.desk]
    h = rows(api, "p3_market_heatmap").groupby("scope")["rwa"].sum()
    assert all(m(h[s]) == market[s] for s in market.index)


def test_leverage_matches_report(api):
    a = rows(api, "p3_leverage").set_index(["component", "desk"])
    r = report("leverage_components").set_index(["component", "desk"])
    assert ((a["exposure"] / M).round() == r["exposure"]).all()


def test_history_matches_report(api):
    a = rows(api, "p3_history").set_index(["as_of", "desk"])
    r = report("history_by_desk")
    r["as_of"] = r["as_of"].dt.strftime("%Y-%m-%d")
    r = r.set_index(["as_of", "desk"])
    a = a.reindex(r.index)
    assert len(a) == len(r) == 65
    assert ((a["rwa"] / M).round() == r["rwa"]).all() and ((a["leverage_exposure"] / M).round() == r["leverage_exposure"]).all()


def test_client_drill_down_adds_up_to_its_netting_sets(api):
    a = rows(api, "p3_client_trades", counterparty_id="CP003")
    sets = run("SELECT netting_set_id, value, ead FROM saccr_netting_sets WHERE counterparty_id = 'CP003'").set_index("netting_set_id")
    by_set = a.groupby("netting_set_id").agg(value=("value", "sum"), ead=("set_ead", "first"))
    assert np.allclose(by_set["value"], sets.loc[by_set.index, "value"]) and np.allclose(by_set["ead"], sets.loc[by_set.index, "ead"])


# ---------- page 4 ----------
def test_stored_optimiser_results_match_reports(api):
    a = rows(api, "p4_allocation")
    r = report("optimal_allocation").set_index("desk")
    for v, col in (("linear", "size_linear"), ("diversified", "size_diversified")):
        s = a[a.version == v].set_index("desk")["scale"].round(2)
        assert (s == r.loc[s.index, col]).all()
    lim = rows(api, "p4_limits")
    rl = report("limits_and_shadow_prices")
    assert sorted((100 * lim["share_used"]).round(1)) == sorted(rl["pct_used"])
    f = rows(api, "p4_frontier")
    rf = report("efficient_frontier").set_index("budget_vs_today")
    for v in ("linear", "diversified"):
        got = f[f.version == v].set_index("budget_vs_today")["revenue"]
        assert list((got / M).round(1)) == list(rf[f"revenue_{v}"])


@pytest.mark.parametrize("version", ["linear", "diversified"])
def test_live_optimiser_reproduces_stored_answer(api, version):
    j = api.post("/api/optimise", json={"version": version}).json()
    stored = run(f"SELECT desk, scale FROM optimiser_desks WHERE version = '{version}'").set_index("desk")["scale"]
    for d in j["desks"]:
        assert d["scale"] == pytest.approx(stored[d["desk"]], abs=1e-6)
    prices = run(f"""SELECT limit_name, shadow_price FROM optimiser_limits
                     WHERE version = '{version}' AND book = 'optimal'""").set_index("limit_name")["shadow_price"]
    for lim in j["limits"]:
        assert lim["shadow_price"] == pytest.approx(prices[lim["limit_name"]], rel=1e-6, abs=1e-9)
    assert j["elapsed_ms"] < 1000


def test_live_optimiser_follows_the_frontier_and_euler_adds_up(api):
    front = run("SELECT budget_vs_today b, revenue FROM optimiser_frontier WHERE version = 'diversified'")
    for b in (0.9, 1.1):
        j = api.post("/api/optimise", json={"tier1_budget_vs_today": b}).json()
        want = front.loc[(front.b - b).abs() < 1e-9, "revenue"].iloc[0]
        assert j["revenue"] == pytest.approx(want, rel=1e-6)
        rwa = next(x for x in j["limits"] if x["limit_name"] == "RWA")
        assert sum(d["credit_rwa"] + d["market_rwa"] for d in j["desks"]) == pytest.approx(rwa["used"], rel=1e-6)
        assert all(x["used"] <= x["limit_value"] * (1 + 1e-9) for x in j["limits"])


@pytest.mark.parametrize("version", ["linear", "diversified"])
def test_live_frontier_reproduces_stored_and_moves_with_bounds(api, version):
    pts = pd.DataFrame(api.post("/api/frontier", json={"version": version}).json()["points"])
    want = run(f"SELECT * FROM optimiser_frontier WHERE version = '{version}' ORDER BY budget_vs_today")
    assert np.allclose(pts["budget_vs_today"], want["budget_vs_today"]) and np.allclose(pts["revenue"], want["revenue"], rtol=1e-6)
    bounds = {"FX": [0.5, 1.0], "REPO": [1.0, 1.5]}
    tight = pd.DataFrame(api.post("/api/frontier", json={"version": version, "desk_bounds": bounds}).json()["points"])
    both = tight.merge(pts, on="budget_vs_today", suffixes=("_tight", ""))
    assert (both["revenue_tight"] <= both["revenue"] * (1 + 1e-9)).all()            # extra rules never earn more
    one = api.post("/api/optimise", json={"version": version, "tier1_budget_vs_today": 1.1, "desk_bounds": bounds}).json()
    assert tight.set_index("budget_vs_today").loc[1.1, "revenue"] == pytest.approx(one["revenue"], rel=1e-6)


def test_frontier_leaves_out_budgets_the_bounds_cannot_meet(api):
    pts = api.post("/api/frontier", json={"desk_bounds": {"REPO": [1.3, 1.5]}}).json()["points"]
    assert 0 < len(pts) < 9 and pts[0]["budget_vs_today"] > 0.8


def test_live_optimiser_respects_bounds_and_refuses_impossible_ones(api):
    j = api.post("/api/optimise", json={"desk_bounds": {"FX": [0.8, 1.0], "REPO": [1.0, 1.0]}}).json()
    s = {d["desk"]: d["scale"] for d in j["desks"]}
    assert 0.8 - 1e-9 <= s["FX"] <= 1.0 + 1e-9 and s["REPO"] == pytest.approx(1.0)
    assert api.post("/api/optimise", json={"tier1_budget_vs_today": 0.8,
                                           "desk_bounds": {"REPO": [1.4, 1.5]}}).status_code == 422
    assert api.post("/api/optimise", json={"desk_bounds": {"MUNI": [1, 2]}}).status_code == 422
    assert api.post("/api/optimise", json={"desk_bounds": {"FX": [1.2, 1.0]}}).status_code == 422
    assert api.post("/api/optimise", json={"tier1_budget_vs_today": 1.5}).status_code == 422


def test_api_never_changes_the_warehouse(api):
    before = (os.path.getmtime(WAREHOUSE), os.path.getsize(WAREHOUSE))
    for c in CHARTS:
        api.get(f"/api/page{c.page}/{c.name}", params={"counterparty_id": "CP003"} if c.params == ("counterparty_id",) else {})
    api.post("/api/optimise", json={})
    assert (os.path.getmtime(WAREHOUSE), os.path.getsize(WAREHOUSE)) == before


def test_page3_repo_has_no_derivative_steps_and_firm_rwa_adds_up(api):
    assert api.get("/api/page3/p3_waterfall", params={"desk": "REPO"}).json()["rows"] == []
    credit, heat, kpi = rows(api, "p3_rwa_by_desk"), rows(api, "p3_market_heatmap"), rows(api, "p3_kpis").iloc[0]
    firm = credit.loc[credit.source != "MARKET", "rwa"].sum() + heat.loc[heat.scope == "FIRM", "rwa"].sum()
    assert firm == pytest.approx(kpi.rwa)                      # the page's "Whole firm" row is the reported RWA


# ---------- page 1: the live checks ----------
CHECK_TABLES = ["rates", "fx", "equity", "sofr", "settings", "raw_trades", "trades", "rejected_trades", "counterparties", "netting_sets"]
BREAK = {      # check number: a fault that this check must catch
    1: None,                                                             # a changed file; handled below
    2: "DELETE FROM rejected_trades WHERE trade_id = (SELECT min(trade_id) FROM rejected_trades)",
    3: "INSERT INTO trades SELECT * FROM trades LIMIT 1",
    4: "UPDATE trades SET notional = -1 WHERE trade_id = (SELECT min(trade_id) FROM trades)",
    5: "DELETE FROM counterparties WHERE counterparty_id = 'CP003'",
    6: "UPDATE fx SET rate = 0 WHERE date = (SELECT max(date) FROM fx) AND pair = 'EURUSD'",
    7: "DELETE FROM sofr WHERE date = DATE '2024-08-05'",
    8: "UPDATE equity SET is_filled = true WHERE date = (SELECT as_of FROM settings) AND ticker = 'AAPL'",
}


@pytest.fixture(scope="module")
def check_db():
    con = duckdb.connect()
    con.execute(f"ATTACH '{WAREHOUSE.as_posix()}' AS w (READ_ONLY)")
    for t in CHECK_TABLES:
        con.execute(f"CREATE TABLE {t} AS SELECT * FROM w.{t}")
    yield con
    con.close()


def run_checks(con, manifest):
    sql = (ROOT / "sql/dashboards/p1_checks.sql").read_text(encoding="utf-8")
    sql = sql.replace("{manifest}", manifest.as_posix()).replace("{raw}", MANIFEST.parent.as_posix())
    return con.execute(sql).df().set_index("step")["failed"]


@pytest.mark.parametrize("step", BREAK)
def test_every_data_check_passes_and_can_fail(check_db, step, tmp_path):
    assert run_checks(check_db, MANIFEST).sum() == 0
    if step == 1:
        changed = tmp_path / "manifest.csv"
        lines = MANIFEST.read_text(encoding="utf-8").splitlines()
        lines[1] = lines[1][:-1] + ("0" if lines[1][-1] != "0" else "1")
        changed.write_text("\n".join(lines), encoding="utf-8")
        failed = run_checks(check_db, changed)
    else:
        check_db.execute("BEGIN")
        try:
            check_db.execute(BREAK[step])
            failed = run_checks(check_db, MANIFEST)
        finally:
            check_db.execute("ROLLBACK")
    assert failed[step] > 0


def test_page1_details_add_up(api):
    k, bad = rows(api, "p1_kpis").iloc[0], rows(api, "p1_rejected_trades")
    assert bad["reason"].value_counts().to_dict() == rows(api, "p1_rejections").set_index("reason")["trades"].to_dict()
    flags = rows(api, "p1_outliers")
    assert flags["flagged"].sum() == k.market_moves_flagged and flags["filled"].sum() == k.market_values_filled
    assert flags["observations"].sum() == k.market_values
