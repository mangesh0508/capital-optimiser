"""STEP 9 - How big should each desk be to earn the most, within the bank's capital?  Rules: docs/04_optimiser.md

Decision: x[d] = size of desk d as a multiple of today (1 = unchanged). Scaling a desk scales all its trades.
Goal:     maximise revenue = sum of revenue[d] x x[d]
Limits:   8.5% x RWA <= Tier 1 budget,  3% x leverage exposure <= Tier 1 budget,  each desk within its bounds

Version 1 (linear): market RWA = sum of each desk's own charge. Solved exactly by linear programming.
Version 2: market RWA for the firm as one book, so desks that offset each other get credit. Non-linear.
"""
import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import linprog, minimize

from common import WAREHOUSE, load_config
from market_risk import RWA_PER_CAPITAL, SCENARIOS, across_buckets, weighted, within_bucket

RISK_CLASSES = ("GIRR", "CSR", "EQUITY", "FX")


# ---------- inputs ----------
def load_inputs():
    """Per desk: revenue, credit RWA, own market RWA, leverage exposure, and its sensitivities."""
    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        desks = con.execute("SELECT * FROM desk_resources ORDER BY desk").df().set_index("desk")
        constants = dict(con.execute("SELECT name, value FROM ref_regulatory_constants").fetchall())
        sens = con.execute("SELECT * FROM sensitivities").df()
    return desks, constants, sens


class FirmMarketRisk:
    """Firm-wide FRTB delta charge for ANY desk sizes x, without revaluing a single trade.

    Inside a bucket, K^2 = ws' R ws with ws = W x (W: one column per desk), so K^2 = x' (W' R W) x.
    Each bucket therefore shrinks to a small desk-by-desk matrix Q, and its net sum S to a row s.
    """

    def __init__(self, sens, desks):
        self.desks, self.parts = list(desks), []
        keys = ["risk_class", "bucket", "name", "tenor", "curve"]
        ws = pd.concat([weighted(g).assign(desk=d) for d, g in sens.groupby("desk")])
        table = ws.pivot_table(index=keys, columns="desk", values="ws", aggfunc="sum").reindex(columns=self.desks).fillna(0)
        for rc in RISK_CLASSES:
            if rc not in table.index.get_level_values(0):
                continue
            block = table.loc[rc]
            buckets = list(block.index.get_level_values(0).unique())
            if {"CSR": "16", "EQUITY": "11"}.get(rc) in buckets:
                raise NotImplementedError("'other' buckets add absolute values and are not quadratic")
            for name, adjust in SCENARIOS.items():
                q, s = [], []
                for b in buckets:
                    w = block.loc[b].values                                             # factors x desks
                    factors = block.loc[b].reset_index()
                    q.append(w.T @ adjust(within_bucket(rc, b, factors)) @ w)
                    s.append(w.sum(axis=0))
                gamma = np.array([[adjust(across_buckets(rc, b, c)) for c in buckets] for b in buckets])
                np.fill_diagonal(gamma, 0)
                self.parts.append((rc, name, np.array(q), np.array(s), gamma))

    def charges(self, x):
        """Capital per (risk class, scenario), exactly as MAR21.4 would give for the scaled book."""
        out = {}
        for rc, name, q, s, gamma in self.parts:
            kb = np.sqrt(np.maximum(np.einsum("i,bij,j->b", x, q, x), 0))
            sb = s @ x
            total = kb @ kb + sb @ gamma @ sb
            if total < 0:                                                               # alternative specification
                sb = np.clip(sb, -kb, kb)
                total = kb @ kb + sb @ gamma @ sb
            out[rc, name] = np.sqrt(max(total, 0))
        return out

    def rwa(self, x):
        c = self.charges(np.asarray(x, float))
        return RWA_PER_CAPITAL * max(sum(v for (_, s), v in c.items() if s == name) for name in SCENARIOS)

    def contributions(self, x, h=1e-6):
        """Euler allocation: x[d] x (change in firm RWA per unit of x[d]). Adds up to the firm total."""
        x = np.asarray(x, float)
        grad = [(self.rwa(x + h * e) - self.rwa(x - h * e)) / (2 * h) for e in np.eye(len(x))]
        return x * np.array(grad)


# ---------- the two versions ----------
class Problem:
    def __init__(self, desks, constants, sens, cfg):
        o = cfg["optimiser"]
        self.desks, self.names = desks, list(desks.index)
        self.k_rwa, self.k_lev = constants["MIN_TIER1_TO_RWA"], constants["MIN_TIER1_TO_LEVERAGE"]
        self.today_tier1 = max(desks["rwa"].sum() * self.k_rwa, desks["leverage_exposure"].sum() * self.k_lev)
        self.budget = o["tier1_budget_vs_today"] * self.today_tier1
        self.bounds = [tuple(o["desk_scale"])] * len(desks)
        self.market = FirmMarketRisk(sens, self.names)

    def limits(self, budget):
        return budget / self.k_rwa, budget / self.k_lev                                 # max RWA, max leverage

    def linear(self, budget=None):
        """Version 1. Linear programme; HiGHS also returns each limit's shadow price."""
        d, (max_rwa, max_lev) = self.desks, self.limits(budget or self.budget)
        res = linprog(-d["revenue"].values, A_ub=np.vstack([d["rwa"].values, d["leverage_exposure"].values]),
                      b_ub=[max_rwa, max_lev], bounds=self.bounds, method="highs")
        assert res.status == 0, res.message
        return res.x, -res.ineqlin.marginals                                            # revenue per extra $1 of limit

    def diversified(self, budget=None, start=None):
        """Version 2. Same, with the firm-wide market charge. Started from version 1's answer."""
        d, (max_rwa, max_lev) = self.desks, self.limits(budget or self.budget)
        credit, lev, rev = d["credit_rwa"].values, d["leverage_exposure"].values, d["revenue"].values
        scale = rev.sum()                                                               # keeps numbers near 1
        cons = [{"type": "ineq", "fun": lambda x: (max_rwa - credit @ x - self.market.rwa(x)) / max_rwa},
                {"type": "ineq", "fun": lambda x: (max_lev - lev @ x) / max_lev}]
        # The worst-scenario rule has corners, where SLSQP can stop with a warning although it is at or near the
        # answer. So try several starts and keep the best result that respects every limit and bound.
        lo, hi = np.array(self.bounds).T
        starts = [start] if start is not None else []
        starts += [self.linear(budget)[0], np.clip(np.ones(len(rev)), lo, hi), (lo + hi) / 2]
        best = None
        for x0 in starts:
            res = minimize(lambda x: -rev @ x / scale, x0, method="SLSQP", bounds=self.bounds, constraints=cons,
                           options={"ftol": 1e-12, "maxiter": 500})
            x = np.clip(res.x, lo, hi)
            feasible = all(c["fun"](x) >= -1e-9 for c in cons)
            if feasible and (best is None or rev @ x > rev @ best):
                best = x
        if best is None:
            raise RuntimeError("no start found sizes that respect every limit")
        return best

    def usage(self, x, version):
        d = self.desks
        market = d["market_rwa"].values @ x if version == "linear" else self.market.rwa(x)
        return d["credit_rwa"].values @ x + market, d["leverage_exposure"].values @ x, d["revenue"].values @ x

    def shadow_prices(self, version, bump=0.01, x=None):
        """Extra revenue from 1% more of one limit, per $1 of that limit. Works for both versions alike.
        x: the answer already found, if any (saves solving again)."""
        if x is None:
            x = self.linear()[0] if version == "linear" else self.diversified()
        base, out = self.usage(x, version)[2], []
        for i in range(2):
            limits = list(self.limits(self.budget))
            limits[i] *= 1 + bump
            y = self._solve_with(version, limits, x)
            out.append((self.usage(y, version)[2] - base) / (limits[i] * bump / (1 + bump)))
        return np.array(out)

    def _solve_with(self, version, limits, x0):
        """Re-solve with one limit changed. The budget is fixed; only that limit moves."""
        saved = self.limits
        self.limits = lambda budget: limits
        try:
            return self.linear()[0] if version == "linear" else self.diversified(start=x0)
        finally:
            self.limits = saved


def run_optimiser():
    cfg = load_config()
    p = Problem(*load_inputs(), cfg)
    d, rows, limit_rows = p.desks, [], []
    today = np.ones(len(d))
    for version in ("linear", "diversified"):
        x = p.linear()[0] if version == "linear" else p.diversified()
        prices = p.linear()[1] if version == "linear" else p.shadow_prices(version)
        market = d["market_rwa"].values * x if version == "linear" else p.market.contributions(x)
        for i, desk in enumerate(p.names):
            rows.append((version, desk, x[i], d["revenue"].iloc[i] * x[i], d["credit_rwa"].iloc[i] * x[i], market[i],
                         d["leverage_exposure"].iloc[i] * x[i]))
        for when, scale in (("today", today), ("optimal", x)):
            rwa, lev, revenue = p.usage(scale, version)
            limit_rows += [(version, when, "RWA", rwa, p.limits(p.budget)[0], prices[0] if when == "optimal" else None, revenue),
                           (version, when, "Leverage", lev, p.limits(p.budget)[1], prices[1] if when == "optimal" else None, revenue)]
    frontier = []
    start, stop, steps = cfg["optimiser"]["frontier"]
    for f in np.linspace(start, stop, int(steps)):
        b = f * p.today_tier1
        frontier += [(f, b, "linear", p.usage(p.linear(b)[0], "linear")[2]),
                     (f, b, "diversified", p.usage(p.diversified(b), "diversified")[2])]
    alloc = pd.DataFrame(rows, columns=["version", "desk", "scale", "revenue", "credit_rwa", "market_rwa", "leverage_exposure"])
    limits = pd.DataFrame(limit_rows, columns=["version", "book", "limit_name", "used", "limit_value",
                                               "shadow_price", "revenue"])
    front = pd.DataFrame(frontier, columns=["budget_vs_today", "tier1_budget", "version", "revenue"])
    with duckdb.connect(str(WAREHOUSE)) as con:
        for name, df in (("optimiser_desks", alloc), ("optimiser_limits", limits), ("optimiser_frontier", front)):
            con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM df")
    return alloc, limits, front
