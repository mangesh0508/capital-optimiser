"""Run the calculations on the prepared data:  python run_calc.py   (after run_data.py)"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from exposure import run_exposure  # noqa: E402
from market_risk import run_market_risk  # noqa: E402
from optimiser import run_optimiser  # noqa: E402
from query import report  # noqa: E402
from resources import run_resources  # noqa: E402
from valuation import value_all  # noqa: E402

for label, step in [("5. Value every trade", value_all), ("6. SA-CCR exposure", run_exposure),
                    ("7. Market risk", run_market_risk), ("8. Credit and leverage", run_resources),
                    ("9. Optimiser", run_optimiser)]:
    t = time.time()
    step()
    print(f"{label:<22} done in {time.time() - t:.1f}s")
for name in ("exposure_by_desk", "market_rwa_by_desk", "credit_rwa_by_source", "leverage_components", "desk_resources",
             "optimal_allocation", "limits_and_shadow_prices", "efficient_frontier"):
    print(f"\n{name}\n{report(name).to_string(index=False)}")
