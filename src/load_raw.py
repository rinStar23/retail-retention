"""Read both sheets of the UCI workbook and save them, unchanged, as one Parquet file."""
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
COLUMNS = ["invoice", "stock_code", "description", "quantity",
           "invoice_ts", "unit_price", "customer_id", "country"]


def main():
    with zipfile.ZipFile(RAW / "online_retail_ii.zip") as z, z.open("online_retail_II.xlsx") as f:
        sheets = pd.read_excel(f, sheet_name=None, dtype={"Invoice": str, "StockCode": str, "Description": str})
    frames = []
    for name, df in sheets.items():
        if len(df.columns) != len(COLUMNS):
            raise ValueError(f"Unexpected columns in {name}: {list(df.columns)}")
        print(name, df.shape, list(df.columns))
        df.columns = COLUMNS
        frames.append(df.assign(source_sheet=name))
    out = pd.concat(frames, ignore_index=True)
    out["customer_id"] = out["customer_id"].astype("Int64")
    out.to_parquet(RAW / "transactions.parquet", index=False)
    print("Saved", len(out), "rows")


if __name__ == "__main__":
    main()
