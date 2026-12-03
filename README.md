# Enterprise Data Warehouse & Analytics (SQL Server + Power BI)

[![SQL Server](https://img.shields.io/badge/SQL%20Server-2022%20T--SQL-CC2927?logo=microsoftsqlserver&logoColor=white)](scripts/init_database.sql)
[![Architecture](https://img.shields.io/badge/Architecture-Medallion%20(Bronze%20%E2%86%92%20Silver%20%E2%86%92%20Gold)-D4AC0D)](docs/diagrams/medallion_architecture.drawio)
[![Power BI](https://img.shields.io/badge/Power%20BI-DAX%20%2B%20Star%20Schema-F2C811?logo=powerbi&logoColor=black)](powerbi/dax_measures.dax)
[![QA Checks](https://img.shields.io/badge/SQL%20QA%20Assertions-14%2F14%20Passing-10B981)](tests/quality_checks_silver.sql)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

An end-to-end **Medallion Architecture Data Warehouse** built in **Microsoft SQL Server (T-SQL)** that integrates siloed **ERP** and **CRM** systems into an optimized **Star Schema** for **Power BI** executive reporting, complete with automated ETL stored procedures, 14 zero-failure data quality assertions, Draw.io architecture blueprints, Notion planning documentation, and an interactive executive dashboard.

---

## Architecture Blueprint

![Medallion Architecture](docs/diagrams/medallion_architecture.png)

### Gold Layer Star Schema (1-to-Many Single-Direction Filtering)

![Star Schema ERD](docs/diagrams/star_schema_erd.png)

Editable Draw.io source blueprints are included in [`docs/diagrams/medallion_architecture.drawio`](docs/diagrams/medallion_architecture.drawio) and [`docs/diagrams/star_schema_erd.drawio`](docs/diagrams/star_schema_erd.drawio).

---

## Key Engineering Highlights

1. **Three-Layer Medallion Separation (`bronze`, `silver`, `gold`):**
   - **Bronze (`scripts/bronze/`):** 1-to-1 raw staging tables loaded via `TRUNCATE + BULK INSERT` (`TABLOCK`) inside `bronze.load_bronze`, instrumented with `TRY...CATCH` error handling and millisecond-level batch timing (`367 ms` across ~116K raw records).
   - **Silver (`scripts/silver/`):** Modular `silver.load_silver` stored procedure (`790 ms`) resolving **6 real-world enterprise data defects** (full audit log in [`docs/data_quality_log.md`](docs/data_quality_log.md)):
     - Duplicate & `NULL` primary keys deduplicated via `ROW_NUMBER() OVER (PARTITION BY cst_id ORDER BY cst_create_date DESC)`
     - Whitespace trimming and canonical code normalization (`Single`/`Married`, `Male`/`Female`, `DE` -> `Germany`, `US`/`USA` -> `United States`)
     - Cross-system key alignment: CRM hyphenated category prefix (`CO-RF-...`) converted to ERP underscore (`CO_RF`), stray `'NAS'` prefix stripped from ERP customer IDs, hyphens removed from ERP location IDs
     - Overlapping product history dates repaired via `DATEADD(DAY, -1, LEAD(prd_start_dt) OVER (...))`
     - Malformed integer-encoded dates (`0`, invalid length `32154`) safely cast or mapped to `NULL`
     - Corrupted/negative/`NULL` sales arithmetic deterministically recalculated (`sls_sales = sls_quantity * ABS(sls_price)`)
   - **Gold (`scripts/gold/`):** Business-ready Star Schema views (`gold.fact_sales`, `gold.dim_customers`, `gold.dim_products`, `gold.dim_date`) with deterministic integer surrogate keys, CRM-master gender conflict resolution, and **0 orphan foreign keys**.
2. **Production Scaling Patterns (`scripts/gold/scd_type2_incremental.sql`):** Includes high-watermark incremental ETL control tables, SCD Type 2 historical tracking schema, and a materialized fact table with a **Clustered Columnstore Index**.
3. **Power BI Semantic Model & DAX (`powerbi/`):** Full DAX measure library (`Total Sales`, `AOV`, `Gross Margin %`, `YoY Revenue Growth %`, `Running Total Sales`, `VIP / Regular / New` customer cohort segmentation), Power Query M script, and a live-generated 3-page HTML Executive Dashboard mirror ([`powerbi/executive_dashboard.html`](powerbi/executive_dashboard.html)).

---

## Verified Pipeline Results (Live SQL Server 2022 Execution)

| Layer / Metric | Verified Result |
| :--- | :--- |
| **Bronze Raw Ingestion (`bronze.load_bronze`)** | `367 ms` (6 CRM/ERP CSV extracts) |
| **Silver Cleansing (`silver.load_silver`)** | `790 ms` (all 6 enterprise data bugs remediated) |
| **Automated SQL QA Assertions** | **14 / 14 Passed** (9 Silver + 5 Gold, **0 failing rows**) |
| **`gold.fact_sales`** | `60,398` line-item rows (`0` orphan FKs) |
| **`gold.dim_customers`** | `18,484` conformed customers (deduplicated from `18,494` raw) |
| **`gold.dim_products`** | `295` current active SKUs (from `397` historical + active rows) |
| **Total Revenue (2021–2024)** | **`$25,734,686`** across `37,648` orders (`AOV: $683.56`, `GM: 41.69%`) |
| **2024 YoY Revenue Growth** | **`+18.76%`** (`$8.50M` vs `$7.16M` in 2023) |

### Executive Analytics Visuals (Generated from Live Gold Views)

![Executive Overview](reports/figures/executive_overview.png)
![Category and Cohort Mix](reports/figures/category_and_cohort_mix.png)

---

## Repository Structure

```text
data-warehouse-and-analytics/
├── datasets/
│   ├── source_crm/              # cust_info.csv, prd_info.csv, sales_details.csv
│   └── source_erp/              # cust_az12.csv, loc_a101.csv, px_cat_g1v2.csv
├── scripts/
│   ├── generate_datasets.py     # Deterministic source CSV generator
│   ├── init_database.sql        # DataWarehouse DB + bronze/silver/gold schemas
│   ├── bronze/                  # Staging DDL + bronze.load_bronze stored procedure
│   ├── silver/                  # Conformed DDL + silver.load_silver stored procedure
│   └── gold/                    # Star Schema views, executive SQL reports, SCD2 template
├── tests/
│   ├── quality_checks_silver.sql
│   ├── quality_checks_gold.sql
│   └── test_sql_pipeline.py
├── powerbi/
│   ├── dax_measures.dax         # Complete Power BI DAX KPI library
│   ├── power_query_m.pq         # SQL Server Gold connection script
│   ├── powerbi_model_spec.md    # 1:* single-direction relationship & page spec
│   └── executive_dashboard.html # Interactive 3-page HTML Executive Dashboard
├── docs/
│   ├── data_catalog.md          # Gold layer column-level data dictionary
│   ├── data_quality_log.md      # Audit log of the 6 CRM/ERP bugs & fixes
│   ├── notion_project_tracker.md
│   └── diagrams/                # Editable .drawio XML & rendered PNG blueprints
├── reports/
│   ├── etl_execution_summary.json
│   └── figures/
├── run_pipeline.py              # One-command automated ETL + QA + Dashboard runner
└── run_pipeline.ps1             # PowerShell convenience wrapper
```

---

## Quick Start

### Prerequisites
- Microsoft SQL Server (Express / Developer / Standard) with `sqlcmd` on `PATH`
- Python 3.10+ (`pip install -r requirements.txt`)

### Run End-to-End Automated Pipeline
```bash
pip install -r requirements.txt
python run_pipeline.py --server ".\SQLEXPRESS"
```

### Run Verification Test Suite
```bash
pytest -v
```

### Open the Interactive Executive Dashboard
Open `powerbi/executive_dashboard.html` in any browser, or connect **Power BI Desktop** directly to `DataWarehouse` using [`powerbi/power_query_m.pq`](powerbi/power_query_m.pq) and [`powerbi/dax_measures.dax`](powerbi/dax_measures.dax).

---

## Author
**Kushagra Singh** — B.Tech, Indian Institute of Technology Delhi
