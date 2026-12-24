"""The public data file gives the same dashboard as the full one, and holds no share prices."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

ROOT = Path(__file__).parents[1]
PUBLIC = ROOT / "public/capital.duckdb"
ASK = """
import json, sys, warnings
warnings.filterwarnings("ignore")
from fastapi.testclient import TestClient
from api.main import CHARTS, DESKS, app
out = {}
with TestClient(app) as api:
    out["meta"] = api.get("/api/meta").json()
    for c in CHARTS:
        for d in (out["meta"]["dates"] if "as_of" in c.params else [None]):
            for desk in (DESKS + ["ALL"] if "desk" in c.params else [None]):
                q = {k: v for k, v in {"as_of": d, "desk": desk, "counterparty_id": "CP003" if "counterparty_id" in c.params else None}.items() if v}
                r = api.get(f"/api/page{c.page}/{c.name}", params=q)
                assert r.status_code == 200, r.text
                out[f"{c.name} {q}"] = r.json()["rows"]
    for body in ({}, {"version": "linear"}, {"tier1_budget_vs_today": 0.9, "desk_bounds": {"FX": [0.5, 1.2]}}):
        a = api.post("/api/optimise", json=body).json()
        a.pop("elapsed_ms")
        out[f"optimise {body}"] = a
    out["frontier"] = api.post("/api/frontier", json={}).json()
sys.stdout.write(json.dumps(out))
"""


def answers(**env):
    r = subprocess.run([sys.executable, "-c", ASK], cwd=ROOT, env={**os.environ, **env}, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def close(a, b):
    """Equal, apart from the last digits of a sum whose order of adding may differ."""
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(map(close, a, b))
    if isinstance(a, float) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-6 * max(1, abs(a))
    return a == b


def test_same_dashboard_without_the_share_prices():
    with ThreadPoolExecutor() as both:
        full, public = both.map(lambda env: answers(**env), [{}, {"CAPOPT_WAREHOUSE": "public/capital.duckdb"}])
    assert not full["meta"].pop("public") and public["meta"].pop("public")
    assert full.keys() == public.keys() and len(full) > 500
    indexed = "p2_indexed {}"
    full[indexed] = [r for r in full[indexed] if r["kind"] != "Equity"]
    assert full[indexed]
    ordered = lambda rows: sorted(rows, key=json.dumps) if isinstance(rows, list) else rows  # noqa: E731
    wrong = [k for k in full if not close(full[k], public[k]) and not close(ordered(full[k]), ordered(public[k]))]
    assert not wrong


def test_no_price_in_the_public_file():
    with duckdb.connect(str(PUBLIC), read_only=True) as con:
        columns = con.execute("SELECT table_name, lower(column_name) FROM duckdb_columns() WHERE NOT internal").fetchall()
        kinds = con.execute("SELECT DISTINCT kind FROM answer_p2_indexed").fetchall()
    assert columns and not [c for c in columns if any(w in c[1] for w in ("close", "price", "strike", "spot", "level", "quantity")) and c != ("answer_p2_indexed", "index_level") and c[1] != "shadow_price"]
    assert kinds == [("FX",)] and "equity" not in {t for t, _ in columns}
