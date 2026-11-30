import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analyze import build, sample_size_per_group, wilson  # noqa: E402

OLD, NEW = "Year 2009-2010", "Year 2010-2011"


def row(customer, invoice, date, sheet=NEW, code="10001", qty=1, price=2.0):
    return dict(invoice=invoice, stock_code=code, description="x", quantity=qty,
                invoice_ts=pd.Timestamp(date), unit_price=price, customer_id=customer,
                country="United Kingdom", source_sheet=sheet)


def run(rows):
    con = duckdb.connect()
    df = pd.DataFrame(rows)
    df["customer_id"] = df["customer_id"].astype("Int64")
    con.register("raw", df)
    build(con)
    return con, con.execute("SELECT * FROM customers").df().set_index("customer_id")


def test_return_window_includes_day_90_but_not_day_91_or_same_day():
    _, c = run([
        row(1, "1", "2011-01-01"), row(1, "2", "2011-04-01"),              # day 90
        row(2, "3", "2011-01-01"), row(2, "4", "2011-04-02"),              # day 91
        row(3, "5", "2011-01-01 09:00"), row(3, "6", "2011-01-01 17:00"),  # same day
    ])
    assert c["returned_90d"].to_dict() == {1: True, 2: False, 3: False}


def test_only_customers_in_the_start_window_are_included():
    _, c = run([row(1, "1", "2010-05-31"), row(1, "2", "2010-07-01"),
                row(2, "3", "2010-06-01"), row(3, "4", "2011-09-09"), row(4, "5", "2011-09-10")])
    assert set(c.index) == {2, 3}


def test_cancellations_fees_and_bad_rows_are_not_purchases():
    con, c = run([
        row(1, "1", "2011-01-01"),
        row(1, "C2", "2011-01-05", qty=-1), row(1, "3", "2011-01-06", code="POST"),
        row(1, "4", "2011-01-07", price=0), row(1, "5", "2011-01-08", code="TEST001"),
        row(None, "6", "2011-01-09"),
    ])
    assert con.execute("SELECT count(*) FROM purchases").fetchone()[0] == 1
    assert not c.loc[1, "returned_90d"]


def test_sheet_overlap_is_removed_but_repeated_lines_in_one_sheet_stay():
    con, c = run([
        row(1, "1", "2010-12-02", sheet=OLD), row(1, "1", "2010-12-02", sheet=OLD),
        row(1, "1", "2010-12-02", sheet=NEW), row(1, "1", "2010-12-02", sheet=NEW),
    ])
    assert con.execute("SELECT count(*) FROM purchases").fetchone()[0] == 2
    assert c.loc[1, "units"] == 2 and c.loc[1, "n_products"] == 1


def test_product_bands_use_different_products():
    rows = []
    for customer, n in [(1, 5), (2, 6), (3, 15), (4, 16), (5, 30), (6, 31)]:
        rows += [row(customer, str(customer), "2011-01-01", code=str(10000 + i)) for i in range(n)]
    _, c = run(rows)
    assert c["product_band"].sort_index().tolist() == ["1-5", "6-15", "6-15", "16-30", "16-30", "31+"]


def test_wilson_interval_matches_known_value():
    assert wilson(50, 100) == pytest.approx((0.4038, 0.5962), abs=1e-4)


def test_sample_size_matches_hand_calculation():
    # (1.96 + 0.8416)^2 * (0.30*0.70 + 0.35*0.65) / 0.05^2 = 1373.6, rounded up
    assert sample_size_per_group(0.30, 0.05) == 1374


def test_headline_matches_separate_pandas_calculation():
    raw_path = ROOT / "data" / "raw" / "transactions.parquet"
    if not raw_path.exists():
        pytest.skip("Run src/load_raw.py first")
    d = pd.read_parquet(raw_path)
    both = d.groupby("invoice")["source_sheet"].nunique()
    d = d[~((d["source_sheet"] == OLD) & d["invoice"].isin(both[both > 1].index))]
    product = d["stock_code"].str.match(r"^\d{5}", na=False) | d["stock_code"].str.upper().isin(["PADS", "SP1002"])
    d = d[d["customer_id"].notna() & ~d["invoice"].str.upper().str.startswith("C")
          & (d["quantity"] > 0) & (d["unit_price"] > 0) & product]
    d = d.assign(day=d["invoice_ts"].dt.normalize())
    first = d.groupby("customer_id")["day"].min().rename("first")
    d = d.join(first, on="customer_id")
    d = d[d["first"].between("2010-06-01", "2011-09-09")]
    gap = (d["day"] - d["first"]).dt.days
    returned = d[gap.between(1, 90)]["customer_id"].unique()
    n_products = d[gap == 0].groupby("customer_id")["stock_code"].nunique()
    small, large = n_products[n_products <= 5].index, n_products[n_products >= 31].index

    con = duckdb.connect()
    con.execute(f"CREATE VIEW raw AS SELECT * FROM '{raw_path.as_posix()}'")
    build(con)
    sql = dict(con.execute("SELECT product_band, count(*) FILTER (WHERE returned_90d) FROM customers GROUP BY 1").fetchall())
    total = con.execute("SELECT count(*), count(*) FILTER (WHERE returned_90d) FROM customers").fetchone()
    assert total == (len(n_products), len(returned))
    assert sql["1-5"] == small.isin(returned).sum()
    assert sql["31+"] == large.isin(returned).sum()
