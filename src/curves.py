"""Discount curves and market inputs for any date, built from the clean public data."""
from functools import lru_cache

import numpy as np
import pandas as pd

from common import CLEAN, load_config


def schedule(end, start=0.0, step=0.5):
    """Payment times counted back from `end`, and the length of each period. The first may be short."""
    n = int(np.ceil((end - start) / step - 1e-9))
    times = end - step * np.arange(n - 1, -1, -1)
    return times, np.diff(np.concatenate([[start], times]))


class Curve:
    """Zero rates, continuously compounded, interpolated in a straight line and held flat at the ends."""

    def __init__(self, times, zeros):
        self.times, self.zeros = np.asarray(times, float), np.asarray(zeros, float)

    @classmethod
    def from_par_yields(cls, tenors, yields):
        """Bootstrap: the only curve on which every par bond is worth exactly 100.

        Up to 6 months a yield is simple interest. Beyond that, bonds pay half-yearly coupons, so
        each discount factor follows from the earlier ones:  df_n = (1 - y/2 * sum(df)) / (1 + y/2)
        """
        tenors, yields = np.asarray(tenors, float), np.asarray(yields, float)
        short = tenors < 0.5
        t = list(tenors[short])
        df = list(1 / (1 + yields[short] * tenors[short]))
        grid, _ = schedule(tenors[-1])
        paid = 0.0
        for g, y in zip(grid, np.interp(grid, tenors, yields)):
            d = (1 - y / 2 * paid) / (1 + y / 2)
            paid += d
            t.append(g)
            df.append(d)
        t = np.array(t)
        return cls(t, -np.log(df) / t)

    def bumped(self, grid, i, size):
        """The same curve with only the zero rate at grid[i] moved, fading out by the neighbouring tenors."""
        t = np.union1d(self.times, grid)
        return Curve(t, np.interp(t, self.times, self.zeros) + size * np.interp(t, grid, np.eye(len(grid))[i]))

    def df(self, t):
        return np.exp(-np.interp(t, self.times, self.zeros) * t)

    def annuity(self, end, start=0.0):
        times, accrual = schedule(end, start)
        return float(np.sum(accrual * self.df(times)))

    def swap_rate(self, end, start=0.0):
        """Fixed rate at which a swap from `start` to `end` is worth nothing."""
        d0 = self.df(start) if start > 0 else 1.0
        return float((d0 - self.df(end)) / self.annuity(end, start))


class Market:
    """Everything observable on a given date. Shared by the trade generator and the valuation."""

    def __init__(self):
        self.cfg = cfg = load_config()
        r = pd.read_parquet(CLEAN / "rates.parquet")
        self.rates = {c: g.pivot(index="date", columns="tenor_years", values="rate") for c, g in r.groupby("currency")}
        self.is_par = dict(r.groupby("currency")["rate_type"].first() == "PAR")
        self.fx = pd.read_parquet(CLEAN / "fx.parquet").pivot(index="date", columns="pair", values="rate")
        e = pd.read_parquet(CLEAN / "equity.parquet")
        self.eq = e.pivot(index="date", columns="ticker", values="close").ffill()
        self.eq_adj = e.pivot(index="date", columns="ticker", values="adj_close").ffill()
        self.index_yield = cfg["index_dividend_yields"]
        self.curve = lru_cache(maxsize=None)(self._curve)
        self.vol = lru_cache(maxsize=None)(self._vol)
        self.dividend_yield = lru_cache(maxsize=None)(self._dividend_yield)

    def _curve(self, ccy, date):
        row = self.rates[ccy].loc[:date].iloc[-1].dropna()
        return (Curve.from_par_yields if self.is_par[ccy] else Curve)(row.index, row.values)

    def rate(self, ccy, date, years):
        row = self.rates[ccy].loc[:date].iloc[-1].dropna()
        return float(np.interp(years, row.index, row.values))

    def spot(self, name, date):
        table = self.fx if name in self.fx else self.eq
        return float(table[name].loc[:date].iloc[-1])

    def usd_per(self, ccy, date):
        return {"USD": lambda: 1.0, "EUR": lambda: self.spot("EURUSD", date),
                "JPY": lambda: 1 / self.spot("USDJPY", date)}[ccy]()

    def _dividend_yield(self, ticker, date):
        """Stocks: the last year's dividends, read from adjusted against unadjusted prices. Indices: assumed."""
        if ticker in self.index_yield:
            return self.index_yield[ticker]
        a, c = self.eq_adj[ticker].loc[:date].iloc[-261:], self.eq[ticker].loc[:date].iloc[-261:]
        return max(float(np.log(a.iloc[-1] / a.iloc[0]) - np.log(c.iloc[-1] / c.iloc[0])), 0.0)

    def _vol(self, name, date, ccy=None):
        """Last year's realised volatility. Prices: % a year. Rates (name = tenor, with ccy): absolute a year."""
        if ccy:
            move = self.rates[ccy][name].loc[:date].iloc[-261:].diff()
        else:
            move = np.log((self.fx if name in self.fx else self.eq)[name].loc[:date].iloc[-261:]).diff()
        return float(move[move != 0].std() * np.sqrt(252))      # unchanged = holiday carried forward

    def forward(self, name, date, years):
        """Price agreed today for delivery in `years`: spot grown at one rate, less what the asset pays."""
        if name in self.fx:
            base, quote = name[:3], name[3:]
            return self.spot(name, date) * self.curve(base, date).df(years) / self.curve(quote, date).df(years)
        ccy = self.cfg["equities"][name][0]
        return self.spot(name, date) * np.exp(-self.dividend_yield(name, date) * years) / self.curve(ccy, date).df(years)
