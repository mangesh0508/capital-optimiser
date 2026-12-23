"""STEP 2 - CLEAN MARKET DATA. Different raw layouts in, tidy tables out.

Every table ends up long (one row per date and series), on the same weekday calendar,
with two honesty flags: is_filled (value carried over a holiday) and is_outlier (large move).
"""
import io
import json
import zipfile

import numpy as np
import pandas as pd

from common import CLEAN, RAW, load_config


def _tenor_years(label):
    """'3 Mo', '1.5 Month', '10 Yr', 'SR_6M', '10Y' -> years."""
    s = label.upper().replace("SR_", "").replace(" ", "")
    number = float("".join(c for c in s if c.isdigit() or c == "."))
    return round(number / 12, 6) if "M" in s else number


def read_ust():
    df = pd.concat([pd.read_csv(p) for p in sorted((RAW / "ust").glob("*.csv"))])
    df = df.melt("Date", var_name="tenor", value_name="rate")
    df["date"] = pd.to_datetime(df["Date"], format="%m/%d/%Y")
    return df.assign(currency="USD", rate_type="PAR", source="US Treasury")


def read_jgb():
    parts = [pd.read_csv(RAW / f, skiprows=1, encoding="latin-1") for f in ("jgb_history.csv", "jgb_current.csv")]
    df = pd.concat(parts)
    df["date"] = pd.to_datetime(df["Date"], format="%Y/%m/%d", errors="coerce")  # footer notes become NaT
    df = df.dropna(subset=["date"]).drop(columns="Date").melt("date", var_name="tenor", value_name="rate")
    return df.assign(currency="JPY", rate_type="PAR", source="Japan MoF")


def read_ecb_curve():
    df = pd.read_csv(RAW / "ecb_curve.csv")
    df = df.rename(columns={"DATA_TYPE_FM": "tenor", "OBS_VALUE": "rate"})
    df["date"] = pd.to_datetime(df["TIME_PERIOD"])
    return df.assign(currency="EUR", rate_type="ZERO", source="ECB")


def read_sofr():
    rows = json.loads((RAW / "sofr.json").read_text())["refRates"]
    df = pd.DataFrame(rows)
    return pd.DataFrame({"date": pd.to_datetime(df["effectiveDate"]), "series": "SOFR", "value": df["percentRate"]})


def read_fx():
    with zipfile.ZipFile(RAW / "ecb_fx.zip") as z:
        df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), na_values=["N/A"])
    df["date"] = pd.to_datetime(df["Date"])
    # The ECB quotes everything per 1 EUR, so USDJPY has to be derived as a cross
    out = pd.DataFrame({"date": df["date"], "EURUSD": df["USD"], "EURJPY": df["JPY"], "USDJPY": df["JPY"] / df["USD"]})
    return out.melt("date", var_name="series", value_name="value")


def read_equities(cfg):
    out = []
    for ticker in cfg["equities"]:
        r = json.loads((RAW / f"equity/{ticker.strip('^')}.json").read_text())["chart"]["result"][0]
        local = pd.to_datetime(np.array(r["timestamp"]) + r["meta"]["gmtoffset"], unit="s")  # exchange's own date
        out.append(pd.DataFrame({"date": local.normalize(), "series": ticker,
                                 "value": r["indicators"]["quote"][0]["close"],
                                 "adj_close": r["indicators"]["adjclose"][0]["adjclose"]}))
    return pd.concat(out)


def tidy(df, keys, value, cfg, difference):
    """Drop blanks and duplicates, align to weekdays, fill short gaps, flag outliers."""
    start, end = pd.Timestamp(cfg["history_start"]), pd.Timestamp(cfg["as_of"])
    df = df.assign(**{value: pd.to_numeric(df[value], errors="coerce")})
    df = df.dropna(subset=[value]).query("@start <= date <= @end").drop_duplicates(["date", *keys], keep="last")
    calendar = pd.bdate_range(start, end)
    out = []
    for key, g in df.groupby(keys):
        g = g.set_index("date").sort_index()
        full = g.reindex(calendar[calendar >= g.index[0]])      # never fill before a series began
        full["is_filled"] = full[value].isna()
        full = full.ffill(limit=cfg["max_forward_fill_days"]).dropna(subset=[value])
        full["is_filled"] = full["is_filled"].astype(bool)
        move = full[value].diff() if difference else np.log(full[value]).diff()
        real = move[~full["is_filled"]]
        sigma = 1.4826 * (real - real.median()).abs().median()  # robust: crises do not inflate it
        full["is_outlier"] = (move.abs() > cfg["outlier_sigmas"] * sigma).fillna(False)
        out.append(full.rename_axis("date").reset_index())
    return pd.concat(out, ignore_index=True)


def clean_market():
    cfg = load_config()
    CLEAN.mkdir(parents=True, exist_ok=True)

    rates = pd.concat([read_ust(), read_jgb(), read_ecb_curve()])
    rates["tenor_years"] = rates["tenor"].map({t: _tenor_years(t) for t in rates["tenor"].unique()})
    rates["rate"] = pd.to_numeric(rates["rate"], errors="coerce") / 100   # percent -> decimal
    rates = tidy(rates[["date", "currency", "tenor_years", "rate", "rate_type", "source"]],
                 ["currency", "tenor_years"], "rate", cfg, difference=True)

    sofr = read_sofr()
    sofr["value"] = sofr["value"] / 100
    sofr = tidy(sofr, ["series"], "value", cfg, difference=True)
    fx = tidy(read_fx(), ["series"], "value", cfg, difference=False)
    equity = tidy(read_equities(cfg), ["series"], "value", cfg, difference=False)
    meta = pd.DataFrame([(t, *v) for t, v in cfg["equities"].items()],
                        columns=["ticker", "currency", "kind", "frtb_bucket"])
    equity = equity.rename(columns={"series": "ticker", "value": "close"}).merge(meta, on="ticker")

    tables = {"rates": rates, "sofr": sofr.rename(columns={"value": "rate"}).drop(columns="series"),
              "fx": fx.rename(columns={"series": "pair", "value": "rate"}), "equity": equity}
    for name, df in tables.items():
        df.to_parquet(CLEAN / f"{name}.parquet", index=False)
    return tables
