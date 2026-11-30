"""Dashboard: which first-time shoppers come back within 90 days?"""
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from analyze import BANDS, sample_size_per_group  # noqa: E402

DATA = ROOT / "data" / "processed"
BLUE, INK, GRID = "#2a78d6", "#52514e", "#e1e0d9"
COHORT_MONTHS = 15.3  # 1 Jun 2010 to 9 Sep 2011

st.set_page_config(page_title="Which first-time shoppers come back?", layout="wide")


@st.cache_data
def load():
    summary = json.loads((DATA / "summary.json").read_text(encoding="utf-8"))
    names = ("by_product_band.csv", "by_cohort_month.csv", "by_value_and_band.csv")
    return (summary, *(pd.read_csv(DATA / name) for name in names))


def rate_chart(df, x, x_title, line=False, height=340):
    """Return rates as dots, with 95% intervals."""
    fig = go.Figure(go.Scatter(
        x=df[x], y=df["rate"], mode="lines+markers" if line else "markers+text",
        text=None if line else [f"  {r:.0%}" for r in df["rate"]],
        textposition="middle right", textfont=dict(color="#0b0b0b", size=14),
        marker=dict(size=10, color=BLUE), line=dict(color=BLUE, width=2),
        error_y=dict(type="data", symmetric=False, array=df["ci_high"] - df["rate"],
                     arrayminus=df["rate"] - df["ci_low"], color="#898781", thickness=1.5, width=4),
        customdata=df[["returned", "customers", "ci_low", "ci_high"]],
        hovertemplate=("%{x}<br><b>%{y:.1%}</b> returned (%{customdata[0]} of %{customdata[1]})"
                       "<br>95% interval: %{customdata[2]:.1%} to %{customdata[3]:.1%}<extra></extra>"),
    ))
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10), showlegend=False,
                      paper_bgcolor="#fcfcfb", plot_bgcolor="#fcfcfb", font=dict(color=INK))
    fig.update_yaxes(title="Returned within 90 days", range=[0, 0.85], tickformat=".0%",
                     gridcolor=GRID, zeroline=False)
    fig.update_xaxes(title=x_title, type="category", showgrid=False)
    if not line:
        # Extra space on the right so the last label isn't cut off.
        fig.update_xaxes(range=[-0.5, len(df) - 0.1])
    return fig


summary, bands, months, by_value = load()
small, large = bands.iloc[0], bands.iloc[-1]

st.title("Which first-time shoppers come back?")
st.markdown(
    "**New customers whose first order had 31+ different products came back more often than those "
    f"with 1-5: {large['rate']:.1%} vs. {small['rate']:.1%}.** Order value explains some of the gap, and "
    "this doesn't prove that buying more products makes people return. An A/B test could check whether "
    "suggesting related products helps."
)
st.caption("Public data from a UK online gift store (Dec 2009 - Dec 2011), not A&F data. Many customers are "
           "wholesalers, so these results may not apply to clothing shoppers.")

c1, c2, c3 = st.columns(3)
c1.metric("New customers", f"{summary['customers']:,}")
c2.metric("Returned within 90 days", f"{summary['rate']:.1%}")
c3.metric("Gap: 31+ vs. 1-5 products", f"{(large['rate'] - small['rate']) * 100:.1f} points")

finding, time_tab, test_tab, method = st.tabs(["Main finding", "By month", "Plan a test", "Data and method"])

with finding:
    st.subheader("Return rate by number of different products in the first order")
    st.plotly_chart(rate_chart(bands, "product_band", "Different products in first order"), key="bands")
    st.caption("Vertical lines show 95% intervals. Hover over a dot for customer counts.")
    st.subheader("Does the pattern hold for orders of similar value?")
    st.write("Only partly. The highest-product group returned more often than the lowest in every value group, "
             "but the steps between are uneven. Some groups are small, so some ranges overlap.")
    names = {1: "Lowest-value orders", 2: "Middle-value orders", 3: "Highest-value orders"}
    for col, (third, name) in zip(st.columns(3), names.items()):
        with col:
            st.markdown(f"**{name}**")
            subset = by_value[by_value["value_third"] == third]
            st.plotly_chart(rate_chart(subset, "product_band", "Different products", height=300),
                            key=f"value{third}")

with time_tab:
    st.subheader("Return rate by month of first purchase")
    st.plotly_chart(rate_chart(months, "cohort_month", "Month of first purchase", line=True), key="months")
    st.write("Rates change by month, and some months have few customers. September 2011 only includes first "
             "purchases through the 9th. Customers who started in November or December 2010 had the lowest "
             "rates. Holiday shopping is one possible reason, but this data can't confirm it.")

with test_tab:
    st.subheader("Would suggesting related products bring more customers back?")
    st.markdown(
        "- **Who:** new customers whose first order had 15 or fewer different products\n"
        "- **Test:** randomly send half a follow-up with related products; the rest get the usual experience\n"
        "- **Main measure:** whether they buy again within 90 days\n"
        "- **Also watch:** unsubscribes, returned items and profit"
    )
    eligible = bands[bands["product_band"].isin(BANDS[:2])]
    n_eligible = int(eligible["customers"].sum())
    base = eligible["returned"].sum() / n_eligible
    per_month = n_eligible / COHORT_MONTHS
    lift = st.slider("Smallest increase worth detecting (percentage points)", 2, 15, 5)
    per_group = sample_size_per_group(base, lift / 100)
    a, b, c = st.columns(3)
    a.metric("Current return rate", f"{base:.1%}")
    b.metric("Customers needed", f"{2 * per_group:,}",
             help=f"{per_group:,} in each group; 5% significance, 80% power")
    c.metric("Time to enroll them", f"{2 * per_group / per_month:.0f} months")
    st.write(f"This store had about {per_month:.0f} eligible new customers a month. Allow another 90 days after "
             "the last person joins to measure returns. A store with more customers could run the test faster.")

with method:
    st.subheader("How it was measured")
    st.markdown(
        "- **New customer:** first identified purchase was June 1, 2010 - September 9, 2011. That leaves at least "
        "6 months of data with no earlier identified purchase, but they could have bought before the data begins "
        "or without a customer ID.\n"
        "- **Returned:** bought again on a later day, within 90 days. Everyone has a full 90 days of data.\n"
        "- **Cleaning:** both source sheets include December 1-9, 2010, so one copy of those orders was removed "
        "(22,523 rows). Rows with no customer ID, cancellations, fees, test items, and zero or negative "
        "quantities or prices were also left out.\n"
        "- **Limits:** later cancellations aren't matched to the original sale. Wholesalers aren't labeled. "
        "This compares existing customers; it isn't an experiment."
    )
    st.dataframe(bands.rename(columns={"product_band": "different products"}).round(3), hide_index=True)
    st.caption("Source: Chen, D. (2012). Online Retail II. UCI Machine Learning Repository. "
               "https://doi.org/10.24432/C5CG6D. License: CC BY 4.0. The data was cleaned and summarized.")
