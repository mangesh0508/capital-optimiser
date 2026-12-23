"""STEP 10 - THE HISTORY. Replay steps 5 to 9 at each past month-end, with exactly the same code.

For each date: copy the warehouse, put that date's book and credit spreads in the copy, run the steps
there in a separate process (pointed at the copy and the date), and keep the results with an as_of column.
"""
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import pandas as pd

from common import ROOT, WAREHOUSE, load_config
from generate import history_dates
from warehouse import HISTORY_TABLES

HISTORY = ROOT / "data/history"
BOOK = """SELECT desk, product, count(*) AS trades, sum(notional_usd) AS notional_usd, sum(value_usd) AS value_usd,
                 sum(annual_revenue_usd) AS revenue FROM v_positions JOIN valuations USING (trade_id) GROUP BY ALL"""
# Per netting set: trade values where positive before netting, and the net value (for the exposure waterfall)
NETTING = """SELECT netting_set_id, sum(greatest(value, 0)) AS gross_positive_value, sum(value) AS net_value
             FROM saccr_trades GROUP BY netting_set_id"""
SUMMARIES = {"book": BOOK, "netting_gross": NETTING}


def prepare(day):
    """A copy of the warehouse holding the book and the spreads of `day`."""
    folder = HISTORY / f"{day:%Y-%m-%d}"
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / "warehouse.duckdb"
    shutil.copyfile(WAREHOUSE, copy)
    with duckdb.connect(str(copy)) as con:
        con.execute("UPDATE settings SET as_of = ?", [day.date()])
        con.execute("CREATE OR REPLACE TABLE trades AS SELECT * FROM book_on(?::DATE) ORDER BY trade_id", [day.date()])
        con.execute("""CREATE OR REPLACE TABLE credit_spreads AS
                       SELECT entity, spread FROM credit_spread_history WHERE date = ?""", [day.date()])
    return folder, copy


def replay(day):
    folder, copy = prepare(day)
    env = dict(os.environ, CAPOPT_WAREHOUSE=str(copy), CAPOPT_AS_OF=f"{day:%Y-%m-%d}")
    done = subprocess.run([sys.executable, str(Path(__file__)), "--steps", str(folder)], env=env,
                          capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"{day:%Y-%m-%d}: {done.stderr[-2000:]}")
    copy.unlink()
    return day


def run_steps(folder):
    """Inside the separate process: steps 5 to 9 on the copy, then save what the dashboards need."""
    from exposure import run_exposure
    from market_risk import run_market_risk
    from optimiser import run_optimiser
    from resources import run_resources
    from valuation import value_all
    for step in (value_all, run_exposure, run_market_risk, run_resources, run_optimiser):
        step()
    with duckdb.connect(os.environ["CAPOPT_WAREHOUSE"]) as con:
        for name in HISTORY_TABLES:
            sql = SUMMARIES.get(name, f"SELECT * FROM {name}")
            con.execute(f"COPY ({sql}) TO '{(Path(folder) / f'{name}.parquet').as_posix()}' (FORMAT parquet)")


def run_history(workers=6):
    days = history_dates(load_config())
    with ThreadPoolExecutor(workers) as pool:       # each date runs in its own process
        list(pool.map(replay, days))
    with duckdb.connect(str(WAREHOUSE)) as con:
        for name in HISTORY_TABLES:
            con.execute(f"""CREATE OR REPLACE TABLE history_{name} AS
                SELECT strptime(regexp_extract(filename, '(\\d{{4}}-\\d{{2}}-\\d{{2}})', 1), '%Y-%m-%d')::DATE AS as_of,
                       * EXCLUDE (filename)
                FROM read_parquet('{HISTORY.as_posix()}/*/{name}.parquet', filename = true, union_by_name = true)""")
    return days


if __name__ == "__main__" and "--steps" in sys.argv:
    run_steps(sys.argv[sys.argv.index("--steps") + 1])
