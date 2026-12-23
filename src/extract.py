"""STEP 1 - EXTRACT. Download public market data exactly as published, unchanged."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote

from common import download, load_config, write_manifest

ECB_TENORS = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "15Y", "20Y", "30Y"]


def build_sources(cfg):
    """Return {raw file name: url} for every source."""
    start, end = cfg["history_start"], cfg["as_of"]
    src = {}
    # US Treasury par yields: one file per calendar year
    for y in range(start.year, end.year + 1):
        src[f"ust/{y}.csv"] = (
            "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            f"daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve"
            f"&field_tdr_date_value={y}&page&_format=csv")
    # Euro area AAA government zero curve
    keys = "+".join(f"SR_{t}" for t in ECB_TENORS)
    src["ecb_curve.csv"] = (f"https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.{keys}"
                            f"?startPeriod={start}&endPeriod={end}&detail=dataonly&format=csvdata")
    # Japanese government bond par yields: full history, plus the current month
    mof = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/"
    src["jgb_history.csv"] = mof + "historical/jgbcme_all.csv"
    src["jgb_current.csv"] = mof + "jgbcme.csv"
    # SOFR, the overnight USD funding rate
    src["sofr.json"] = ("https://markets.newyorkfed.org/api/rates/secured/sofr/search.json"
                        f"?startDate={start}&endDate={end}")
    # ECB reference FX rates, quoted per 1 EUR
    src["ecb_fx.zip"] = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip"
    # Equity prices
    p1 = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
    p2 = int(datetime(end.year, end.month, end.day, tzinfo=timezone.utc).timestamp()) + 86400
    for t in cfg["equities"]:
        src[f"equity/{t.strip('^')}.json"] = (f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(t)}"
                                              f"?period1={p1}&period2={p2}&interval=1d")
    return src


def extract(refresh=False):
    sources = build_sources(load_config())
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda kv: download(*kv, refresh=refresh), sources.items()))
    write_manifest(sources)
    return sources
