"""Build the customer table, measure 90-day return rates and save the dashboard's data."""
import json
import math
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed"
BANDS = ["1-5", "6-15", "16-30", "31+"]


def wilson(returned, n, z=1.96):
    """95% Wilson interval for a proportion."""
    if n == 0:
        return (math.nan, math.nan)
    p, d = returned / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (mid - half, mid + half)


def sample_size_per_group(base, lift, z_alpha=1.96, z_power=0.8416):
    """Customers per group for a two-sided A/B test (5% significance, 80% power)."""
    test = base + lift
    if not (0 < base < 1 and 0 < test < 1) or lift == 0:
        raise ValueError("Both rates must be between 0 and 1, and lift can't be 0")
    variance = base * (1 - base) + test * (1 - test)
    return math.ceil((z_alpha + z_power) ** 2 * variance / lift ** 2)


def build(con):
    for name in ("01_clean.sql", "02_first_purchase.sql"):
        con.execute((ROOT / "sql" / name).read_text(encoding="utf-8"))


def rates(con, by, where="TRUE"):
    df = con.execute(f"""SELECT {by}, count(*) AS customers,
        count(*) FILTER (WHERE returned_90d) AS returned
        FROM customers WHERE {where} GROUP BY ALL ORDER BY ALL""").df()
    if "product_band" in df:
        keys = [c for c in by.split(", ") if c != "product_band"]
        df["band_order"] = df["product_band"].astype(str).map(BANDS.index)
        df = df.sort_values([*keys, "band_order"]).drop(columns="band_order").reset_index(drop=True)
    df["rate"] = df["returned"] / df["customers"]
    ci = [wilson(r, n) for r, n in zip(df["returned"], df["customers"])]
    df["ci_low"], df["ci_high"] = [c[0] for c in ci], [c[1] for c in ci]
    return df


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    path = (ROOT / "data" / "raw" / "transactions.parquet").as_posix()
    con.execute(f"CREATE VIEW raw AS SELECT * FROM '{path}'")
    build(con)

    # Checks: are the overlapping rows really identical in the two sheets?
    cols = "invoice, stock_code, description, quantity, invoice_ts, unit_price, customer_id, country"
    def only_in(a, b):
        return con.execute(f"""SELECT count(*) FROM (
            SELECT {cols} FROM raw WHERE source_sheet='{a}' AND invoice IN (SELECT invoice FROM shared_invoices)
            EXCEPT ALL
            SELECT {cols} FROM raw WHERE source_sheet='{b}' AND invoice IN (SELECT invoice FROM shared_invoices))""").fetchone()[0]
    a, b = "Year 2009-2010", "Year 2010-2011"
    print("Overlap rows that differ between sheets:", only_in(a, b), only_in(b, a))
    print("Rows raw/deduped/purchases:", [con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("raw", "deduped", "purchases")])

    by_band = rates(con, "product_band")
    by_month = rates(con, "cohort_month")
    by_month["cohort_month"] = by_month["cohort_month"].dt.strftime("%Y-%m")
    by_value = rates(con, "value_third, product_band")
    n, r = con.execute("SELECT count(*), count(*) FILTER (WHERE returned_90d) FROM customers").fetchone()
    lo, hi = wilson(r, n)
    summary = {"customers": n, "returned": r, "rate": r / n, "ci_low": lo, "ci_high": hi}
    print("\nOVERALL", summary)
    for title, df in [("PRODUCT BAND", by_band), ("COHORT MONTH", by_month), ("ORDER VALUE THIRD x BAND", by_value)]:
        print(f"\n{title}\n{df.round(3).to_string(index=False)}")

    # Wholesalers aren't labelled. As a rough check, drop larger orders and see if the pattern holds.
    print("\nFIRST-ORDER SIZE\n", con.execute("""SELECT quantile_cont(units,[.5,.75,.9]) units,
        quantile_cont(max_line_qty,[.5,.75,.9]) max_line, quantile_cont(order_value,[.333,.667,.9]) value FROM customers""").df().to_string())
    for label, where in [("no product line of 24+ units", "max_line_qty < 24"),
                         ("UK only", "country = 'United Kingdom'"),
                         ("first purchase from 1 Dec 2010 (at least 12 months of earlier data)", "first_date >= DATE '2010-12-01'")]:
        print(f"\nCHECK: {label}\n{rates(con, 'product_band', where).round(3).to_string(index=False)}")

    by_band.to_csv(OUT / "by_product_band.csv", index=False)
    by_month.to_csv(OUT / "by_cohort_month.csv", index=False)
    by_value.to_csv(OUT / "by_value_and_band.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
