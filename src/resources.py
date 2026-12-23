"""STEP 8 - Credit RWA and leverage exposure. The logic is in sql/03_credit_and_leverage.sql."""
import duckdb

from common import ROOT, WAREHOUSE


def run_resources():
    with duckdb.connect(str(WAREHOUSE)) as con:
        con.execute((ROOT / "sql/03_credit_and_leverage.sql").read_text(encoding="utf-8"))
