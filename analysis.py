"""Olist delivery analysis.

Downloads the public Olist CSVs if they are missing, loads them into DuckDB,
runs queries.sql and draws three charts into outputs/.

    python analysis.py

Late means the order reached the customer on a later calendar day than the
promised date. The promised timestamp is always midnight in this dataset, so
comparing timestamps instead would count a parcel that lands at 3pm on the
promised day as late, which is not what the customer was told.
"""
import csv
import re
import urllib.request
from pathlib import Path

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).parent
DATA = ROOT / "data"
RAW = DATA / "raw"
OUT = ROOT / "outputs"
BASE = "https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets"

# name -> number of data rows in the published dataset. Checked after download,
# because a half-finished download is silent otherwise.
FILES = {
    "olist_orders_dataset.csv": 99441,
    "olist_order_items_dataset.csv": 112650,
    "olist_order_payments_dataset.csv": 103886,
    "olist_order_reviews_dataset.csv": 99224,
    "olist_customers_dataset.csv": 99441,
    "olist_sellers_dataset.csv": 3095,
    "olist_products_dataset.csv": 32951,
    "olist_geolocation_dataset.csv": 1000163,
    "product_category_name_translation.csv": 71,
}

BLUE = "#1f4e79"
RED = "#a63a2e"


def count_rows(path):
    # csv.reader, not wc -l: review comments contain line breaks inside quoted
    # fields, so a line count reports 104,719 rows for a 99,224-row file.
    with path.open("r", encoding="utf-8", newline="") as fh:
        return sum(1 for _ in csv.reader(fh)) - 1


def download():
    RAW.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        path = RAW / name
        if not path.exists():
            print(f"downloading {name}")
            urllib.request.urlretrieve(f"{BASE}/{name}", path)
        got = count_rows(path)
        if got != expected:
            raise SystemExit(f"{name}: {got} rows, expected {expected}")


TABLES = {
    # table -> (file, {column: type}). Explicit types instead of read_csv_auto
    # guessing, because a guessed type turns a timestamp into a string and fails
    # two steps later with a confusing error.
    "raw_orders": ("olist_orders_dataset.csv", {
        "order_id": "VARCHAR", "customer_id": "VARCHAR", "order_status": "VARCHAR",
        "order_purchase_timestamp": "TIMESTAMP", "order_approved_at": "TIMESTAMP",
        "order_delivered_carrier_date": "TIMESTAMP",
        "order_delivered_customer_date": "TIMESTAMP",
        "order_estimated_delivery_date": "TIMESTAMP"}),
    "raw_items": ("olist_order_items_dataset.csv", {
        "order_id": "VARCHAR", "order_item_id": "INTEGER", "product_id": "VARCHAR",
        "seller_id": "VARCHAR", "shipping_limit_date": "TIMESTAMP",
        "price": "DOUBLE", "freight_value": "DOUBLE"}),
    "raw_customers": ("olist_customers_dataset.csv", {
        "customer_id": "VARCHAR", "customer_unique_id": "VARCHAR",
        "customer_zip_code_prefix": "VARCHAR", "customer_city": "VARCHAR",
        "customer_state": "VARCHAR"}),
    "raw_sellers": ("olist_sellers_dataset.csv", {
        "seller_id": "VARCHAR", "seller_zip_code_prefix": "VARCHAR",
        "seller_city": "VARCHAR", "seller_state": "VARCHAR"}),
    "raw_payments": ("olist_order_payments_dataset.csv", {
        "order_id": "VARCHAR", "payment_sequential": "INTEGER",
        "payment_type": "VARCHAR", "payment_installments": "INTEGER",
        "payment_value": "DOUBLE"}),
    "raw_reviews": ("olist_order_reviews_dataset.csv", {
        "review_id": "VARCHAR", "order_id": "VARCHAR", "review_score": "INTEGER",
        "review_comment_title": "VARCHAR", "review_comment_message": "VARCHAR",
        "review_creation_date": "TIMESTAMP", "review_answer_timestamp": "TIMESTAMP"}),
    "raw_geo": ("olist_geolocation_dataset.csv", {
        "geolocation_zip_code_prefix": "VARCHAR", "geolocation_lat": "DOUBLE",
        "geolocation_lng": "DOUBLE", "geolocation_city": "VARCHAR",
        "geolocation_state": "VARCHAR"}),
}


def build(con):
    for table, (filename, columns) in TABLES.items():
        cols = ", ".join(f"'{k}': '{v}'" for k, v in columns.items())
        con.execute(
            f"CREATE OR REPLACE TABLE {table} AS "
            f"SELECT * FROM read_csv('{RAW / filename}', header=true, columns={{{cols}}})"
        )

    # One coordinate pair per zip prefix. The raw file is a list of a million
    # points for about nineteen thousand prefixes, so averaging turns it into
    # something joinable. The prefix is padded to five characters here and in the
    # two joins below, because the customer and seller files store it as a number
    # and have dropped the leading zero on a quarter of the rows, which loses the
    # join silently.
    con.execute("""
        CREATE OR REPLACE TABLE geo_zip AS
        SELECT lpad(geolocation_zip_code_prefix, 5, '0') AS zip,
               avg(geolocation_lat) AS lat, avg(geolocation_lng) AS lng
        FROM raw_geo GROUP BY 1
    """)

    # One row per order, out of the item table. A multi-seller order is marked
    # cross_state if any seller is in a different state from the customer.
    con.execute("""
        CREATE OR REPLACE TABLE order_shipping AS
        WITH items AS (
            SELECT i.order_id, i.price, i.freight_value, i.shipping_limit_date,
                   CASE WHEN s.seller_state <> c.customer_state THEN 1 ELSE 0 END AS is_cross_state,
                   -- straight line between zip centroids, not road distance
                   2 * 6371 * asin(sqrt(
                       pow(sin(radians(gc.lat - gs.lat) / 2), 2)
                       + cos(radians(gs.lat)) * cos(radians(gc.lat))
                       * pow(sin(radians(gc.lng - gs.lng) / 2), 2))) AS distance_km
            FROM raw_items i
            JOIN raw_orders o USING (order_id)
            JOIN raw_customers c USING (customer_id)
            JOIN raw_sellers s USING (seller_id)
            LEFT JOIN geo_zip gs ON gs.zip = lpad(s.seller_zip_code_prefix, 5, '0')
            LEFT JOIN geo_zip gc ON gc.zip = lpad(c.customer_zip_code_prefix, 5, '0')
        )
        SELECT order_id, count(*) AS n_items, sum(price) AS price_total,
               sum(freight_value) AS freight_total, min(shipping_limit_date) AS ship_limit_at,
               max(is_cross_state) AS is_cross_state, avg(distance_km) AS distance_km
        FROM items GROUP BY 1
    """)

    # Delivered orders only, with every timing measure worked out once so no
    # query has to recompute it. 96,470 of 99,441 orders survive the filter,
    # which is why the late rate is a floor: orders that never arrived are not
    # in it.
    con.execute("""
        CREATE OR REPLACE TABLE orders_clean AS
        SELECT o.order_id, c.customer_unique_id, c.customer_state,
               o.order_purchase_timestamp AS purchased_at,
               o.order_delivered_customer_date AS delivered_at,
               o.order_estimated_delivery_date AS estimated_at,
               sh.n_items, sh.price_total, sh.freight_total, sh.is_cross_state, sh.distance_km,
               date_diff('day', o.order_purchase_timestamp, o.order_estimated_delivery_date) AS promised_days,
               date_diff('day', o.order_purchase_timestamp, o.order_delivered_customer_date) AS lead_days,
               date_diff('day', o.order_estimated_delivery_date, o.order_delivered_customer_date) AS delay_days,
               date_diff('day', o.order_delivered_carrier_date, o.order_delivered_customer_date) AS carrier_to_customer_days,
               -- earliest ship-by date across the order's items, so a multi-item
               -- order counts as a late handover if the carrier was late for any
               -- one of them. Per item would be more precise, per order is what
               -- the rest of the analysis needs.
               --
               -- A missing date is NULL, not 0. Comparing NULL falls through to
               -- ELSE 0, which would count an order with no handover date as an
               -- on-time handover; keeping it NULL means every average over this
               -- column is taken over orders where both dates exist, and
               -- handover_unknown carries the count so it can be reported.
               CASE WHEN o.order_delivered_carrier_date IS NULL OR sh.ship_limit_at IS NULL THEN NULL
                    WHEN o.order_delivered_carrier_date > sh.ship_limit_at THEN 1
                    ELSE 0 END AS handover_late,
               CASE WHEN o.order_delivered_carrier_date IS NULL OR sh.ship_limit_at IS NULL THEN 1 ELSE 0 END AS handover_unknown
        FROM raw_orders o
        JOIN raw_customers c USING (customer_id)
        LEFT JOIN order_shipping sh USING (order_id)
        WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
    """)

    # One review per order. A review can cover several orders, so the raw file
    # repeats order_ids; keep the latest answer.
    con.execute("""
        CREATE OR REPLACE TABLE reviews_clean AS
        SELECT order_id, review_score FROM (
            SELECT *, row_number() OVER (
                PARTITION BY order_id ORDER BY review_answer_timestamp DESC NULLS LAST, review_id
            ) AS rn
            FROM raw_reviews
        ) WHERE rn = 1
    """)


def run_queries(con):
    text = (ROOT / "queries.sql").read_text()
    parts = re.split(r"^--\s*name:\s*(\w+)\s*$", text, flags=re.MULTILINE)
    results = {}
    for i in range(1, len(parts), 2):
        name, sql = parts[i], parts[i + 1].strip().rstrip(";")
        df = con.sql(sql).df()
        results[name] = df
        print(f"\n=== {name}")
        print(df.to_string(index=False))
    return results


def chart_by_state(res):
    df = res["by_state"].head(12).sort_values("late_rate_pct")
    fig, ax = plt.subplots(figsize=(8, 4.4))
    colors = [RED if s == "RJ" else BLUE for s in df["state"]]
    ax.barh(df["state"], df["late_rate_pct"], color=colors, height=0.68)
    for y, (v, n) in enumerate(zip(df["late_rate_pct"], df["orders"])):
        ax.text(v + 0.2, y, f"{v:.1f}%  {n:,} orders", va="center", fontsize=8.5)
    ax.set_title("Late rate by state, the twelve biggest markets", loc="left",
                 fontsize=12, fontweight="bold")
    ax.set_xlabel("% of orders delivered after the promised date")
    ax.set_xlim(0, df["late_rate_pct"].max() * 1.45)
    ax.grid(axis="x", color="#eeeeee")
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "late_rate_by_state.png", dpi=150, facecolor="white")
    plt.close(fig)


def chart_by_month(res):
    df = res["by_month"]
    df = df[df["month"] >= "2017-01-01"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.axvspan(pd.Timestamp("2017-11-01"), pd.Timestamp("2018-04-01"), color="#f4e7e4", zorder=0)
    ax.plot(df["month"], df["late_rate_pct"], color=BLUE, linewidth=1.8, marker="o", markersize=3.5)
    ax.set_title("Late rate by month of purchase", loc="left", fontsize=12, fontweight="bold")
    ax.set_ylabel("% late")
    ax.annotate("Feb-Mar 2018: carrier leg at 13.4 and\n13.0 days, against 6.5 by June",
                xy=(pd.Timestamp("2018-03-01"), 18.96), xytext=(-230, -30),
                textcoords="offset points", fontsize=8.5, color=RED,
                arrowprops=dict(arrowstyle="->", color=RED, linewidth=0.9))
    ax.grid(axis="y", color="#eeeeee")
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "late_rate_by_month.png", dpi=150, facecolor="white")
    plt.close(fig)


def chart_reviews(res):
    df = res["reviews"]
    labels = [b.split(". ", 1)[1] for b in df["delay_bucket"]]
    colors = [BLUE, "#4a7fa5", "#a0603f", RED, "#7d2b22"]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(labels, df["avg_review_score"], color=colors, width=0.62)
    for i, (v, pct) in enumerate(zip(df["avg_review_score"], df["pct_1_or_2_star"])):
        ax.text(i, v + 0.06, f"{v:.2f}", ha="center", fontsize=9)
        ax.text(i, 0.14, f"{pct:.0f}% 1-2 star", ha="center", fontsize=7.5, color="white")
    ax.set_title("Review score drops as soon as a parcel is late", loc="left",
                 fontsize=12, fontweight="bold")
    ax.set_ylabel("average review score")
    ax.set_ylim(0, 5)
    ax.tick_params(axis="x", labelrotation=12)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color="#eeeeee")
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(OUT / "review_score_by_delay.png", dpi=150, facecolor="white")
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    download()
    con = duckdb.connect(str(DATA / "olist.duckdb"))
    build(con)
    res = run_queries(con)
    chart_by_state(res)
    chart_by_month(res)
    chart_reviews(res)
    print("\ncharts written to outputs/")


if __name__ == "__main__":
    main()
