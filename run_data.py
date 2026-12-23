"""Build the whole data layer:  python run_data.py  [--refresh to download everything again]"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from clean_market import clean_market  # noqa: E402
from extract import extract  # noqa: E402
from generate import generate  # noqa: E402
from query import report  # noqa: E402
from warehouse import build_warehouse  # noqa: E402

for label, step in [("1. Extract market data", lambda: extract("--refresh" in sys.argv)),
                    ("2. Clean market data", clean_market),
                    ("3. Generate the bank", generate),
                    ("4. Load and clean in DuckDB", build_warehouse)]:
    t = time.time()
    step()
    print(f"{label:<30} done in {time.time() - t:.1f}s")
for name in ("data_quality", "desk_summary"):
    print(f"\n{name}\n{report(name).to_string(index=False)}")
