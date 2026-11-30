# Which first-time shoppers come back?

A customer retention analysis of a public UK online gift store dataset, using SQL (DuckDB), Python and Streamlit.

## Main finding

Of 2,572 new customers, **39.2% bought again within 90 days**. Customers whose first order had more different products came back more often:

| Different products in first order | Customers | Returned within 90 days | 95% interval |
|---|---:|---:|---:|
| 1-5 | 347 | 30.0% | 25.4%-35.0% |
| 6-15 | 705 | 34.9% | 31.5%-38.5% |
| 16-30 | 809 | 40.5% | 37.2%-44.0% |
| 31+ | 711 | 46.6% | 42.9%-50.2% |

**This doesn't prove that buying more products makes people return.** Order value explains some of the gap. Among orders of similar value, the 31+ group still returned more often than the 1-5 group, but the steps between were uneven, some groups were small and some intervals overlap.

The 31+ group also returned more often than the 1-5 group when I:
- left out first orders with 24 or more units of any product (a rough check for bulk buyers)
- included only UK customers
- included only first purchases from December 1, 2010, so there were at least 12 months of earlier data

## Recommendation

Run an A/B test before acting on this. Randomly send half of new customers with 15 or fewer products in their first order a follow-up with related products. Compare how many in each group buy again within 90 days. Also track unsubscribes, returned items and profit.

At this store's size, detecting an increase from 33.3% to 38.3% would take about 2,878 customers and **42 months to enroll them**, plus 90 days to measure returns (5% significance, 80% power). That isn't practical here. A store with more customers could run it much faster. The dashboard shows how the numbers change for different increases.

## How it was measured

- **New customer:** first identified purchase between June 1, 2010 and September 9, 2011. There are at least 6 months of earlier data with no identified purchase from them.
- **Returned:** bought again on a later day, within 90 days. Day 90 counts; buying again on the same day doesn't. Everyone has a full 90 days of data.
- **Duplicate data:** the two source sheets both include December 1-9, 2010. The 22,523 overlapping rows matched exactly, so one copy was removed. Repeated lines within one sheet were kept because they could be real.
- **Left out:** rows with no customer ID, cancellations, fees, adjustments, test items, and zero or negative quantities or prices.
- **Choices made before looking at return rates:** the 90-day window, dates and product groups.

## Limits

- This isn't A&F data. The store sold gifts, many customers were wholesalers, and the typical first order had 154 items. The results may not apply to clothing shoppers.
- Wholesalers aren't labeled, so the bulk-buyer check can't identify all of them.
- "New" customers could have bought before the data begins or without a customer ID.
- Later cancellations aren't matched to the original sale, so some counted purchases may have been canceled.
- This compares existing customers. It isn't an experiment.

## Run it

Use Python 3.13. On Windows, use a short folder path, such as `C:\projects\retail-retention`. In a very long path, `pyarrow` may not load.

1. Download the [dataset from UCI](https://archive.ics.uci.edu/dataset/502/online+retail+ii) and save the zip as `data/raw/online_retail_ii.zip`.
2. In PowerShell, from the project folder:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src\load_raw.py
.\.venv\Scripts\python.exe src\analyze.py
.\.venv\Scripts\python.exe -m pytest tests
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The dashboard uses the summary files in `data/processed`, so you can run it without downloading the raw data.

## Files

- `sql/`: cleaning rules, first purchases and 90-day returns
- `src/load_raw.py`: converts the spreadsheet to Parquet
- `src/analyze.py`: return rates, 95% Wilson intervals, checks and A/B test size
- `tests/`: date and cleaning rule tests, plus a separate pandas check of the main counts
- `app.py`: Streamlit dashboard

## Credits

Data: Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The data was cleaned and summarized for this project.

Built with AI coding assistance (Claude).
