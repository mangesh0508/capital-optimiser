"""Pricing formulas. Each returns today's value of ONE unit held LONG, in the payment currency.

Plain functions with no data access, so each can be checked by hand or against another library.
"""
import numpy as np
from scipy.stats import norm

from curves import schedule


def swap(curve, fixed_rate, end):
    """Pay fixed, receive floating, per 1 of notional: floating leg (1 - df) minus fixed leg."""
    return 1 - curve.df(end) - fixed_rate * curve.annuity(end)


def bond(curve, coupon, end, spread=0.0):
    """Half-yearly coupons plus 1 at maturity, discounted at the curve plus a credit spread."""
    times, _ = schedule(end)
    d = curve.df(times) * np.exp(-spread * times)
    return float(np.sum(coupon / 2 * d) + d[-1])


def black(forward, strike, vol, expiry, df, call):
    """Black-Scholes, written on the forward. Used for FX and equity options."""
    s = vol * np.sqrt(expiry)
    d1 = np.log(forward / strike) / s + s / 2
    w = 1 if call else -1
    return float(df * w * (forward * norm.cdf(w * d1) - strike * norm.cdf(w * (d1 - s))))


def swaption(curve, strike, vol, expiry, end, payer):
    """Option to enter a swap. Normal (Bachelier) model, as rates can be near zero or negative."""
    f, s, w = curve.swap_rate(end, expiry), vol * np.sqrt(expiry), 1 if payer else -1
    d = w * (f - strike) / s
    return float(curve.annuity(end, expiry) * (w * (f - strike) * norm.cdf(d) + s * norm.pdf(d)))


def cds(curve, contract_spread, market_spread, end, recovery=0.4):
    """Protection buyer: (market spread - spread we pay) x risky annuity. Exactly zero at the market spread.

    The risky annuity is today's value of paying 1 a year until maturity or default, whichever is first.
    Chance of survival uses a default rate of spread / (1 - recovery). Defaults are assumed to happen
    halfway through a quarter, when half that quarter's premium is still owed.
    """
    times, accrual = schedule(end, step=0.25)
    alive = np.exp(-market_spread / (1 - recovery) * np.concatenate([[0.0], times]))
    default = alive[:-1] - alive[1:]
    risky_annuity = np.sum(accrual * (alive[1:] * curve.df(times) + default / 2 * curve.df(times - accrual / 2)))
    return float((market_spread - contract_spread) * risky_annuity)
