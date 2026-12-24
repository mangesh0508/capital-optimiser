"""Make public/capital.duckdb, the small data file the hosted dashboard uses:  python src/publish.py

Yahoo Finance prices may not be republished, so none leave this computer:
- charts that read them, or the raw files, are stored as finished answers (tables named answer_<chart>);
- shares and indices are left out of the "since 2020" chart, because an index is the price series in other units;
- trades lose the columns that hold a price (strike, quantity, market level).
Everything else is the simulated bank, or public data from the US Treasury, the ECB and the Japanese Ministry of Finance.
"""
import duckdb

from common import MANIFEST, ROOT, WAREHOUSE

PUBLIC = ROOT / "public/capital.duckdb"
ANSWERS = ["p1_kpis", "p1_pipeline", "p1_rejections", "p1_outliers", "p1_sources", "p1_checks", "p1_repairs",
           "p1_rejected_trades", "p1_flag_days", "p2_indexed", "p2_volatility"]          # none of them has a filter
KEEP_OUT = {"p2_indexed": "WHERE kind <> 'Equity'"}
CURVE_DAYS = """WHERE EXISTS (SELECT 1 FROM w.main.history_desk_resources h, (VALUES (0), (1)) back(y)
    WHERE date BETWEEN h.as_of - to_years(back.y) - INTERVAL 10 DAY AND h.as_of - to_years(back.y))"""      # all the yield-curve chart reads
COPIED = {
    "rates": "*", "settings": "*", "counterparties": "*", "netting_sets": "*", "credit_rwa": "*", "leverage_exposure": "*",
    "market_rwa": "*", "sensitivities": "desk, risk_class, bucket, name, tenor, curve, sensitivity", "desk_resources": "*",
    "ref_regulatory_constants": "*", "v_constants": "*", "v_positions": "desk, notional_usd, years_to_maturity",
    "trades": "trade_id, product, desk, currency, notional, trade_date, maturity_date, counterparty_id, netting_set_id",
    "saccr_trades": "* EXCLUDE (price, strike, start, \"end\")", "saccr_netting_sets": "*",
    **{f"history_{t}": "*" for t in ("book", "credit_rwa", "desk_resources", "leverage_exposure", "market_rwa", "netting_gross",
                                     "optimiser_desks", "optimiser_frontier", "optimiser_limits", "saccr_netting_sets")},
}


def publish(path=PUBLIC):
    path.parent.mkdir(exist_ok=True)
    path.unlink(missing_ok=True)
    with duckdb.connect(str(path)) as con:
        con.execute(f"ATTACH '{WAREHOUSE.as_posix()}' AS w (READ_ONLY)")
        for table, columns in COPIED.items():
            con.execute(f"CREATE TABLE {table} AS SELECT {columns} FROM w.main.{table} {CURVE_DAYS if table == 'rates' else ''}")
        con.execute("USE w")
        for chart in ANSWERS:
            sql = (ROOT / f"sql/dashboards/{chart}.sql").read_text(encoding="utf-8").strip().rstrip(";")
            sql = sql.replace("{manifest}", MANIFEST.as_posix()).replace("{raw}", MANIFEST.parent.as_posix())
            con.execute(f"CREATE TABLE {path.stem}.main.answer_{chart} AS SELECT * FROM (\n{sql}\n) {KEEP_OUT.get(chart, '')}")
        con.execute(f"USE {path.stem}")
        con.execute("DETACH w")
    return path


if __name__ == "__main__":
    print(f"{publish()}: {PUBLIC.stat().st_size / 1e6:.1f} MB")
