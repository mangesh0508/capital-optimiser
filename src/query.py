"""Ask the database a question.

In Python:   from query import run;  df = run("SELECT * FROM trades LIMIT 5")
A report:    python src/query.py desk_summary
Any SQL:     python src/query.py "SELECT product, count(*) FROM trades GROUP BY 1"
"""
import sys

import duckdb

from common import ROOT, WAREHOUSE

REPORTS = ROOT / "sql/reports"


def run(sql, params=None):
    """Return the result as a pandas DataFrame. Read-only, so a query can never damage the data."""
    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        return con.execute(sql, params or []).df()


def report(name):
    return run((REPORTS / f"{name}.sql").read_text(encoding="utf-8"))


if __name__ == "__main__":
    names = [p.stem for p in sorted(REPORTS.glob("*.sql"))]
    if len(sys.argv) < 2:
        sys.exit(f"{__doc__}\nReports: {', '.join(names)}")
    print((report if sys.argv[1] in names else run)(sys.argv[1]).to_string(index=False))
