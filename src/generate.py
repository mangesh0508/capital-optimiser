"""STEP 3 - GENERATE THE BANK. Synthetic counterparties, netting sets and trades.

No real bank publishes its trades, so these are simulated. Strikes and fixed rates come from the
REAL market on each trade date, so gains and losses later on are driven by real market moves.

Direction: LONG gains when the main risk factor rises (rate, FX spot, share price, credit spread),
SHORT gains when it falls. For options, bonds and loans LONG simply means "we own it".
"""
import numpy as np
import pandas as pd

from common import RAW, load_config
from curves import Market

RATINGS = ["AAA", "AA", "A", "BBB", "BB", "B", "CCC"]
SECTORS = {"FINANCIALS": (3, 11), "INDUSTRIALS": (4, 12), "CONSUMER": (5, 13),
           "TECHNOLOGY": (6, 14), "HEALTHCARE_UTILITIES": (7, 15)}      # FRTB buckets: (IG, HY), MAR21.51
TENORS = {"IRS": [1, 2, 3, 5, 7, 10, 20, 30], "SWAPTION": [2, 5, 10], "GOVT_BOND": [2, 5, 10, 30],
          "FX_FORWARD": [.25, .5, 1, 2], "FX_OPTION": [.25, .5, 1], "EQ_FORWARD": [.5, 1, 2],
          "CASH_EQUITY": [1],   # no maturity; only sets how long ago it was bought
          "EQ_OPTION": [.25, .5, 1, 2], "CDS_SINGLE": [1, 3, 5, 7], "CDS_INDEX": [5],
          "CORP_BOND": [3, 5, 7, 10], "LOAN_COMMITMENT": [1, 3, 5],
          "REVERSE_REPO": [1 / 52, 1 / 12, .25, .5], "REPO": [1 / 52, 1 / 12, .25, .5]}


def make_counterparties(cfg, rng):
    n = cfg["counterparties"]
    kind = rng.choice(["BANK", "CORPORATE", "SOVEREIGN"], n, p=[.45, .47, .08])
    p = {"BANK": [.02, .23, .45, .22, .06, .02, 0], "CORPORATE": [.02, .08, .25, .35, .18, .1, .02],
         "SOVEREIGN": [.35, .35, .2, .1, 0, 0, 0]}
    rows = []
    for i, k in enumerate(kind, 1):
        rating = str(rng.choice(RATINGS, p=p[k]))
        if k == "CORPORATE" and rng.random() < .1:
            rating = "NR"
        rows.append({"counterparty_id": f"CP{i:03d}", "name": f"{k.title()} {i:03d}", "counterparty_type": str(k),
                     "rating": rating, "region": str(rng.choice(["AMERICAS", "EMEA", "JAPAN", "ASIA_EX_JAPAN"]))})
    return pd.DataFrame(rows)


def make_netting_sets(cpty, rng):
    """One legal netting set per counterparty and desk, so each desk can be scaled independently later."""
    rows = []
    for c in cpty.itertuples():
        for desk in ["RATES", "FX", "EQD", "CREDIT", "REPO"]:
            margined = bool(rng.random() < {"BANK": .9, "CORPORATE": .4, "SOVEREIGN": .3}[c.counterparty_type])
            rows.append({"netting_set_id": f"{c.counterparty_id}-{desk}", "counterparty_id": c.counterparty_id, "desk": desk,
                         "is_margined": margined,
                         "threshold_usd": float(rng.choice([0, 1e6, 5e6, 10e6])) if margined else 0.0,
                         "min_transfer_usd": float(rng.choice([1e5, 5e5])) if margined else 0.0,
                         "initial_margin_usd": float(rng.choice([0, 0, 2e6, 5e6])) if margined else 0.0})
    return pd.DataFrame(rows)


def make_trades(cfg, cpty, rng):
    mkt, as_of, rows = Market(), pd.Timestamp(cfg["as_of"]), []
    pick = lambda options, p=None: options[rng.choice(len(options), p=p)]
    for product, (count, desk, median_musd, bps) in cfg["products"].items():
        for _ in range(count):
            tenor = float(pick(TENORS[product]))
            # Traded some time ago, but still alive on the valuation date
            age_days = rng.uniform(0, max_age(tenor) * 365)
            trade = max(as_of - pd.Timedelta(days=int(age_days)), pd.Timestamp(cfg["history_start"]))
            trade = trade if trade.weekday() < 5 else trade - pd.Timedelta(days=trade.weekday() - 4)
            mat = max(trade + pd.Timedelta(days=round(tenor * 365.25)), as_of + pd.Timedelta(days=1))
            rows.append(make_trade(product, desk, median_musd, bps, tenor, trade, mat, mkt, cfg, cpty, rng))
    df = pd.DataFrame(rows).sample(frac=1, random_state=cfg["seed"]).reset_index(drop=True)
    df.insert(0, "trade_id", [f"T{i:05d}" for i in range(1, len(df) + 1)])
    df.insert(1, "version", 1)
    return df


def max_age(tenor):
    """The book only shows a trade until 95% of its life has passed, and for at most 5 years.
    The history applies the same rule at every date, so that all snapshots are drawn alike."""
    return min(tenor * .95, 5)


def make_trade(product, desk, median_musd, bps, tenor, trade, mat, mkt, cfg, cpty, rng):
    """One trade, struck off the real market on its trade date."""
    tickers = cfg["equities"]
    pick = lambda options, p=None: options[rng.choice(len(options), p=p)]
    t = dict(product=product, desk=desk, trade_date=trade, maturity_date=mat, underlying_end_date=pd.NaT,
             direction=pick(["LONG", "SHORT"]), currency="USD", underlying=None, strike=np.nan,
             quantity=np.nan, option_type=None, reference_rating=None, frtb_bucket=None,
             collateral_type=None, collateral_rating=None, collateral_maturity_years=np.nan,
             collateral_value=np.nan)
    size_usd = median_musd * 1e6 * rng.lognormal(0, .8)

    if product in ("IRS", "SWAPTION", "GOVT_BOND", "REVERSE_REPO", "REPO"):
        t["currency"] = pick(["USD", "EUR", "JPY"], [.5, .25, .25])
    ccy = t["currency"]
    if product == "IRS":
        t.update(underlying=f"{ccy}_SWAP", strike=mkt.curve(ccy, trade).swap_rate(tenor) + rng.normal(0, .0010))
    elif product == "SWAPTION":
        swap = pick([5, 10])
        t.update(underlying=f"{ccy}_SWAP", option_type=pick(["CALL", "PUT"]),
                 underlying_end_date=mat + pd.Timedelta(days=round(swap * 365.25)),
                 strike=mkt.curve(ccy, trade).swap_rate(tenor + swap, tenor) + rng.normal(0, .0040))
    elif product == "GOVT_BOND":
        t.update(underlying=f"{ccy}_GOVT", direction=pick(["LONG", "SHORT"], [.7, .3]),
                 reference_rating={"USD": "AA", "EUR": "AAA", "JPY": "A"}[ccy], frtb_bucket=1,
                 strike=max(round(mkt.curve(ccy, trade).swap_rate(tenor) * 800) / 800, .001))   # coupon, nearest 1/8%
    elif product.startswith("FX_"):
        pair = pick(["EURUSD", "USDJPY", "EURJPY"], [.45, .4, .15])
        base = pair[:3]
        fwd = mkt.forward(pair, trade, tenor)
        t.update(underlying=pair, currency=base, strike=fwd * (1 + rng.normal(0, .002)))
        if product == "FX_OPTION":
            t.update(option_type=pick(["CALL", "PUT"]), strike=fwd * (1 + rng.normal(0, .04)))
    elif desk == "EQD":
        name = pick(list(tickers), [.18, .1, .12] + [.6 / 9] * 9)
        ccy, _, bucket = tickers[name]
        spot = mkt.eq.loc[:trade, name].iloc[-1]
        qty = round(size_usd / mkt.usd_per(ccy, trade) / spot)
        t.update(underlying=name, currency=ccy, quantity=float(qty), strike=spot, frtb_bucket=bucket)
        if product == "EQ_FORWARD":
            t["strike"] = mkt.forward(name, trade, tenor)
        if product == "EQ_OPTION":
            t.update(option_type=pick(["CALL", "PUT"]), strike=spot * (1 + rng.normal(0, .08)))
        if product == "CASH_EQUITY":
            t.update(maturity_date=pd.NaT, direction=pick(["LONG", "SHORT"], [.7, .3]))
    elif product == "CDS_INDEX":
        grade = pick(["IG", "SG"], [.7, .3])
        t.update(underlying=f"{grade}_INDEX", reference_rating=grade, frtb_bucket=17 if grade == "IG" else 18,
                 strike=.01 if grade == "IG" else .05)
    elif product in ("CDS_SINGLE", "CORP_BOND"):
        rating = str(rng.choice(RATINGS, p=[.03, .1, .3, .35, .13, .07, .02]))
        sector = pick(list(SECTORS))
        spread = cfg["credit_spreads"][rating]
        t.update(underlying=f"{sector}_{rating}_{rng.integers(1, 6)}", reference_rating=rating,
                 frtb_bucket=SECTORS[sector][rating in ("BB", "B", "CCC")],
                 strike=spread * rng.lognormal(0, .2))
        if product == "CORP_BOND":
            t.update(direction=pick(["LONG", "SHORT"], [.8, .2]), strike=mkt.curve("USD", trade).swap_rate(tenor) + t["strike"])
    elif product == "LOAN_COMMITMENT":
        t.update(direction="LONG", underlying="UNDRAWN_COMMITMENT")
    if desk == "REPO":
        sov = rng.random() < .8
        t.update(direction="LONG" if product == "REVERSE_REPO" else "SHORT",
                 underlying="GOVT_COLLATERAL" if sov else "CORP_COLLATERAL",
                 collateral_type="SOVEREIGN" if sov else "OTHER",
                 collateral_rating={"USD": "AA", "EUR": "AAA", "JPY": "A"}[ccy] if sov else pick(["AA", "A", "BBB"]),
                 collateral_maturity_years=float(pick([2, 5, 10, 30])),
                 strike=mkt.rate(ccy, trade, tenor) + rng.normal(0, .0005))

    local = size_usd / mkt.usd_per(t["currency"], trade)
    t["notional"] = round(t["quantity"] * mkt.eq.loc[:trade, t["underlying"]].iloc[-1], 2) if desk == "EQD" \
        else float(round(local, -4 if t["currency"] != "JPY" else -6))
    if desk == "REPO":  # we lend less than the collateral is worth, and vice versa
        t["collateral_value"] = round(t["notional"] * (1 + rng.normal(.02, .02)), 2)
    own_inventory = product in ("GOVT_BOND", "CORP_BOND", "CASH_EQUITY")
    t["counterparty_id"] = None if own_inventory else pick(list(cpty["counterparty_id"]))
    t["revenue_bps"] = round(bps * rng.lognormal(0, .3), 4)
    return t


def make_trade_archive(cfg, cpty, history_from):
    """Trades that are not in today's book but were in some month-end book since `history_from`:
    trades that have matured, and long trades older than the 5 years the book shows.

    Steady state: if a desk books `rate` trades a year of one tenor, and each is shown for `max_age`
    years, the book holds rate x max_age of them. Today's book gives the count, so rate = count / max_age.
    """
    rng = np.random.default_rng(cfg["seed"] + 2)          # separate stream: today's trades stay identical
    mkt, as_of, rows = Market(), pd.Timestamp(cfg["as_of"]), []
    start = pd.Timestamp(history_from)
    for product, (count, desk, median_musd, bps) in cfg["products"].items():
        for tenor in TENORS[product]:
            age = max_age(tenor)
            rate = count / len(TENORS[product]) / age
            first, last = (start - pd.Timedelta(days=age * 365)).normalize(), (as_of - pd.Timedelta(days=age * 365)).normalize()
            for _ in range(rng.poisson(rate * (last - first).days / 365)):
                trade = first + pd.Timedelta(days=int(rng.uniform(0, (last - first).days)))
                trade = trade if trade.weekday() < 5 else trade - pd.Timedelta(days=trade.weekday() - 4)
                mat = trade + pd.Timedelta(days=round(tenor * 365.25))
                t = make_trade(product, desk, median_musd, bps, float(tenor), trade, mat, mkt, cfg, cpty, rng)
                if product == "CASH_EQUITY":
                    t["maturity_date"] = mat                  # date the position was sold
                rows.append(t)
    df = pd.DataFrame(rows).sort_values("trade_date").reset_index(drop=True)
    df.insert(0, "trade_id", [f"A{i:05d}" for i in range(1, len(df) + 1)])
    df.insert(1, "version", 1)
    return df


def make_spread_history(cfg, spreads, dates):
    """Each issuer's spread at each month-end, ending exactly at today's. ASSUMED: no free public source.
    A market factor (8% a month), a rating factor (5%) and the issuer's own part (4%), as random walks back from today."""
    rng = np.random.default_rng(cfg["seed"] + 3)
    dates = sorted(pd.Timestamp(d) for d in dates)[::-1]          # walk backwards from today
    walk = lambda vol, n: np.concatenate([[0], np.cumsum(rng.normal(0, vol, n - 1))])
    market = walk(.08, len(dates))
    rating = {r: walk(.05, len(dates)) for r in RATINGS + ["IG", "SG"]}
    rows = []
    for e in spreads.itertuples():
        r = e.entity.split("_")[0] if e.entity.endswith("INDEX") else e.entity.split("_")[-2]
        own = walk(.04, len(dates)) if not e.entity.endswith("INDEX") else np.zeros(len(dates))
        level = e.spread * np.exp(market + rating[r] + own)
        rows += [(d, e.entity, s) for d, s in zip(dates, level)]
    return pd.DataFrame(rows, columns=["date", "entity", "spread"]).sort_values(["date", "entity"])


def make_credit_spreads(cfg):
    """Today's spread for every issuer. Real single-name spreads are not public, so these are ASSUMED."""
    rng = np.random.default_rng(cfg["seed"] + 1)          # separate stream: leaves the trades unchanged
    rows = [(f"{s}_{r}_{i}", cfg["credit_spreads"][r] * rng.lognormal(0, .25))
            for s in SECTORS for r in RATINGS for i in range(1, 6)]
    rows += [(f"{g}_INDEX", cfg["credit_spreads"][f"{g}_INDEX"]) for g in ("IG", "SG")]
    return pd.DataFrame(rows, columns=["entity", "spread"])


def add_faults(truth, cpty, cfg, rng):
    """Turn the perfect trade list into a realistic messy feed. Everything becomes text, as in a CSV export."""
    f, d = cfg["faults"], truth.copy()
    for c in ("trade_date", "maturity_date", "underlying_end_date"):
        d[c] = d[c].dt.strftime("%Y-%m-%d")
    d["notional"] = d["notional"].map(lambda x: f"{x:.2f}")
    d = d.astype(object).where(d.notna(), None)

    def some(n, pool=None):
        return rng.choice(pool if pool is not None else d.index, n, replace=False)

    for i in some(f["messy_currency"]):
        d.at[i, "currency"] = str(rng.choice([" {} ", "{} ", "{}"])).format(d.at[i, "currency"].lower())
    for i in some(f["notional_with_commas"]):
        d.at[i, "notional"] = f"{float(d.at[i, 'notional']):,.2f}"
    for i in some(f["day_first_dates"], d.index[d["maturity_date"].notna()]):
        for c in ("trade_date", "maturity_date"):
            d.at[i, c] = pd.Timestamp(d.at[i, c]).strftime("%d/%m/%Y")

    # Unusable rows are EXTRA records, so the good trades stay complete and we can check the result exactly
    bad, dated = [], d.index[truth["maturity_date"].notna() & truth["counterparty_id"].notna()]
    for fault in ("missing_notional", "negative_notional", "maturity_before_trade", "unknown_counterparty", "already_matured"):
        b = d.loc[some(f[fault], dated)].copy()
        if fault == "missing_notional":
            b["notional"] = None
        elif fault == "negative_notional":
            b["notional"] = b["notional"].map(lambda x: "-" + x)
        elif fault == "unknown_counterparty":
            b["counterparty_id"] = "CP999"
        elif fault == "maturity_before_trade":
            b["trade_date"], b["maturity_date"] = "2026-06-01", "2026-05-01"
        else:
            b["trade_date"], b["maturity_date"] = "2025-01-15", "2026-01-15"
        bad.append(b)
    bad = pd.concat(bad)
    bad["trade_id"] = [f"X{i:05d}" for i in range(1, len(bad) + 1)]

    amended = some(f["superseded_version"])       # same trade booked twice: version 2 is the correct one
    old = d.loc[amended].copy()
    old["notional"] = old["notional"].map(lambda x: f"{float(x.replace(',', '')) * 1.1:.2f}")
    d.loc[amended, "version"] = 2
    dup = d.loc[some(f["exact_duplicate"])]
    feed = pd.concat([d, bad, old, dup]).sample(frac=1, random_state=cfg["seed"])

    c = cpty.copy()                               # ratings typed inconsistently
    messy = rng.choice(c.index, 12, replace=False)
    c.loc[messy, "rating"] = c.loc[messy, "rating"].map(lambda r: f" {r.lower()}")
    c.loc[c["rating"].str.strip().str.upper() == "NR", "rating"] = None
    return feed, c


def history_dates(cfg):
    """The last business day of each of the past 12 months, then the valuation date."""
    as_of = pd.Timestamp(cfg["as_of"])
    ends = pd.date_range(as_of - pd.DateOffset(months=cfg["history_months"]), as_of, freq="BME")
    return [d for d in ends if d < as_of][-cfg["history_months"]:] + [as_of]


def generate():
    cfg = load_config()
    rng = np.random.default_rng(cfg["seed"])
    cpty = make_counterparties(cfg, rng)
    nets = make_netting_sets(cpty, rng)
    truth = make_trades(cfg, cpty, rng)
    truth.loc[truth["counterparty_id"].notna(), "netting_set_id"] = truth["counterparty_id"] + "-" + truth["desk"]
    feed, messy_cpty = add_faults(truth.drop(columns="netting_set_id"), cpty, cfg, rng)
    out = RAW / "bank"
    out.mkdir(parents=True, exist_ok=True)
    feed.to_csv(out / "trades.csv", index=False)
    messy_cpty.to_csv(out / "counterparties.csv", index=False)
    nets.to_csv(out / "netting_sets.csv", index=False)
    make_credit_spreads(cfg).to_csv(out / "credit_spreads.csv", index=False)
    archive = make_trade_archive(cfg, cpty, history_dates(cfg)[0])
    archive.loc[archive["counterparty_id"].notna(), "netting_set_id"] = archive["counterparty_id"] + "-" + archive["desk"]
    archive.drop(columns="netting_set_id").to_csv(out / "trade_archive.csv", index=False)
    spreads = pd.read_csv(out / "credit_spreads.csv")
    make_spread_history(cfg, spreads, history_dates(cfg)).to_csv(out / "credit_spread_history.csv", index=False)
    truth.to_parquet(out / "_answer_key_trades.parquet", index=False)   # only the tests read these two
    cpty.to_parquet(out / "_answer_key_counterparties.parquet", index=False)
    return feed, truth
