"""Every chart the dashboards draw: its SQL file in sql/dashboards/, its page, and the filters it takes.

Filters:  as_of            a month-end from the history (default: the valuation date)
          desk             RATES, FX, EQD, CREDIT, REPO or ALL (default)
          counterparty_id  e.g. CP003 (drill-down only)
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Chart:
    name: str
    page: int
    title: str
    unit: str
    params: tuple = ()
    note: str = ""


CHARTS = [
    # Page 1 - data pipeline and quality
    Chart("p1_kpis", 1, "Records in, kept, rejected, and freshness", "count"),
    Chart("p1_pipeline", 1, "From records received to trades accepted", "count"),
    Chart("p1_rejections", 1, "Rejected trades by reason", "count"),
    Chart("p1_outliers", 1, "Large market moves flagged, by series and year", "count"),
    Chart("p1_sources", 1, "Where each raw file came from", "text"),
    Chart("p1_checks", 1, "Data checks, run live", "count"),
    Chart("p1_repairs", 1, "Records repaired rather than rejected", "count"),
    Chart("p1_rejected_trades", 1, "Every rejected trade", "text"),
    Chart("p1_flag_days", 1, "Days with the most flagged market moves", "count"),
    # Page 2 - market and book
    Chart("p2_curves", 2, "Yield curves on the date and a year earlier", "rate (decimal)", ("as_of",)),
    Chart("p2_indexed", 2, "FX and equity indexed to 100", "index", (),
          "Equity prices come from Yahoo Finance and may not be republished; fine for local use."),
    Chart("p2_volatility", 2, "Realised volatility, 60 trading days, annualised", "decimal", ()),
    Chart("p2_book", 2, "Book by desk and product", "USD", ("as_of", "desk")),
    Chart("p2_maturity", 2, "Maturity ladder (today's book)", "USD", ("desk",)),
    Chart("p2_book_history", 2, "Book size by desk, month by month", "USD", ("desk",)),
    # Page 3 - exposure and capital
    Chart("p3_kpis", 3, "EAD, RWA, leverage exposure and Tier 1 needed", "USD", ("as_of", "desk")),
    Chart("p3_waterfall", 3, "From trade values to exposure at default", "USD", ("as_of", "desk")),
    Chart("p3_margin", 3, "Exposure with and without margining", "USD", ("as_of", "desk")),
    Chart("p3_top_clients", 3, "Top 10 clients by exposure", "USD", ("as_of", "desk")),
    Chart("p3_rwa_by_desk", 3, "RWA by desk and source", "USD", ("as_of", "desk")),
    Chart("p3_market_heatmap", 3, "Market RWA by desk and risk class", "USD", ("as_of",)),
    Chart("p3_leverage", 3, "Leverage exposure by component", "USD", ("as_of", "desk")),
    Chart("p3_meters", 3, "Tier 1 needed for each limit against the budget", "USD", ("as_of",)),
    Chart("p3_history", 3, "RWA and leverage by desk, month by month", "USD", ("desk",)),
    Chart("p3_client_trades", 3, "One client's trades as SA-CCR sees them (today)", "USD", ("counterparty_id",)),
    # Page 4 - optimiser (the live what-if is POST /api/optimise)
    Chart("p4_allocation", 4, "Desk sizes, today against optimal", "USD", ("as_of",)),
    Chart("p4_limits", 4, "Limits used and the value of $1 more", "USD", ("as_of",)),
    Chart("p4_frontier", 4, "Efficient frontier", "USD", ("as_of",)),
    Chart("p4_history", 4, "Optimal desk sizes, month by month", "multiple of today", ("desk",)),
]
BY_NAME = {c.name: c for c in CHARTS}
