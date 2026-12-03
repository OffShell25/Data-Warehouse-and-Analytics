# Project Plan & Sprint Tracker (Notion Export)

**Project:** Enterprise Medallion Data Warehouse & Analytics  
**Timeline:** Mar 2025 – Apr 2025 (8 Weeks)  
**Stack:** Microsoft SQL Server (T-SQL), Power BI (DAX), Draw.io, Notion

---

## Sprint Roadmap

| Sprint | Weeks | Milestone | Deliverables | Status |
| :---: | :---: | :--- | :--- | :---: |
| **Sprint 1** | W1–W2 | Discovery, Data Audit & Blueprints | Source profiling (6 CRM/ERP CSVs), Draw.io Medallion & Star Schema diagrams, `DataWarehouse` DB + schemas | Done |
| **Sprint 2** | W3 | Bronze Layer Ingestion | 1-to-1 staging DDL (`ddl_bronze.sql`), `bronze.load_bronze` (`BULK INSERT`, `TRY...CATCH`, ms logging) | Done |
| **Sprint 3** | W4–W5 | Silver Cleansing & QA Suite | All 6 data quality fixes (`silver.load_silver`), `dwh_create_date` audit columns, 9-check automated SQL QA suite | Done |
| **Sprint 4** | W6 | Gold Star Schema Modeling | `gold.dim_customers`, `gold.dim_products`, `gold.fact_sales`, `gold.dim_date`, 0-orphan FK verification | Done |
| **Sprint 5** | W7–W8 | Power BI Semantic Layer & Analytics | DAX KPI library (`YoY%`, `AOV`, `Running Total`, `VIP/Regular/New`), 3-page Executive Dashboard | Done |

---

## Source-to-Target Integration Matrix

| Source System | Raw Source File | Bronze Staging Table | Silver Conformed Table | Gold Star Schema Object |
| :--- | :--- | :--- | :--- | :--- |
| **CRM** | `source_crm/cust_info.csv` | `bronze.crm_cust_info` | `silver.crm_cust_info` | `gold.dim_customers` |
| **ERP** | `source_erp/cust_az12.csv` | `bronze.erp_cust_az12` | `silver.erp_cust_az12` | `gold.dim_customers` |
| **ERP** | `source_erp/loc_a101.csv` | `bronze.erp_loc_a101` | `silver.erp_loc_a101` | `gold.dim_customers` |
| **CRM** | `source_crm/prd_info.csv` | `bronze.crm_prd_info` | `silver.crm_prd_info` | `gold.dim_products` |
| **ERP** | `source_erp/px_cat_g1v2.csv` | `bronze.erp_px_cat_g1v2` | `silver.erp_px_cat_g1v2` | `gold.dim_products` |
| **CRM** | `source_crm/sales_details.csv` | `bronze.crm_sales_details` | `silver.crm_sales_details` | `gold.fact_sales` |
