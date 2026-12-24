"""The endpoints that calculate: rerun the optimiser in memory for a chosen budget and desk bounds.
They read today's inputs once, and never write anything."""
import copy
import time
from functools import lru_cache

import numpy as np

from common import load_config
from optimiser import Problem, load_inputs


class Infeasible(ValueError):
    """No desk sizes inside the bounds fit within the budget."""


@lru_cache(maxsize=1)
def base_problem():
    return Problem(*load_inputs(), load_config())


def problem(budget_vs_today, bounds):
    p = copy.copy(base_problem())                     # the copy gets its own budget and bounds; inputs are shared
    p.budget = budget_vs_today * p.today_tier1
    p.bounds = [tuple(bounds.get(d, p.bounds[i])) for i, d in enumerate(p.names)] if bounds else list(p.bounds)
    return p


@lru_cache(maxsize=256)                               # the same question again costs nothing
def _frontier(version, key):
    """Most revenue at each Tier 1 budget, for these bounds. Budgets too small for the bounds are left out."""
    bounds = dict(key)
    p, points = problem(1.0, bounds), []
    start, stop, steps = load_config()["optimiser"]["frontier"]
    for f in np.linspace(start, stop, int(steps)):
        budget = f * p.today_tier1
        try:
            x = p.linear(budget)[0] if version == "linear" else p.diversified(budget)
        except (AssertionError, RuntimeError):
            continue
        points.append(dict(budget_vs_today=round(float(f), 6), tier1_budget=float(budget),
                           revenue=float(p.usage(x, version)[2])))
    return dict(version=version, points=points)


@lru_cache(maxsize=1024)
def _optimise(version, budget_vs_today, key):
    bounds = dict(key)
    started = time.perf_counter()
    p = problem(budget_vs_today, bounds)
    try:
        if version == "linear":
            x, prices = p.linear()
        else:
            x = p.diversified()
            prices = p.shadow_prices(version, x=x)
    except (AssertionError, RuntimeError) as err:
        raise Infeasible("No desk sizes within these bounds fit inside the Tier 1 budget.") from err

    d, today = p.desks, np.ones(len(p.names))
    max_rwa, max_lev = p.limits(p.budget)
    rwa0, lev0, rev0 = p.usage(today, version)
    rwa1, lev1, rev1 = p.usage(x, version)
    if version == "linear":
        market0, market1 = d["market_rwa"].values, d["market_rwa"].values * x
    else:
        market0, market1 = p.market.contributions(today), p.market.contributions(x)
    desks = [dict(desk=n, lower=p.bounds[i][0], upper=p.bounds[i][1], scale=float(x[i]),
                  revenue_today=float(d["revenue"].iloc[i]), revenue=float(d["revenue"].iloc[i] * x[i]),
                  credit_rwa=float(d["credit_rwa"].iloc[i] * x[i]),
                  market_rwa_today=float(market0[i]), market_rwa=float(market1[i]),
                  leverage_exposure=float(d["leverage_exposure"].iloc[i] * x[i]))
             for i, n in enumerate(p.names)]
    limits = [dict(limit_name="RWA", used_today=float(rwa0), used=float(rwa1), limit_value=float(max_rwa),
                   share_used=float(rwa1 / max_rwa), shadow_price=float(prices[0])),
              dict(limit_name="Leverage", used_today=float(lev0), used=float(lev1), limit_value=float(max_lev),
                   share_used=float(lev1 / max_lev), shadow_price=float(prices[1]))]
    return dict(
        version=version, budget_vs_today=budget_vs_today,
        tier1_today=float(p.today_tier1), tier1_budget=float(p.budget),
        revenue_today=float(rev0), revenue=float(rev1),
        return_on_tier1_today=float(rev0 / p.today_tier1), return_on_tier1=float(rev1 / p.budget),
        # one more dollar of Tier 1 raises the RWA limit by 1/8.5% and the leverage limit by 1/3%
        tier1_shadow_price=float(prices[0] / p.k_rwa + prices[1] / p.k_lev),
        desks=desks, limits=limits, elapsed_ms=round(1000 * (time.perf_counter() - started)))


def as_key(bounds):
    return tuple(sorted((desk, tuple(b)) for desk, b in (bounds or {}).items()))


def frontier(version="diversified", bounds=None):
    return _frontier(version, as_key(bounds))


def optimise(version="diversified", budget_vs_today=1.0, bounds=None):
    return _optimise(version, budget_vs_today, as_key(bounds))
