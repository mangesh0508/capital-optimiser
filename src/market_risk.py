"""STEP 7 - Market risk RWA: how much could the trading book lose if markets move against us?

FRTB standardised approach, delta part (MAR21). Rules: docs/03_rwa_and_leverage.md.
1. Sensitivity: move one market input slightly, revalue, record the change.
2. Weight it by Basel's assumed stress for that input.
3. Combine with Basel's correlations, under three correlation scenarios. The worst one counts.
"""
import copy

import duckdb
import numpy as np
import pandas as pd

from common import REFERENCE, WAREHOUSE, load_config
from curves import Market
from valuation import value_trade

GIRR_TENORS = np.array([.25, .5, 1, 2, 3, 5, 10, 15, 20, 30])
CSR_TENORS = np.array([.5, 1, 3, 5, 10])
BP, PCT = 0.0001, 0.01
NOT_TRADING_BOOK = {"REPO", "REVERSE_REPO", "LOAN_COMMITMENT"}      # held to maturity: credit risk only
CASH = {"GOVT_BOND", "CORP_BOND", "CASH_EQUITY"}
RWA_PER_CAPITAL = 12.5                                              # 1 / 8%


# ---------- 1. sensitivities ----------
def shocked(mkt, curves=None, spots=None):
    """A copy of the market with some curves replaced, or some prices multiplied."""
    m = copy.copy(mkt)
    if curves:
        m.curve = lambda ccy, date: curves.get(ccy) or mkt.curve(ccy, date)
    if spots:
        m.spot = lambda name, date: mkt.spot(name, date) * spots.get(name, 1.0)
    return m


def fx_shock(mkt, ccy):
    """One currency gains 1% against everything else."""
    return shocked(mkt, spots={p: (1 + PCT) if p[:3] == ccy else 1 / (1 + PCT)
                               for p in mkt.fx.columns if ccy in (p[:3], p[3:])})


def sensitivities(trades, mkt, date, spreads):
    """One row per trade and market input: the change in USD value per unit move (MAR21.19-21.24)."""
    date, out = pd.Timestamp(date), []
    ccys = ["USD", "EUR", "JPY"]
    rate = {(c, i): shocked(mkt, curves={c: mkt.curve(c, date).bumped(GIRR_TENORS, i, BP)})
            for c in ccys for i in range(len(GIRR_TENORS))}
    fx = {c: fx_shock(mkt, c) for c in ccys[1:]}
    equity = {k: shocked(mkt, spots={k: 1 + PCT}) for k in mkt.cfg["equities"]}

    def usd(t, m, s=spreads):
        value, ccy, _, _ = value_trade(t, m, date, s)
        return value * m.usd_per(ccy, date)

    for t in trades.itertuples():
        base, p = usd(t, mkt), t.product
        last = max((d - date).days for d in (t.maturity_date, t.underlying_end_date) if pd.notna(d)) / 365.25 \
            if pd.notna(t.maturity_date) else 0

        def add(risk_class, bucket, name, tenor, curve, value):
            if value:
                out.append((t.trade_id, t.desk, risk_class, str(bucket), name, tenor, curve, value))

        for c in ((t.underlying[:3], t.underlying[3:]) if p.startswith("FX_") else (t.currency,)):
            for i, tenor in enumerate(GIRR_TENORS):
                if i and GIRR_TENORS[i - 1] >= last:          # no cash flows this far out
                    break
                add("GIRR", c, c, tenor, "RATES", (usd(t, rate[c, i]) - base) / BP)
        if p.startswith("EQ_") or p == "CASH_EQUITY":
            add("EQUITY", t.frtb_bucket, t.underlying, 0.0, "SPOT", (usd(t, equity[t.underlying]) - base) / PCT)
        if p in ("CDS_SINGLE", "CDS_INDEX", "CORP_BOND", "GOVT_BOND"):
            up = {t.underlying: spreads.get(t.underlying, 0.0) + BP}
            cs01 = (usd(t, mkt, up) - base) / BP
            # Our spreads are flat per issuer, so the move is placed at the maturity, shared between two tenors
            for j, tenor in enumerate(CSR_TENORS):
                weight = np.interp(last, CSR_TENORS, np.eye(len(CSR_TENORS))[j])
                add("CSR", t.frtb_bucket, t.underlying, tenor, "CDS" if p.startswith("CDS") else "BOND", cs01 * weight)
        if p not in CASH:                                     # cash positions are funded in their own currency
            for c in fx:
                add("FX", c, c, 0.0, "SPOT", (usd(t, fx[c]) - base) / PCT)
    return pd.DataFrame(out, columns=["trade_id", "desk", "risk_class", "bucket", "name", "tenor", "curve", "sensitivity"])


# ---------- 2. risk weights ----------
def weighted(sens):
    """Net equal inputs, then multiply by the risk weight. Main currencies get weight / sqrt(2) (MAR21.44, 21.88)."""
    w = pd.read_csv(REFERENCE / "frtb_delta_weights.csv").astype({"bucket": str})
    weight = {(r.risk_class, r.bucket): r.risk_weight for r in w.itertuples()}
    net = sens.groupby(["risk_class", "bucket", "name", "tenor", "curve"], as_index=False)["sensitivity"].sum()
    keys = {"GIRR": lambda r: f"{r.tenor:g}", "FX": lambda r: "ALL"}
    net["risk_weight"] = [weight[r.risk_class, keys.get(r.risk_class, lambda r: r.bucket)(r)]
                          / (np.sqrt(2) if r.risk_class in ("GIRR", "FX") else 1) for r in net.itertuples()]
    net["ws"] = net["sensitivity"] * net["risk_weight"]
    return net


# ---------- 3. aggregation ----------
def within_bucket(risk_class, bucket, g):
    """Correlation between every pair of inputs in one bucket."""
    same = lambda c: np.equal.outer(g[c].to_numpy(object), g[c].to_numpy(object)).astype(bool)   # noqa: E731
    if risk_class == "GIRR":                                                                # MAR21.46
        t = g["tenor"].values
        return np.maximum(np.exp(-0.03 * np.abs(t[:, None] - t) / np.minimum(t[:, None], t)), 0.4)
    if risk_class == "CSR":                                                                 # MAR21.54-55
        other = 0.8 if bucket in ("17", "18") else 0.35
        return np.where(same("name"), 1, other) * np.where(same("tenor"), 1, .65) * np.where(same("curve"), 1, .999)
    if risk_class == "EQUITY":                                                              # MAR21.78
        b = int(bucket)
        other = .15 if b <= 4 else .25 if b <= 8 else .075 if b == 9 else .125 if b == 10 else .8
        return np.where(same("name"), 1, other)
    return np.ones((len(g), len(g)))                                                        # FX: one input per bucket


def across_buckets(risk_class, b, c, _sector={}):
    if b == c:
        return 1.0
    if risk_class == "GIRR":
        return 0.5                                                                          # MAR21.50
    if risk_class == "FX":
        return 0.6                                                                          # MAR21.89
    b, c = sorted((int(b), int(c)))
    if risk_class == "EQUITY":                                                              # MAR21.80
        return 0.0 if 11 in (b, c) else .15 if c <= 10 else .75 if b >= 12 else .45
    if not _sector:                                                                         # MAR21.57
        for r in pd.read_csv(REFERENCE / "frtb_csr_sector_correlations.csv").itertuples():
            _sector[r.sector_a, r.sector_b] = r.correlation
    rating = 0.5 if c <= 15 and (b <= 8) != (c <= 8) else 1.0
    x, y = sorted((b - 8 if 9 <= b <= 15 else b, c - 8 if 9 <= c <= 15 else c))
    return rating * (1.0 if x == y else _sector[x, y])


SCENARIOS = {"low": lambda r: np.maximum(2 * r - 1, 0.75 * r), "medium": lambda r: r,       # MAR21.6
             "high": lambda r: np.minimum(1.25 * r, 1.0)}


def delta_charge(ws, risk_class, scenario):
    """MAR21.4(4)-(5): combine inside each bucket, then across buckets."""
    adjust, k, s = SCENARIOS[scenario], {}, {}
    for bucket, g in ws[ws["risk_class"] == risk_class].groupby("bucket"):
        x = g["ws"].values
        if risk_class in ("CSR", "EQUITY") and bucket == {"CSR": "16", "EQUITY": "11"}[risk_class]:
            k[bucket] = np.abs(x).sum()                       # "other sector": no offsetting
        else:
            k[bucket] = np.sqrt(max(x @ adjust(within_bucket(risk_class, bucket, g)) @ x, 0))
        s[bucket] = x.sum()
    if not k:
        return 0.0
    names = list(k)
    gamma = np.array([[adjust(across_buckets(risk_class, b, c)) for c in names] for b in names])
    np.fill_diagonal(gamma, 0)
    kb, sb = np.array([k[n] for n in names]), np.array([s[n] for n in names])
    total = kb @ kb + sb @ gamma @ sb
    if total < 0:                                             # alternative specification
        sb = np.clip(sb, -kb, kb)
        total = kb @ kb + sb @ gamma @ sb
    return float(np.sqrt(max(total, 0)))


def capital(sens):
    """Charge per risk class and scenario. The scenario with the largest TOTAL applies (MAR21.7)."""
    ws = weighted(sens)
    df = pd.DataFrame([(r, s, delta_charge(ws, r, s)) for r in ("GIRR", "CSR", "EQUITY", "FX") for s in SCENARIOS],
                      columns=["risk_class", "scenario", "capital"])
    worst = df.groupby("scenario")["capital"].sum().idxmax()
    return df.assign(applies=df["scenario"] == worst)


def run_market_risk():
    cfg, mkt = load_config(), Market()
    with duckdb.connect(str(WAREHOUSE)) as con:
        trades = con.execute("SELECT * FROM trades ORDER BY trade_id").df()
        spreads = dict(con.execute("SELECT entity, spread FROM credit_spreads").fetchall())
        sens = sensitivities(trades[~trades["product"].isin(NOT_TRADING_BOOK)], mkt, cfg["as_of"], spreads)
        parts = [capital(g).assign(scope=desk) for desk, g in sens.groupby("desk")] + [capital(sens).assign(scope="FIRM")]
        result = pd.concat(parts)[["scope", "risk_class", "scenario", "capital", "applies"]]
        result["rwa"] = result["capital"] * RWA_PER_CAPITAL
        con.execute("CREATE OR REPLACE TABLE sensitivities AS SELECT * FROM sens")
        con.execute("CREATE OR REPLACE TABLE market_rwa AS SELECT * FROM result")
    return sens, result
