"""Replay every calculation at each past month-end:  python run_history.py   (after run_data.py and run_calc.py)"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from history import run_history  # noqa: E402
from query import report  # noqa: E402

t = time.time()
days = run_history()
print(f"10. History: {len(days)} dates replayed in {time.time() - t:.1f}s")
for name in ("history_firm",):
    print(f"\n{name}\n{report(name).to_string(index=False)}")
