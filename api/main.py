"""FastAPI app. Every GET endpoint runs one SQL file from sql/dashboards/ on a READ-ONLY connection.
POST /api/optimise and /api/frontier rerun the optimiser in memory. Nothing here can change the warehouse.
If the React app has been built (web/dist), it is served at / too.

Docs while it runs: http://127.0.0.1:8000/docs
"""
import inspect
import re
import sys
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal

import duckdb
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common import MANIFEST, WAREHOUSE  # noqa: E402

from .charts import BY_NAME, CHARTS, Chart  # noqa: E402
from .whatif import Infeasible, base_problem, frontier, optimise  # noqa: E402

SQL = ROOT / "sql/dashboards"
DESKS = ["RATES", "FX", "EQD", "CREDIT", "REPO"]        # fixed order: each desk keeps its colour everywhere

@asynccontextmanager
async def lifespan(_app):
    base_problem()                       # build the optimiser's matrices once, so the first what-if is fast
    yield


app = FastAPI(title="Capital optimiser API", version="1.0", lifespan=lifespan,
              description="Read-only data for the four dashboard pages, plus a live what-if optimiser.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])


def query(sql, params=None):
    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        return con.execute(sql, params or {}).df()


@lru_cache(maxsize=1)
def stored_answers():
    """Charts whose finished answer is in the data file. Only the public file has any (src/publish.py)."""
    return set(query("SELECT table_name FROM duckdb_tables() WHERE starts_with(table_name, 'answer_')")["table_name"])


def dates():
    return [d.strftime("%Y-%m-%d") for d in query("SELECT DISTINCT as_of FROM history_desk_resources ORDER BY 1")["as_of"]]


def records(df):
    df = df.copy()
    for c in df.columns:
        if str(df[c].dtype).startswith("datetime"):
            df[c] = df[c].dt.strftime("%Y-%m-%d")
    df = df.astype(object).where(df.notna(), None)
    return df.to_dict(orient="records")


def serve(chart: Chart, given: dict):
    params, valid_dates = {}, dates()
    for name in chart.params:
        value = given.get(name)
        if name == "as_of":
            value = value or valid_dates[-1]
            if value not in valid_dates:
                raise HTTPException(422, f"as_of must be one of {valid_dates}")
        elif name == "desk":
            value = (value or "ALL").upper()
            if value not in DESKS + ["ALL"]:
                raise HTTPException(422, f"desk must be one of {DESKS + ['ALL']}")
        elif name == "counterparty_id":
            if not value or not re.fullmatch(r"CP\d{3}", value):
                raise HTTPException(422, "counterparty_id looks like CP003")
        params[name] = value
    sql = (SQL / f"{chart.name}.sql").read_text(encoding="utf-8").replace("{manifest}", MANIFEST.as_posix()).replace("{raw}", MANIFEST.parent.as_posix())
    if f"answer_{chart.name}" in stored_answers():
        sql = f"SELECT * FROM answer_{chart.name}"
    df = query(sql, params)
    if chart.name == "p3_client_trades" and df.empty:
        raise HTTPException(404, f"no derivative trades for {params['counterparty_id']}")
    if given.get("format") == "csv":
        stem = "_".join([chart.name] + [str(v) for v in params.values()])
        return Response(df.to_csv(index=False), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{stem}.csv"'})
    return {"chart": chart.name, "page": chart.page, "title": chart.title, "unit": chart.unit, "note": chart.note,
            "params": params, "columns": list(df.columns), "rows": records(df)}


def route(chart: Chart):
    """One GET endpoint per chart, showing only the filters that chart takes."""
    def endpoint(**given):
        return serve(chart, given)
    described = {"as_of": "Month-end, YYYY-MM-DD (default: the valuation date)",
                 "desk": "RATES, FX, EQD, CREDIT, REPO or ALL", "counterparty_id": "Client, e.g. CP003"}
    params = [inspect.Parameter(p, inspect.Parameter.KEYWORD_ONLY, annotation=str | None,
                                default=Query(None, description=described[p])) for p in chart.params]
    params.append(inspect.Parameter("format", inspect.Parameter.KEYWORD_ONLY, annotation=Literal["json", "csv"],
                                    default=Query("json", description="json for charts, csv to download")))
    endpoint.__signature__ = inspect.Signature(params)
    endpoint.__name__ = chart.name
    app.get(f"/api/page{chart.page}/{chart.name}", summary=chart.title, tags=[f"Page {chart.page}"])(endpoint)


for c in CHARTS:
    route(c)


@app.get("/api/health", tags=["About"])
def health():
    return {"status": "ok"}


@app.get("/api/meta", tags=["About"], summary="Dates, desks and every chart's address")
def meta():
    d = dates()
    return {"as_of": d[-1], "dates": d, "desks": DESKS, "public": bool(stored_answers()),
            "charts": [{"name": c.name, "page": c.page, "title": c.title, "unit": c.unit, "params": list(c.params),
                        "path": f"/api/page{c.page}/{c.name}", "note": c.note} for c in CHARTS]}


class DeskLimits(BaseModel):
    version: Literal["linear", "diversified"] = "diversified"
    desk_bounds: dict[str, tuple[float, float]] | None = Field(
        None, description='Smallest and largest size per desk, as multiples of today, e.g. {"FX": [0.5, 1.2]}')

    @model_validator(mode="after")
    def check_bounds(self):
        for desk, (lo, hi) in (self.desk_bounds or {}).items():
            if desk not in DESKS:
                raise ValueError(f"unknown desk {desk}; desks are {DESKS}")
            if not 0 <= lo <= hi <= 3:
                raise ValueError(f"{desk}: bounds must satisfy 0 <= lower <= upper <= 3")
        return self


class WhatIf(DeskLimits):
    tier1_budget_vs_today: float = Field(1.0, ge=0.8, le=1.2, description="Tier 1 budget as a multiple of today's need")


@app.post("/api/frontier", tags=["Page 4"], summary="Most revenue at each Tier 1 budget, for these desk bounds")
def run_frontier(w: DeskLimits):
    return frontier(w.version, w.desk_bounds)


@app.post("/api/optimise", tags=["Page 4"], summary="Rerun the optimiser for a budget and desk bounds (today's book)")
def run_optimise(w: WhatIf):
    try:
        return optimise(w.version, w.tier1_budget_vs_today, w.desk_bounds)
    except Infeasible as err:
        raise HTTPException(422, str(err)) from err


DIST = ROOT / "web/dist"
if DIST.exists():                        # last, so it never hides an /api address
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
