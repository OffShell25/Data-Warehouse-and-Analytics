"""
End-to-End Automated Runner for the SQL Server Medallion Data Warehouse.

Executes:
  1. Source CRM/ERP CSV generation (if missing or --regenerate)
  2. SQL Server database/schema init -> Bronze -> Silver -> Gold -> SCD2 template
  3. Automated Silver (9 checks) & Gold (5 checks) SQL QA assertions (strict 0-fail gate)
  4. Live Gold analytical queries -> High-res charts, architecture diagrams, JSON summary,
     and a standalone 3-page interactive Executive Dashboard mirroring the Power BI report.

Usage:
    python run_pipeline.py --server .\\SQLEXPRESS
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
SCRIPTS_DIR = ROOT / "scripts"
TESTS_DIR = ROOT / "tests"
DATASETS_DIR = ROOT / "datasets"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
DIAGRAMS_DIR = ROOT / "docs" / "diagrams"
POWERBI_DIR = ROOT / "powerbi"


def run_sqlcmd_file(server: str, sql_file: Path, database: str | None = None) -> str:
    cmd = ["sqlcmd", "-S", server, "-E", "-b", "-i", str(sql_file)]
    if database:
        cmd.extend(["-d", database])
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"sqlcmd failed on {sql_file.name} (exit {res.returncode}):\n"
            f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res.stdout


def run_sqlcmd_query(server: str, query: str, database: str = "DataWarehouse") -> str:
    cmd = ["sqlcmd", "-S", server, "-E", "-b", "-d", database, "-Q", query]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"sqlcmd query failed (exit {res.returncode}):\n{query}\n"
            f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res.stdout


def query_to_df(server: str, query: str, database: str = "DataWarehouse") -> pd.DataFrame:
    """Executes a SELECT query via sqlcmd and parses tab-delimited rows cleanly."""
    clean_q = "SET NOCOUNT ON; " + query.strip()
    cmd = [
        "sqlcmd", "-S", server, "-E", "-b", "-d", database,
        "-s", "\t", "-W", "-h", "-1", "-Q", clean_q,
    ]
    # Also fetch column headers in a single pass by running without -h -1 and dropping dashed separator line
    cmd_hdr = [
        "sqlcmd", "-S", server, "-E", "-b", "-d", database,
        "-s", "\t", "-W", "-Q", clean_q,
    ]
    res = subprocess.run(cmd_hdr, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Query failed:\n{res.stdout}\n{res.stderr}")
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
    if len(lines) < 2:
        return pd.DataFrame()
    headers = [h.strip() for h in lines[0].split("\t")]
    # Line 1 is the '---' dashed underline separator from sqlcmd
    data_lines = [ln for ln in lines[2:] if not ln.startswith("(")]
    rows = []
    for ln in data_lines:
        parts = [p.strip() for p in ln.split("\t")]
        if len(parts) == len(headers):
            rows.append([None if p == "NULL" else p for p in parts])
    return pd.DataFrame(rows, columns=headers)


def run_qa_script(server: str, sql_file: Path) -> list[dict[str, object]]:
    cmd = [
        "sqlcmd", "-S", server, "-E", "-b", "-d", "DataWarehouse",
        "-s", "\t", "-W", "-i", str(sql_file),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"QA script {sql_file.name} failed:\n{res.stdout}\n{res.stderr}")
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
    checks: list[dict[str, object]] = []
    for ln in lines[2:]:
        parts = [p.strip() for p in ln.split("\t")]
        if len(parts) == 2 and parts[1].isdigit():
            checks.append({"check_name": parts[0], "fail_count": int(parts[1])})
    return checks


def ensure_datasets(regenerate: bool = False) -> None:
    expected = [
        DATASETS_DIR / "source_crm" / "cust_info.csv",
        DATASETS_DIR / "source_crm" / "prd_info.csv",
        DATASETS_DIR / "source_crm" / "sales_details.csv",
        DATASETS_DIR / "source_erp" / "cust_az12.csv",
        DATASETS_DIR / "source_erp" / "loc_a101.csv",
        DATASETS_DIR / "source_erp" / "px_cat_g1v2.csv",
    ]
    if regenerate or not all(p.exists() for p in expected):
        sys.path.insert(0, str(SCRIPTS_DIR))
        import generate_datasets
        summary = generate_datasets.generate_all()
        print("[1/6] Generated source CSV extracts:")
        for k, v in summary.items():
            print(f"      - {k}: {v:,} rows")
    else:
        print("[1/6] Using existing CRM & ERP source CSV extracts in datasets/")


def execute_bronze_load(server: str) -> str:
    """Executes bronze.load_bronze directly, falling back to Public staging if SQL Service lacks user-profile ACL."""
    direct_path = str(DATASETS_DIR.resolve()).replace("'", "''")
    try:
        return run_sqlcmd_query(server, f"EXEC bronze.load_bronze @data_root_path = N'{direct_path}';")
    except RuntimeError as exc:
        if "4861" not in str(exc) and "Access is denied" not in str(exc) and "cannot be opened" not in str(exc).lower():
            raise
        public_stage = Path(r"C:\Users\Public\DataWarehouseStaging")
        if public_stage.exists():
            shutil.rmtree(public_stage)
        shutil.copytree(DATASETS_DIR, public_stage)
        try:
            stage_str = str(public_stage).replace("'", "''")
            print("      (Staged CSVs via C:\\Users\\Public\\DataWarehouseStaging for SQL Server service account ACL)")
            return run_sqlcmd_query(server, f"EXEC bronze.load_bronze @data_root_path = N'{stage_str}';")
        finally:
            shutil.rmtree(public_stage, ignore_errors=True)


def render_architecture_diagrams() -> None:
    """Generates clean PNG architecture diagrams alongside the .drawio XML blueprints."""
    DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Medallion Architecture Diagram
    fig, ax = plt.subplots(figsize=(14, 6.2), dpi=160)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 6.2)
    ax.axis("off")
    fig.patch.set_facecolor("#FFFFFF")

    ax.text(
        7.0, 5.85,
        "Enterprise Data Warehouse — Medallion Architecture (SQL Server + Power BI)",
        ha="center", va="center", fontsize=14, fontweight="bold", color="#1B2A4A",
    )

    columns = [
        (0.3, "#EDF2F7", "#4A5568", "SOURCE SYSTEMS", [
            ("CRM Extracts", "cust_info (~18.5K)\nprd_info (397)\nsales_details (~60.4K)", "#DAE8FC", "#3182CE"),
            ("ERP Extracts", "cust_az12 (~18.5K)\nloc_a101 (~18.5K)\npx_cat_g1v2 (37)", "#E9D8FD", "#805AD5"),
        ]),
        (3.1, "#FFF5EB", "#C05621", "BRONZE LAYER", [
            ("Raw Staging (1:1)", "bronze.crm_*\nbronze.erp_*\n\nTRUNCATE + BULK INSERT\nTRY...CATCH + ms Logs", "#FFFFFF", "#DD6B20"),
        ]),
        (5.9, "#EBF4FF", "#3182CE", "SILVER LAYER", [
            ("Cleansed & Conformed", "ROW_NUMBER() Dedup\nCross-System Key Fix\nLEAD() Date Repair\nSales Math Validation\n9 QA Checks (0 Fails)", "#FFFFFF", "#3182CE"),
        ]),
        (8.7, "#FEFCBF", "#B7791F", "GOLD LAYER", [
            ("Star Schema Views", "gold.fact_sales\ngold.dim_customers\ngold.dim_products\ngold.dim_date\n\nSurrogate Keys (0 Orphans)", "#FFFFFF", "#D69E2E"),
        ]),
        (11.5, "#E6FFFA", "#2C7A7B", "POWER BI & DAX", [
            ("Executive Analytics", "Total Sales & AOV\nYoY Growth %\nCategory Pareto Mix\nVIP / Regular / New\nRegional Performance", "#FFFFFF", "#319795"),
        ]),
    ]

    for x, bg, border, header, cards in columns:
        outer = patches.FancyBboxPatch(
            (x, 0.5), 2.25, 4.9, boxstyle="round,pad=0.08,rounding_size=0.15",
            facecolor=bg, edgecolor=border, linewidth=1.8,
        )
        ax.add_patch(outer)
        ax.text(x + 1.125, 5.1, header, ha="center", va="center", fontsize=10, fontweight="bold", color=border)
        if len(cards) == 2:
            ys = [2.85, 0.75]
            h = 1.85
        else:
            ys = [0.85]
            h = 3.85
        for (title, body, cbg, cborder), y in zip(cards, ys):
            box = patches.FancyBboxPatch(
                (x + 0.14, y), 1.97, h, boxstyle="round,pad=0.05,rounding_size=0.1",
                facecolor=cbg, edgecolor=cborder, linewidth=1.2,
            )
            ax.add_patch(box)
            ax.text(x + 1.125, y + h - 0.3, title, ha="center", va="top", fontsize=9.2, fontweight="bold", color="#1A202C")
            ax.text(x + 1.125, y + h / 2 - 0.18, body, ha="center", va="center", fontsize=8.3, color="#2D3748", linespacing=1.45)

    for arrow_x in [2.62, 5.42, 8.22, 11.02]:
        ax.annotate(
            "", xy=(arrow_x + 0.42, 2.95), xytext=(arrow_x, 2.95),
            arrowprops=dict(arrowstyle="-|>,head_length=0.55,head_width=0.35", lw=2.2, color="#2D3748"),
        )

    plt.tight_layout()
    fig.savefig(DIAGRAMS_DIR / "medallion_architecture.png", bbox_inches="tight")
    plt.close(fig)

    # 2. Star Schema ERD Diagram
    fig, ax = plt.subplots(figsize=(13, 6.8), dpi=160)
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 6.8)
    ax.axis("off")
    fig.patch.set_facecolor("#FFFFFF")

    ax.text(
        6.5, 6.45,
        "Gold Layer — Star Schema Data Model (1-to-Many Single-Direction Filtering)",
        ha="center", va="center", fontsize=14, fontweight="bold", color="#1B2A4A",
    )

    def draw_table(x, y, w, h, title, cols, header_color, body_color):
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.12",
            facecolor=body_color, edgecolor=header_color, linewidth=1.8,
        )
        ax.add_patch(rect)
        hdr = patches.FancyBboxPatch(
            (x, y + h - 0.48), w, 0.48, boxstyle="round,pad=0.04,rounding_size=0.12",
            facecolor=header_color, edgecolor=header_color, linewidth=1.0,
        )
        ax.add_patch(hdr)
        ax.text(x + w / 2, y + h - 0.24, title, ha="center", va="center", fontsize=9.8, fontweight="bold", color="white")
        ax.text(x + 0.16, y + h - 0.68, "\n".join(cols), ha="left", va="top", fontsize=8.4, family="monospace", color="#1A202C", linespacing=1.42)

    draw_table(
        0.4, 2.25, 3.3, 3.6, "gold.dim_customers (DIM)",
        [
            "PK customer_key      INT",
            "   customer_id       INT",
            "   customer_number   NVARCHAR",
            "   first_name        NVARCHAR",
            "   last_name         NVARCHAR",
            "   country           NVARCHAR",
            "   marital_status    NVARCHAR",
            "   gender (CRM>ERP)  NVARCHAR",
            "   birthdate         DATE",
            "   create_date       DATE",
        ], "#2B6CB0", "#EBF8FF",
    )

    draw_table(
        4.75, 2.45, 3.5, 3.2, "gold.fact_sales (FACT)",
        [
            "   order_number      NVARCHAR",
            "FK customer_key      INT",
            "FK product_key       INT",
            "FK order_date        DATE",
            "   shipping_date     DATE",
            "   due_date          DATE",
            "   sales_amount      INT",
            "   quantity          INT",
            "   price             INT",
        ], "#B7791F", "#FFFFF0",
    )

    draw_table(
        9.3, 2.1, 3.3, 3.9, "gold.dim_products (DIM)",
        [
            "PK product_key       INT",
            "   product_id        INT",
            "   product_number    NVARCHAR",
            "   product_name      NVARCHAR",
            "   category_id       NVARCHAR",
            "   category          NVARCHAR",
            "   subcategory       NVARCHAR",
            "   maintenance       NVARCHAR",
            "   cost              INT",
            "   product_line      NVARCHAR",
            "   start_date        DATE",
        ], "#6B46C1", "#FAF5FF",
    )

    draw_table(
        4.55, 0.25, 3.9, 1.55, "gold.dim_date (DATE TABLE)",
        [
            "PK date          DATE     |  date_key     INT",
            "   year          INT      |  quarter      INT",
            "   month_number  INT      |  year_month   CHAR(7)",
        ], "#2F855A", "#F0FFF4",
    )

    # 1:* connectors
    ax.annotate("", xy=(4.7, 4.15), xytext=(3.75, 4.15), arrowprops=dict(arrowstyle="-|>,head_length=0.5,head_width=0.3", lw=2, color="#1B2A4A"))
    ax.text(4.22, 4.35, "1 : *", ha="center", fontsize=9.5, fontweight="bold", color="#1B2A4A")

    ax.annotate("", xy=(8.3, 4.15), xytext=(9.25, 4.15), arrowprops=dict(arrowstyle="-|>,head_length=0.5,head_width=0.3", lw=2, color="#1B2A4A"))
    ax.text(8.78, 4.35, "* : 1", ha="center", fontsize=9.5, fontweight="bold", color="#1B2A4A")

    ax.annotate("", xy=(6.5, 2.4), xytext=(6.5, 1.85), arrowprops=dict(arrowstyle="-|>,head_length=0.5,head_width=0.3", lw=2, color="#1B2A4A"))
    ax.text(6.92, 2.12, "1 : *", ha="center", fontsize=9.5, fontweight="bold", color="#1B2A4A")

    plt.tight_layout()
    fig.savefig(DIAGRAMS_DIR / "star_schema_erd.png", bbox_inches="tight")
    plt.close(fig)


def generate_analytics_and_dashboard(server: str, timings: dict[str, float], qa_silver: list, qa_gold: list) -> dict:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    counts_df = query_to_df(
        server,
        """
        SELECT 'bronze.crm_cust_info' AS tbl, COUNT(*) AS row_cnt FROM bronze.crm_cust_info
        UNION ALL SELECT 'bronze.crm_prd_info', COUNT(*) FROM bronze.crm_prd_info
        UNION ALL SELECT 'bronze.crm_sales_details', COUNT(*) FROM bronze.crm_sales_details
        UNION ALL SELECT 'bronze.erp_cust_az12', COUNT(*) FROM bronze.erp_cust_az12
        UNION ALL SELECT 'bronze.erp_loc_a101', COUNT(*) FROM bronze.erp_loc_a101
        UNION ALL SELECT 'bronze.erp_px_cat_g1v2', COUNT(*) FROM bronze.erp_px_cat_g1v2
        UNION ALL SELECT 'silver.crm_cust_info', COUNT(*) FROM silver.crm_cust_info
        UNION ALL SELECT 'silver.crm_prd_info', COUNT(*) FROM silver.crm_prd_info
        UNION ALL SELECT 'silver.crm_sales_details', COUNT(*) FROM silver.crm_sales_details
        UNION ALL SELECT 'gold.dim_customers', COUNT(*) FROM gold.dim_customers
        UNION ALL SELECT 'gold.dim_products', COUNT(*) FROM gold.dim_products
        UNION ALL SELECT 'gold.fact_sales', COUNT(*) FROM gold.fact_sales
        """,
    )
    row_counts = {r["tbl"]: int(r["row_cnt"]) for _, r in counts_df.iterrows()}

    yearly_df = query_to_df(
        server,
        """
        WITH y AS (
            SELECT
                YEAR(order_date) AS sales_year,
                SUM(sales_amount) AS total_sales,
                COUNT(DISTINCT order_number) AS total_orders,
                COUNT(DISTINCT customer_key) AS active_customers,
                SUM(quantity) AS total_units
            FROM gold.fact_sales
            WHERE order_date IS NOT NULL
            GROUP BY YEAR(order_date)
        )
        SELECT
            sales_year, total_sales, total_orders, active_customers, total_units,
            CAST(total_sales * 1.0 / NULLIF(total_orders, 0) AS DECIMAL(10,2)) AS aov
        FROM y ORDER BY sales_year
        """,
    )
    for col in ["sales_year", "total_sales", "total_orders", "active_customers", "total_units"]:
        yearly_df[col] = yearly_df[col].astype(int)
    yearly_df["aov"] = yearly_df["aov"].astype(float)
    yearly_df["yoy_growth_pct"] = yearly_df["total_sales"].pct_change() * 100.0

    monthly_df = query_to_df(
        server,
        """
        SELECT
            FORMAT(order_date, 'yyyy-MM') AS ym,
            SUM(sales_amount) AS monthly_revenue,
            COUNT(DISTINCT order_number) AS monthly_orders
        FROM gold.fact_sales
        WHERE order_date IS NOT NULL
        GROUP BY FORMAT(order_date, 'yyyy-MM')
        ORDER BY ym
        """,
    )
    monthly_df["monthly_revenue"] = monthly_df["monthly_revenue"].astype(int)
    monthly_df["monthly_orders"] = monthly_df["monthly_orders"].astype(int)
    monthly_df["running_total"] = monthly_df["monthly_revenue"].cumsum()

    cat_df = query_to_df(
        server,
        """
        SELECT
            p.category,
            SUM(f.sales_amount) AS total_sales,
            SUM(f.quantity * p.cost) AS total_cogs,
            SUM(f.quantity) AS total_units
        FROM gold.fact_sales f
        INNER JOIN gold.dim_products p ON f.product_key = p.product_key
        GROUP BY p.category
        ORDER BY total_sales DESC
        """,
    )
    for col in ["total_sales", "total_cogs", "total_units"]:
        cat_df[col] = cat_df[col].astype(int)
    cat_df["gross_margin_pct"] = (cat_df["total_sales"] - cat_df["total_cogs"]) / cat_df["total_sales"] * 100.0
    cat_df["share_pct"] = cat_df["total_sales"] / cat_df["total_sales"].sum() * 100.0

    country_df = query_to_df(
        server,
        """
        SELECT
            c.country,
            COUNT(DISTINCT c.customer_key) AS buyers,
            COUNT(DISTINCT f.order_number) AS orders,
            SUM(f.sales_amount) AS total_sales
        FROM gold.fact_sales f
        INNER JOIN gold.dim_customers c ON f.customer_key = c.customer_key
        GROUP BY c.country
        ORDER BY total_sales DESC
        """,
    )
    for col in ["buyers", "orders", "total_sales"]:
        country_df[col] = country_df[col].astype(int)

    cohort_df = query_to_df(
        server,
        """
        WITH cs AS (
            SELECT
                c.customer_key,
                SUM(f.sales_amount) AS total_spend,
                DATEDIFF(MONTH, MIN(f.order_date), MAX(f.order_date)) AS lifespan_months
            FROM gold.fact_sales f
            INNER JOIN gold.dim_customers c ON f.customer_key = c.customer_key
            WHERE f.order_date IS NOT NULL
            GROUP BY c.customer_key
        ),
        seg AS (
            SELECT
                CASE
                    WHEN lifespan_months >= 12 AND total_spend >= 5000 THEN 'VIP'
                    WHEN lifespan_months >= 12 AND total_spend < 5000 THEN 'Regular'
                    ELSE 'New'
                END AS customer_segment,
                total_spend
            FROM cs
        )
        SELECT
            customer_segment,
            COUNT(*) AS customer_count,
            SUM(total_spend) AS segment_revenue
        FROM seg
        GROUP BY customer_segment
        ORDER BY segment_revenue DESC
        """,
    )
    cohort_df["customer_count"] = cohort_df["customer_count"].astype(int)
    cohort_df["segment_revenue"] = cohort_df["segment_revenue"].astype(int)

    # Chart 1: Executive Revenue & Running Total
    plt.style.use("seaborn-v0_8-whitegrid")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.2), dpi=150)

    bars = ax1.bar(yearly_df["sales_year"].astype(str), yearly_df["total_sales"] / 1e6, color="#2B6CB0", width=0.55)
    ax1.set_title("Annual Revenue & YoY Growth (Gold Star Schema)", fontweight="bold", fontsize=11.5)
    ax1.set_ylabel("Revenue ($ Millions)")
    for b, (_, row) in zip(bars, yearly_df.iterrows()):
        yoy = f"\n(+{row['yoy_growth_pct']:.1f}%)" if pd.notna(row["yoy_growth_pct"]) else ""
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.15, f"${row['total_sales']/1e6:.2f}M{yoy}", ha="center", va="bottom", fontsize=9, fontweight="bold")
    ax1.set_ylim(0, (yearly_df["total_sales"].max() / 1e6) * 1.25)

    x_idx = np.arange(len(monthly_df))
    ax2.bar(x_idx, monthly_df["monthly_revenue"] / 1e6, color="#90CDF4", label="Monthly Revenue ($M)")
    ax2_r = ax2.twinx()
    ax2_r.plot(x_idx, monthly_df["running_total"] / 1e6, color="#1A365D", linewidth=2.2, label="Cumulative Running Total ($M)")
    ax2.set_title("Monthly Revenue Trend & Cumulative Running Total", fontweight="bold", fontsize=11.5)
    ax2.set_ylabel("Monthly Revenue ($M)")
    ax2_r.set_ylabel("Cumulative Sales ($M)")
    step = max(1, len(monthly_df) // 8)
    ax2.set_xticks(x_idx[::step])
    ax2.set_xticklabels(monthly_df["ym"].iloc[::step], rotation=35, ha="right", fontsize=8.5)
    ax2_r.grid(False)

    plt.tight_layout()
    fig.savefig(FIGURES_DIR / "executive_overview.png", bbox_inches="tight")
    plt.close(fig)

    # Chart 2: Category Mix, Country Performance & Customer Cohorts
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8), dpi=150)

    axes[0].barh(cat_df["category"][::-1], cat_df["total_sales"][::-1] / 1e6, color=["#81E6D9", "#9F7AEA", "#4299E1", "#2B6CB0"])
    axes[0].set_title("Revenue by Product Category ($M)", fontweight="bold", fontsize=11)
    axes[0].set_xlabel("Sales ($ Millions)")
    for i, (_, r) in enumerate(cat_df[::-1].iterrows()):
        axes[0].text(r["total_sales"] / 1e6 + 0.1, i, f"{r['share_pct']:.1f}% ({r['gross_margin_pct']:.0f}% GM)", va="center", fontsize=8.5)
    axes[0].set_xlim(0, (cat_df["total_sales"].max() / 1e6) * 1.42)

    top_c = country_df.head(7)
    axes[1].barh(top_c["country"][::-1], top_c["total_sales"][::-1] / 1e6, color="#319795")
    axes[1].set_title("Regional Revenue by Country ($M)", fontweight="bold", fontsize=11)
    axes[1].set_xlabel("Sales ($ Millions)")

    colors_seg = {"VIP": "#D69E2E", "Regular": "#3182CE", "New": "#A0AEC0"}
    axes[2].pie(
        cohort_df["segment_revenue"],
        labels=[f"{r['customer_segment']}\n({r['customer_count']:,} custs)" for _, r in cohort_df.iterrows()],
        autopct="%1.1f%%",
        colors=[colors_seg.get(s, "#CBD5E0") for s in cohort_df["customer_segment"]],
        startangle=140,
        wedgeprops={"edgecolor": "white", "linewidth": 1.5},
    )
    axes[2].set_title("Revenue Share by Customer Cohort", fontweight="bold", fontsize=11)

    plt.tight_layout()
    fig.savefig(FIGURES_DIR / "category_and_cohort_mix.png", bbox_inches="tight")
    plt.close(fig)

    # KPI Summary
    total_sales = int(yearly_df["total_sales"].sum())
    total_orders = int(yearly_df["total_orders"].sum())
    total_cogs = int(cat_df["total_cogs"].sum())
    gross_margin_pct = round((total_sales - total_cogs) / total_sales * 100.0, 2)
    aov = round(total_sales / total_orders, 2)
    latest_yoy = round(float(yearly_df["yoy_growth_pct"].iloc[-1]), 2) if len(yearly_df) >= 2 else 0.0

    # Generate Interactive 3-Page HTML Executive Dashboard (Power BI Mirror)
    payload = {
        "kpis": {
            "total_sales": total_sales,
            "total_orders": total_orders,
            "aov": aov,
            "gross_margin_pct": gross_margin_pct,
            "latest_yoy_pct": latest_yoy,
            "active_customers": row_counts["gold.dim_customers"],
            "active_products": row_counts["gold.dim_products"],
        },
        "yearly": yearly_df.fillna(0).to_dict(orient="records"),
        "monthly": monthly_df.to_dict(orient="records"),
        "categories": cat_df.round(2).to_dict(orient="records"),
        "countries": country_df.to_dict(orient="records"),
        "cohorts": cohort_df.to_dict(orient="records"),
    }

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Enterprise Data Warehouse — Executive Analytics Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
  :root {{ --bg:#0f172a; --card:#1e293b; --border:#334155; --text:#f8fafc; --muted:#94a3b8; --accent:#38bdf8; --gold:#f59e0b; --green:#10b981; }}
  * {{ box-sizing:border-box; margin:0; padding:0; font-family:Inter,system-ui,-apple-system,sans-serif; }}
  body {{ background:var(--bg); color:var(--text); padding:24px; }}
  .header {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:20px; border-bottom:1px solid var(--border); padding-bottom:14px; flex-wrap:wrap; gap:12px; }}
  .badge {{ background:#1e3a5f; color:var(--accent); padding:6px 12px; border-radius:999px; font-size:12px; font-weight:600; }}
  .tabs {{ display:flex; gap:10px; margin-bottom:20px; }}
  .tab {{ background:var(--card); color:var(--muted); border:1px solid var(--border); padding:10px 18px; border-radius:8px; cursor:pointer; font-weight:600; }}
  .tab.active {{ background:var(--accent); color:#0f172a; border-color:var(--accent); }}
  .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:14px; margin-bottom:22px; }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:16px; }}
  .kpi-label {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:0.05em; }}
  .kpi-value {{ font-size:26px; font-weight:700; margin-top:6px; color:var(--text); }}
  .kpi-sub {{ font-size:12px; color:var(--green); margin-top:4px; }}
  .charts-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(440px,1fr)); gap:18px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:18px; }}
  .card h3 {{ font-size:15px; margin-bottom:12px; color:#e2e8f0; }}
  .page {{ display:none; }}
  .page.active {{ display:block; }}
  table {{ width:100%; border-collapse:collapse; margin-top:8px; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid var(--border); }}
  th {{ color:var(--muted); font-weight:600; }}
</style>
</head>
<body>
<div class="header">
  <div>
    <h1 style="font-size:22px;">Enterprise Data Warehouse — Executive Analytics</h1>
    <p style="color:var(--muted);font-size:13px;margin-top:4px;">SQL Server Medallion Architecture (Bronze &rarr; Silver &rarr; Gold Star Schema) &bull; Power BI Report Mirror</p>
  </div>
  <span class="badge">Live Gold Views &bull; 0 QA Failures</span>
</div>

<div class="kpi-grid">
  <div class="kpi"><div class="kpi-label">Total Revenue</div><div class="kpi-value">${total_sales/1e6:.2f}M</div><div class="kpi-sub">Latest YoY: +{latest_yoy:.1f}%</div></div>
  <div class="kpi"><div class="kpi-label">Total Orders</div><div class="kpi-value">{total_orders:,}</div><div class="kpi-sub">{row_counts['gold.fact_sales']:,} line items</div></div>
  <div class="kpi"><div class="kpi-label">Avg Order Value (AOV)</div><div class="kpi-value">${aov:,.2f}</div><div class="kpi-sub">Conformed CRM + ERP</div></div>
  <div class="kpi"><div class="kpi-label">Gross Margin %</div><div class="kpi-value">{gross_margin_pct:.1f}%</div><div class="kpi-sub">{row_counts['gold.dim_products']} active SKUs</div></div>
  <div class="kpi"><div class="kpi-label">Conformed Customers</div><div class="kpi-value">{row_counts['gold.dim_customers']:,}</div><div class="kpi-sub">0 Orphan Foreign Keys</div></div>
</div>

<div class="tabs">
  <button class="tab active" onclick="showPage('p1', this)">Page 1: Executive Overview</button>
  <button class="tab" onclick="showPage('p2', this)">Page 2: Product Category Pareto</button>
  <button class="tab" onclick="showPage('p3', this)">Page 3: Cohorts &amp; Regional</button>
</div>

<div id="p1" class="page active">
  <div class="charts-grid">
    <div class="card"><h3>Annual Revenue ($M)</h3><canvas id="yearlyChart"></canvas></div>
    <div class="card"><h3>Monthly Revenue &amp; Cumulative Running Total ($M)</h3><canvas id="monthlyChart"></canvas></div>
  </div>
</div>

<div id="p2" class="page">
  <div class="charts-grid">
    <div class="card"><h3>Product Category Revenue ($M)</h3><canvas id="catChart"></canvas></div>
    <div class="card"><h3>Category Margin &amp; Mix Summary</h3><table id="catTable"></table></div>
  </div>
</div>

<div id="p3" class="page">
  <div class="charts-grid">
    <div class="card"><h3>Customer Cohort Revenue Share (VIP / Regular / New)</h3><canvas id="cohortChart"></canvas></div>
    <div class="card"><h3>Regional Revenue by Country ($M)</h3><canvas id="countryChart"></canvas></div>
  </div>
</div>

<script>
const DATA = {json.dumps(payload)};
function showPage(id, btn) {{
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  btn.classList.add('active');
}}
const gridColor = 'rgba(148,163,184,0.15)';
const tickColor = '#94a3b8';

new Chart(document.getElementById('yearlyChart'), {{
  type:'bar',
  data:{{ labels: DATA.yearly.map(d=>d.sales_year), datasets:[{{ label:'Revenue ($M)', data:DATA.yearly.map(d=>(d.total_sales/1e6).toFixed(2)), backgroundColor:'#38bdf8', borderRadius:6 }}] }},
  options:{{ scales:{{ y:{{ grid:{{color:gridColor}}, ticks:{{color:tickColor}} }}, x:{{ ticks:{{color:tickColor}} }} }}, plugins:{{ legend:{{labels:{{color:'#f8fafc'}}}} }} }}
}});

new Chart(document.getElementById('monthlyChart'), {{
  type:'line',
  data:{{ labels: DATA.monthly.map(d=>d.ym), datasets:[
    {{ label:'Monthly ($M)', data:DATA.monthly.map(d=>(d.monthly_revenue/1e6).toFixed(2)), borderColor:'#38bdf8', backgroundColor:'rgba(56,189,248,0.18)', fill:true, tension:0.25, yAxisID:'y' }},
    {{ label:'Running Total ($M)', data:DATA.monthly.map(d=>(d.running_total/1e6).toFixed(2)), borderColor:'#f59e0b', tension:0.2, yAxisID:'y1' }}
  ] }},
  options:{{ scales:{{ y:{{ position:'left', grid:{{color:gridColor}}, ticks:{{color:tickColor}} }}, y1:{{ position:'right', grid:{{drawOnChartArea:false}}, ticks:{{color:'#f59e0b'}} }}, x:{{ ticks:{{color:tickColor, maxTicksLimit:10}} }} }}, plugins:{{ legend:{{labels:{{color:'#f8fafc'}}}} }} }}
}});

new Chart(document.getElementById('catChart'), {{
  type:'bar',
  data:{{ labels: DATA.categories.map(d=>d.category), datasets:[{{ label:'Revenue ($M)', data:DATA.categories.map(d=>(d.total_sales/1e6).toFixed(2)), backgroundColor:['#38bdf8','#818cf8','#34d399','#fbbf24'], borderRadius:6 }}] }},
  options:{{ indexAxis:'y', scales:{{ x:{{ grid:{{color:gridColor}}, ticks:{{color:tickColor}} }}, y:{{ ticks:{{color:tickColor}} }} }}, plugins:{{ legend:{{display:false}} }} }}
}});

const tbl = document.getElementById('catTable');
tbl.innerHTML = '<tr><th>Category</th><th>Revenue</th><th>Share %</th><th>Gross Margin %</th><th>Units</th></tr>' +
  DATA.categories.map(c => `<tr><td>${{c.category}}</td><td>$${{(c.total_sales/1e6).toFixed(2)}}M</td><td>${{c.share_pct}}%</td><td>${{c.gross_margin_pct}}%</td><td>${{c.total_units.toLocaleString()}}</td></tr>`).join('');

new Chart(document.getElementById('cohortChart'), {{
  type:'doughnut',
  data:{{ labels: DATA.cohorts.map(d=>`${{d.customer_segment}} (${{d.customer_count.toLocaleString()}})`), datasets:[{{ data:DATA.cohorts.map(d=>d.segment_revenue), backgroundColor:['#f59e0b','#38bdf8','#94a3b8'] }}] }},
  options:{{ plugins:{{ legend:{{labels:{{color:'#f8fafc'}}}} }} }}
}});

new Chart(document.getElementById('countryChart'), {{
  type:'bar',
  data:{{ labels: DATA.countries.map(d=>d.country), datasets:[{{ label:'Revenue ($M)', data:DATA.countries.map(d=>(d.total_sales/1e6).toFixed(2)), backgroundColor:'#10b981', borderRadius:6 }}] }},
  options:{{ indexAxis:'y', scales:{{ x:{{ grid:{{color:gridColor}}, ticks:{{color:tickColor}} }}, y:{{ ticks:{{color:tickColor}} }} }}, plugins:{{ legend:{{display:false}} }} }}
}});
</script>
</body>
</html>
"""
    (POWERBI_DIR / "executive_dashboard.html").write_text(html, encoding="utf-8")

    summary = {
        "server": server,
        "timings_seconds": timings,
        "row_counts": row_counts,
        "qa_silver": qa_silver,
        "qa_gold": qa_gold,
        "kpis": payload["kpis"],
        "yearly": payload["yearly"],
        "categories": payload["categories"],
        "cohorts": payload["cohorts"],
    }
    (REPORTS_DIR / "etl_execution_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full SQL Server Medallion Data Warehouse ETL & QA pipeline")
    parser.add_argument("--server", default=r".\SQLEXPRESS", help="SQL Server instance name (default: .\\SQLEXPRESS)")
    parser.add_argument("--regenerate", action="store_true", help="Regenerate source CSV extracts before loading")
    args = parser.parse_args()

    t_total = time.perf_counter()
    timings: dict[str, float] = {}

    ensure_datasets(regenerate=args.regenerate)

    print(f"[2/6] Initializing DataWarehouse database & Medallion schemas on {args.server} ...")
    t0 = time.perf_counter()
    run_sqlcmd_file(args.server, SCRIPTS_DIR / "init_database.sql")
    timings["init_database"] = round(time.perf_counter() - t0, 3)

    print("[3/6] Deploying & executing Bronze Layer (BULK INSERT) ...")
    t0 = time.perf_counter()
    run_sqlcmd_file(args.server, SCRIPTS_DIR / "bronze" / "ddl_bronze.sql", "DataWarehouse")
    run_sqlcmd_file(args.server, SCRIPTS_DIR / "bronze" / "proc_load_bronze.sql", "DataWarehouse")
    bronze_out = execute_bronze_load(args.server)
    timings["bronze_load"] = round(time.perf_counter() - t0, 3)
    for ln in bronze_out.splitlines():
        if ln.strip():
            print("     ", ln.strip())

    print("[4/6] Deploying & executing Silver Layer (Cleansing & Conformance) ...")
    t0 = time.perf_counter()
    run_sqlcmd_file(args.server, SCRIPTS_DIR / "silver" / "ddl_silver.sql", "DataWarehouse")
    run_sqlcmd_file(args.server, SCRIPTS_DIR / "silver" / "proc_load_silver.sql", "DataWarehouse")
    silver_out = run_sqlcmd_query(args.server, "EXEC silver.load_silver;")
    timings["silver_load"] = round(time.perf_counter() - t0, 3)
    for ln in silver_out.splitlines():
        if ln.strip():
            print("     ", ln.strip())

    print("[5/6] Deploying Gold Star Schema Views & Running Automated QA Suites ...")
    t0 = time.perf_counter()
    run_sqlcmd_file(args.server, SCRIPTS_DIR / "gold" / "ddl_gold.sql", "DataWarehouse")
    run_sqlcmd_file(args.server, SCRIPTS_DIR / "gold" / "scd_type2_incremental.sql", "DataWarehouse")
    timings["gold_deploy"] = round(time.perf_counter() - t0, 3)

    qa_silver = run_qa_script(args.server, TESTS_DIR / "quality_checks_silver.sql")
    qa_gold = run_qa_script(args.server, TESTS_DIR / "quality_checks_gold.sql")
    assert len(qa_silver) == 9, f"Expected 9 Silver QA checks, got {len(qa_silver)}"
    assert len(qa_gold) == 5, f"Expected 5 Gold QA checks, got {len(qa_gold)}"

    failed = [c for c in (qa_silver + qa_gold) if c["fail_count"] != 0]
    if failed:
        raise AssertionError(f"Data Quality Assertions FAILED: {failed}")
    print(f"      ALL 14 QA ASSERTIONS PASSED (9 Silver + 5 Gold, 0 failing rows!)")

    timings["total_etl_pipeline"] = round(time.perf_counter() - t_total, 3)

    print("[6/6] Rendering architecture diagrams, analytics charts & Power BI HTML dashboard ...")
    render_architecture_diagrams()
    summary = generate_analytics_and_dashboard(args.server, timings, qa_silver, qa_gold)

    print("\n================ PIPELINE SUMMARY ================")
    print(f"Total ETL Runtime : {timings['total_etl_pipeline']:.2f}s (Bronze {timings['bronze_load']:.2f}s | Silver {timings['silver_load']:.2f}s | Gold {timings['gold_deploy']:.2f}s)")
    print(f"Gold Fact Sales   : {summary['row_counts']['gold.fact_sales']:,} rows")
    print(f"Gold Customers    : {summary['row_counts']['gold.dim_customers']:,} rows")
    print(f"Gold Products     : {summary['row_counts']['gold.dim_products']:,} rows")
    print(f"Total Revenue     : ${summary['kpis']['total_sales']:,} | AOV: ${summary['kpis']['aov']:,.2f} | GM%: {summary['kpis']['gross_margin_pct']}%")
    print(f"Dashboard Output  : {POWERBI_DIR / 'executive_dashboard.html'}")
    print("==================================================")


if __name__ == "__main__":
    main()
