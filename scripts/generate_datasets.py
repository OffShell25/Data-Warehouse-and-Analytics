"""
Deterministic generator for realistic CRM & ERP enterprise source datasets.

Produces 6 CSV extracts matching the Medallion Data Warehouse specification:
  CRM (datasets/source_crm/):
    - cust_info.csv      (~18,494 rows)
    - prd_info.csv       (~397 rows)
    - sales_details.csv  (~60,398 rows)
  ERP (datasets/source_erp/):
    - cust_az12.csv      (~18,484 rows)
    - loc_a101.csv       (~18,484 rows)
    - px_cat_g1v2.csv    (~37 rows)

Intentionally embeds the 6 real-world enterprise data quality issues handled
by the Silver ETL pipeline (duplicate/NULL PKs, whitespace & code drift,
cross-system key mismatches, overlapping product history dates, malformed
integer dates, and broken sales math).
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path
import numpy as np


SEED = 42
ROOT = Path(__file__).resolve().parent.parent
CRM_DIR = ROOT / "datasets" / "source_crm"
ERP_DIR = ROOT / "datasets" / "source_erp"


CATEGORIES = [
    ("AC_BR", "Accessories", "Bike Racks", "Yes"),
    ("AC_BS", "Accessories", "Bike Stands", "No"),
    ("AC_BC", "Accessories", "Bottles and Cages", "No"),
    ("AC_CL", "Accessories", "Cleaners", "Yes"),
    ("AC_FE", "Accessories", "Fenders", "No"),
    ("AC_HE", "Accessories", "Helmets", "Yes"),
    ("AC_HP", "Accessories", "Hydration Packs", "No"),
    ("AC_LI", "Accessories", "Lights", "Yes"),
    ("AC_LO", "Accessories", "Locks", "Yes"),
    ("AC_PA", "Accessories", "Panniers", "No"),
    ("AC_PU", "Accessories", "Pumps", "Yes"),
    ("AC_TT", "Accessories", "Tires and Tubes", "Yes"),
    ("BI_MB", "Bikes", "Mountain Bikes", "Yes"),
    ("BI_RB", "Bikes", "Road Bikes", "Yes"),
    ("BI_TB", "Bikes", "Touring Bikes", "Yes"),
    ("CL_BS", "Clothing", "Bib-Shorts", "No"),
    ("CL_CA", "Clothing", "Caps", "No"),
    ("CL_GL", "Clothing", "Gloves", "No"),
    ("CL_JE", "Clothing", "Jerseys", "No"),
    ("CL_SH", "Clothing", "Shorts", "No"),
    ("CL_SO", "Clothing", "Socks", "No"),
    ("CL_TI", "Clothing", "Tights", "No"),
    ("CL_VE", "Clothing", "Vests", "No"),
    ("CO_BB", "Components", "Bottom Brackets", "Yes"),
    ("CO_BR", "Components", "Brakes", "Yes"),
    ("CO_CH", "Components", "Chains", "Yes"),
    ("CO_CS", "Components", "Cranksets", "Yes"),
    ("CO_DE", "Components", "Derailleurs", "Yes"),
    ("CO_FO", "Components", "Forks", "Yes"),
    ("CO_HB", "Components", "Handlebars", "No"),
    ("CO_HS", "Components", "Headsets", "No"),
    ("CO_MF", "Components", "Mountain Frames", "Yes"),
    ("CO_PD", "Components", "Pedals", "No"),
    ("CO_RF", "Components", "Road Frames", "Yes"),
    ("CO_SA", "Components", "Saddles", "No"),
    ("CO_TF", "Components", "Touring Frames", "Yes"),
    ("CO_WH", "Components", "Wheels", "Yes"),
]

FIRST_NAMES = [
    "Jon", "Eugene", "Ruben", "Christy", "Elizabeth", "Julio", "Janet", "Marco",
    "Rob", "Shannon", "Jacquelyn", "Curtis", "Lauren", "Ian", "Sydney", "Chloe",
    "Wyatt", "Lucas", "Jordan", "Aarav", "Priya", "Rohan", "Ananya", "Liam",
    "Noah", "Emma", "Olivia", "Sophia", "Mason", "Ethan", "Maya", "Hannah",
    "Daniel", "David", "Grace", "Natalie", "Caleb", "Ryan", "Owen", "Nora",
]

LAST_NAMES = [
    "Yang", "Huang", "Torres", "Zhu", "Johnson", "Ruiz", "Alvarez", "Mehta",
    "Verhoff", "Carlson", "Suarez", "Lu", "Walker", "Jenkins", "Evans", "Young",
    "Hill", "Sharma", "Patel", "Kapoor", "Miller", "Wilson", "Moore", "Taylor",
    "Anderson", "Thomas", "Jackson", "White", "Harris", "Martin", "Garcia", "Clark",
]

COUNTRIES_RAW = [
    ("United States", 0.30),
    ("US", 0.06),
    ("USA", 0.05),
    ("Australia", 0.16),
    ("United Kingdom", 0.12),
    ("Germany", 0.08),
    ("DE", 0.05),
    ("France", 0.09),
    ("Canada", 0.07),
    ("", 0.015),
    ("   ", 0.005),
]

CATEGORY_PRICE_RANGES = {
    "Bikes": (750, 3400),
    "Components": (65, 1150),
    "Clothing": (18, 120),
    "Accessories": (12, 160),
}

LINE_MAP = {
    "Bikes": ["M", "R", "T"],
    "Components": ["M", "R", "T", "S"],
    "Clothing": ["S", "M", "R"],
    "Accessories": ["S", "T", "M"],
}


def _write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def generate_all() -> dict[str, int]:
    rng = np.random.default_rng(SEED)

    # 1. ERP px_cat_g1v2.csv (37 rows)
    px_rows = [[cid, cat, sub, maint] for cid, cat, sub, maint in CATEGORIES]
    _write_csv(ERP_DIR / "px_cat_g1v2.csv", ["ID", "CAT", "SUBCAT", "MAINTENANCE"], px_rows)

    # 2. CRM cust_info.csv (~18,494 rows) + ERP cust_az12.csv & loc_a101.csv (18,484 unique)
    n_unique_customers = 18484
    base_id = 11000
    crm_cust_rows: list[list[object]] = []
    erp_az12_rows: list[list[object]] = []
    erp_loc_rows: list[list[object]] = []

    country_vals = [c for c, _ in COUNTRIES_RAW]
    country_probs = np.array([p for _, p in COUNTRIES_RAW], dtype=float)
    country_probs /= country_probs.sum()

    valid_customer_ids: list[int] = []
    start_create = date(2020, 1, 5)

    for idx in range(n_unique_customers):
        cst_id = base_id + idx
        valid_customer_ids.append(cst_id)
        cst_key = f"AW{cst_id:08d}"
        fn = FIRST_NAMES[int(rng.integers(0, len(FIRST_NAMES)))]
        ln = LAST_NAMES[int(rng.integers(0, len(LAST_NAMES)))]

        # Inject leading/trailing whitespace into ~8% of customer names
        if rng.random() < 0.08:
            fn = f" {fn}  "
        if rng.random() < 0.08:
            ln = f"{ln}  "

        marital = str(rng.choice(["M", "S", ""], p=[0.52, 0.45, 0.03]))
        true_gender = str(rng.choice(["M", "F"], p=[0.51, 0.49]))
        # 12% missing gender in CRM so ERP fallback is exercised; 4% conflict where CRM wins
        crm_gndr = "" if rng.random() < 0.12 else true_gender
        create_dt = start_create + timedelta(days=int(rng.integers(0, 1460)))

        crm_cust_rows.append([cst_id, cst_key, fn, ln, marital, crm_gndr, create_dt.isoformat()])

        # Inject 6 duplicate customer updates (older timestamps) to test ROW_NUMBER() dedup
        if idx in (12, 105, 512, 2048, 8192, 15000):
            older_dt = create_dt - timedelta(days=int(rng.integers(30, 180)))
            crm_cust_rows.append([cst_id, cst_key, f" {fn.strip()} ", ln, "S", "", older_dt.isoformat()])

        # ERP cust_az12: ~75% carry stray 'NAS' prefix; ~1% have invalid future birthdates
        erp_cid = f"NAS{cst_key}" if rng.random() < 0.75 else cst_key
        if rng.random() < 0.005:
            bdate = date(2099, 1, 1)  # Impossible future birthdate -> cleaned to NULL in Silver
        else:
            bdate = date(1948, 1, 1) + timedelta(days=int(rng.integers(0, 20500)))

        # Gender coding inconsistency & intentional CRM-vs-ERP conflicts
        if rng.random() < 0.04:
            erp_gen_raw = "Female" if true_gender == "M" else "Male"
        else:
            erp_gen_raw = (
                str(rng.choice(["Male", "M", "M ", ""], p=[0.55, 0.30, 0.08, 0.07]))
                if true_gender == "M"
                else str(rng.choice(["Female", "F", "F ", ""], p=[0.55, 0.30, 0.08, 0.07]))
            )
        erp_az12_rows.append([erp_cid, bdate.isoformat(), erp_gen_raw])

        # ERP loc_a101: hyphenated customer ID ('AW-00011000') + messy country codes
        loc_cid = f"AW-{cst_id:08d}"
        cntry = str(rng.choice(country_vals, p=country_probs))
        erp_loc_rows.append([loc_cid, cntry])

    # Inject 4 corrupt NULL primary key rows into CRM cust_info
    for k in range(4):
        crm_cust_rows.append(["", f"AW9999900{k}", "Unknown", "Record", "", "", ""])

    _write_csv(
        CRM_DIR / "cust_info.csv",
        ["cst_id", "cst_key", "cst_firstname", "cst_lastname", "cst_marital_status", "cst_gndr", "cst_create_date"],
        crm_cust_rows,
    )
    _write_csv(ERP_DIR / "cust_az12.csv", ["CID", "BDATE", "GEN"], erp_az12_rows)
    _write_csv(ERP_DIR / "loc_a101.csv", ["CID", "CNTRY"], erp_loc_rows)

    # 3. CRM prd_info.csv (397 rows: ~295 current active + ~102 historical versions with broken end dates)
    crm_prd_rows: list[list[object]] = []
    active_products: list[dict[str, object]] = []
    prd_id_counter = 210

    # Distribute 295 unique products across the 37 categories
    for p_idx in range(295):
        cat_id_erp, cat_name, subcat_name, _ = CATEGORIES[p_idx % len(CATEGORIES)]
        cat_prefix_crm = cat_id_erp.replace("_", "-")  # e.g., CO-RF (hyphen in CRM, underscore in ERP!)
        sku_core = f"{subcat_name[:2].upper()}-{cat_prefix_crm[3:]}{p_idx:02d}-{38 + (p_idx % 24)}"
        full_prd_key = f"{cat_prefix_crm}-{sku_core}"
        prd_nm = f"{subcat_name} Model {p_idx + 1:03d}"
        lo, hi = CATEGORY_PRICE_RANGES[cat_name]
        base_price = int(rng.integers(lo, hi))
        base_cost = max(5, int(base_price * rng.uniform(0.48, 0.72)))
        line_code = str(rng.choice(LINE_MAP[cat_name]))

        # ~34% of products have historical price/cost revisions (creating 102 historical rows -> 397 total!)
        if p_idx < 102:
            hist_start = date(2020, 7, 1)
            curr_start = date(2022, 7, 1)
            # Intentional bug: prd_end_dt < prd_start_dt (fixed via LEAD() - 1 in Silver!)
            broken_end = date(2019, 12, 31)
            hist_cost = max(4, int(base_cost * 0.90))
            crm_prd_rows.append([
                prd_id_counter,
                full_prd_key,
                prd_nm,
                hist_cost,
                line_code,
                hist_start.isoformat(),
                broken_end.isoformat(),
            ])
            prd_id_counter += 1

            crm_prd_rows.append([
                prd_id_counter,
                full_prd_key,
                prd_nm,
                "" if p_idx % 29 == 0 else base_cost,  # Occasional NULL cost -> ISNULL(..., 0)
                line_code,
                curr_start.isoformat(),
                "",
            ])
            prd_id_counter += 1
        else:
            curr_start = date(2021, 1, 1) + timedelta(days=int(rng.integers(0, 365)))
            crm_prd_rows.append([
                prd_id_counter,
                full_prd_key,
                prd_nm,
                "" if p_idx % 37 == 0 else base_cost,
                line_code,
                curr_start.isoformat(),
                "",
            ])
            prd_id_counter += 1

        active_products.append({
            "sku": sku_core,  # SUBSTRING(prd_key, 7, LEN(prd_key))
            "cat_name": cat_name,
            "price": base_price,
        })

    _write_csv(
        CRM_DIR / "prd_info.csv",
        ["prd_id", "prd_key", "prd_nm", "prd_cost", "prd_line", "prd_start_dt", "prd_end_dt"],
        crm_prd_rows,
    )

    # 4. CRM sales_details.csv (60,398 rows across 2021-2024 with realistic seasonality & growth)
    n_sales = 60398
    sales_rows: list[list[object]] = []

    # Weight product popularity realistically (Accessories/Clothing high frequency, Bikes high ticket)
    cat_weights = {"Accessories": 3.5, "Clothing": 2.4, "Components": 1.6, "Bikes": 1.4}
    prod_probs = np.array([cat_weights[str(p["cat_name"])] for p in active_products], dtype=float)
    prod_probs /= prod_probs.sum()

    # Concentrate repeat purchases on a subset of customers to produce VIP / Regular / New cohorts
    vip_customers = valid_customer_ids[:2200]
    regular_customers = valid_customer_ids[2200:11500]
    new_customers = valid_customer_ids[11500:]

    # Build calendar distribution across 2021..2024 with YoY growth and Q4 holiday peaks
    all_days = [date(2021, 1, 1) + timedelta(days=d) for d in range(1461)]  # 2021-01-01 to 2024-12-31
    day_weights = []
    for d in all_days:
        year_mult = {2021: 0.72, 2022: 0.90, 2023: 1.15, 2024: 1.38}[d.year]
        month_mult = 1.35 if d.month in (11, 12) else (1.12 if d.month in (5, 6, 7) else 0.95)
        day_weights.append(year_mult * month_mult)
    day_probs = np.array(day_weights, dtype=float)
    day_probs /= day_probs.sum()

    sampled_day_indices = rng.choice(len(all_days), size=n_sales, p=day_probs)
    sampled_prod_indices = rng.choice(len(active_products), size=n_sales, p=prod_probs)

    ord_counter = 43697
    for i in range(n_sales):
        # Group ~1-3 line items per order
        if i == 0 or rng.random() < 0.62:
            ord_counter += 1
            tier = rng.random()
            if tier < 0.32:
                cust_id = int(vip_customers[int(rng.integers(0, len(vip_customers)))])
            elif tier < 0.80:
                cust_id = int(regular_customers[int(rng.integers(0, len(regular_customers)))])
            else:
                cust_id = int(new_customers[int(rng.integers(0, len(new_customers)))])
            order_dt = all_days[int(sampled_day_indices[i])]
            ship_dt = order_dt + timedelta(days=int(rng.integers(4, 10)))
            due_dt = order_dt + timedelta(days=12)

        prod = active_products[int(sampled_prod_indices[i])]
        sku = str(prod["sku"])
        unit_price = int(prod["price"])
        qty = int(rng.choice([1, 2, 3, 4], p=[0.74, 0.17, 0.06, 0.03]))
        sales_val: object = unit_price * qty
        price_val: object = unit_price

        order_dt_int: object = int(order_dt.strftime("%Y%m%d"))
        ship_dt_int = int(ship_dt.strftime("%Y%m%d"))
        due_dt_int = int(due_dt.strftime("%Y%m%d"))

        # Inject Bug #5: broken integer-encoded dates (0 or invalid length like 32154)
        r_date = rng.random()
        if r_date < 0.0005:
            order_dt_int = 0
        elif r_date < 0.0008:
            order_dt_int = 32154

        # Inject Bug #6: broken sales math (negative, zero, NULL, mismatch, or negative/NULL price)
        r_math = rng.random()
        if r_math < 0.002:
            sales_val = -abs(unit_price * qty)
        elif r_math < 0.004:
            sales_val = 0
        elif r_math < 0.006:
            sales_val = ""
        elif r_math < 0.008:
            sales_val = unit_price * qty + 99  # Mismatched total
        elif r_math < 0.010:
            price_val = -abs(unit_price)
        elif r_math < 0.012:
            price_val = ""

        sales_rows.append([
            f"SO{ord_counter}",
            sku,
            cust_id,
            order_dt_int,
            ship_dt_int,
            due_dt_int,
            sales_val,
            qty,
            price_val,
        ])

    _write_csv(
        CRM_DIR / "sales_details.csv",
        [
            "sls_ord_num",
            "sls_prd_key",
            "sls_cust_id",
            "sls_order_dt",
            "sls_ship_dt",
            "sls_due_dt",
            "sls_sales",
            "sls_quantity",
            "sls_price",
        ],
        sales_rows,
    )

    counts = {
        "crm_cust_info": len(crm_cust_rows),
        "crm_prd_info": len(crm_prd_rows),
        "crm_sales_details": len(sales_rows),
        "erp_cust_az12": len(erp_az12_rows),
        "erp_loc_a101": len(erp_loc_rows),
        "erp_px_cat_g1v2": len(px_rows),
    }
    return counts


if __name__ == "__main__":
    summary = generate_all()
    print("Generated CRM & ERP source datasets:")
    for name, count in summary.items():
        print(f"  - {name}: {count:,} rows")
