"""STEP 4 - LOAD. Put clean market data, the raw bank feed and the Basel tables into one DuckDB file."""
import duckdb

from common import CLEAN, RAW, REFERENCE, ROOT, WAREHOUSE, load_config

HISTORY_TABLES = ("book", "desk_resources", "market_rwa", "saccr_netting_sets", "credit_rwa", "leverage_exposure",
                  "optimiser_desks", "optimiser_limits", "optimiser_frontier", "netting_gross")


def build_warehouse(path=WAREHOUSE):
    with duckdb.connect(str(path)) as con:
        con.execute("CREATE OR REPLACE TABLE settings AS SELECT ?::DATE AS as_of", [load_config()["as_of"]])
        for name in ("rates", "sofr", "fx", "equity"):
            con.execute(f"""CREATE OR REPLACE TABLE {name} AS SELECT * REPLACE (date::DATE AS date)
                            FROM read_parquet('{(CLEAN / f'{name}.parquet').as_posix()}')""")
        for name in ("trades", "counterparties", "netting_sets"):
            con.execute(f"""CREATE OR REPLACE TABLE raw_{name} AS SELECT *
                            FROM read_csv('{(RAW / f'bank/{name}.csv').as_posix()}', header=true, all_varchar=true)""")
        con.execute(f"""CREATE OR REPLACE TABLE raw_trade_archive AS SELECT *
                        FROM read_csv('{(RAW / 'bank/trade_archive.csv').as_posix()}', header=true, all_varchar=true)""")
        for name in ("credit_spreads", "credit_spread_history"):
            con.execute(f"""CREATE OR REPLACE TABLE {name} AS SELECT *
                            FROM read_csv('{(RAW / f'bank/{name}.csv').as_posix()}', header=true)""")
        for name in ["valuations", "saccr_trades", "saccr_netting_sets", "sensitivities", "market_rwa", "repo_exposure",
                     "credit_rwa", "protection_sold", "leverage_exposure", "optimiser_desks", "optimiser_limits",
                     "optimiser_frontier"] + [f"history_{t}" for t in HISTORY_TABLES]:    # results from older trades must not survive
            con.execute(f"DROP TABLE IF EXISTS {name}")
        for f in sorted(REFERENCE.glob("*.csv")):
            con.execute(f"CREATE OR REPLACE TABLE ref_{f.stem} AS SELECT * FROM read_csv('{f.as_posix()}', header=true)")
        con.execute((ROOT / "sql/01_clean_bank.sql").read_text(encoding="utf-8"))


def is_complete(path=WAREHOUSE):
    """True when every step has finished. Rebuilding the data drops all results, so a half-done run is never complete."""
    if not path.exists():
        return False
    with duckdb.connect(str(path), read_only=True) as con:
        tables = {t for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    return {"trades", "optimiser_frontier"} | {f"history_{t}" for t in HISTORY_TABLES} <= tables
