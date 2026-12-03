# Gold Layer Data Catalog — Enterprise Data Warehouse

The **Gold Layer** exposes business-ready analytical views modeled as a **Star Schema** over the cleansed **Silver Layer**. All natural string keys are abstracted behind deterministic 4-byte integer **Surrogate Keys**.

---

## 1. `gold.dim_customers`
- **Purpose:** Master customer dimension integrating CRM profiles (`silver.crm_cust_info`) with ERP demographics (`silver.erp_cust_az12`) and geography (`silver.erp_loc_a101`).
- **Grain:** One row per unique customer (`cst_id`).
- **Conflict Resolution (MDM Rule):** CRM is designated as the System of Record for `gender`; ERP `gen` is used strictly to backfill CRM unknowns (`'n/a'`).

| Column Name | Data Type | Key Type | Source Lineage | Description |
| :--- | :--- | :---: | :--- | :--- |
| `customer_key` | `INT` | Surrogate PK | `ROW_NUMBER() OVER (ORDER BY cst_id)` | Deterministic integer surrogate key |
| `customer_id` | `INT` | Natural Key | `crm_cust_info.cst_id` | CRM internal numeric identifier |
| `customer_number` | `NVARCHAR(50)` | Business Key | `crm_cust_info.cst_key` | Standardized alphanumeric account ID (`AW00011000`) |
| `first_name` | `NVARCHAR(50)` | Attribute | `crm_cust_info.cst_firstname` | Trimmed customer first name |
| `last_name` | `NVARCHAR(50)` | Attribute | `crm_cust_info.cst_lastname` | Trimmed customer last name |
| `country` | `NVARCHAR(50)` | Attribute | `erp_loc_a101.cntry` | Standardized country name (`Germany`, `United States`, etc.) |
| `marital_status` | `NVARCHAR(20)` | Attribute | `crm_cust_info.cst_marital_status` | `Single`, `Married`, or `n/a` |
| `gender` | `NVARCHAR(20)` | Attribute | `crm_cust_info.cst_gndr` / `erp_cust_az12.gen` | Conformed gender (`Male`, `Female`, `n/a`) |
| `birthdate` | `DATE` | Attribute | `erp_cust_az12.bdate` | Validated date of birth (`NULL` if out-of-range future date) |
| `create_date` | `DATE` | Attribute | `crm_cust_info.cst_create_date` | CRM customer onboarding date |

---

## 2. `gold.dim_products`
- **Purpose:** Active product catalog integrating CRM product definitions (`silver.crm_prd_info`) with ERP category hierarchies (`silver.erp_px_cat_g1v2`).
- **Grain:** One row per current active product (`WHERE prd_end_dt IS NULL`).

| Column Name | Data Type | Key Type | Source Lineage | Description |
| :--- | :--- | :---: | :--- | :--- |
| `product_key` | `INT` | Surrogate PK | `ROW_NUMBER() OVER (ORDER BY prd_start_dt, prd_key)` | Deterministic integer surrogate key |
| `product_id` | `INT` | Natural Key | `crm_prd_info.prd_id` | CRM internal product identifier |
| `product_number` | `NVARCHAR(50)` | Business Key | `SUBSTRING(prd_key, 7, LEN)` | Clean SKU join key matching `crm_sales_details.sls_prd_key` |
| `product_name` | `NVARCHAR(100)` | Attribute | `crm_prd_info.prd_nm` | Descriptive product name |
| `category_id` | `NVARCHAR(50)` | Attribute | `REPLACE(LEFT(prd_key,5),'-','_')` | Conformed ERP category code (`CO_RF`, `BI_MB`, etc.) |
| `category` | `NVARCHAR(50)` | Attribute | `erp_px_cat_g1v2.cat` | Top-level category (`Bikes`, `Components`, `Clothing`, `Accessories`) |
| `subcategory` | `NVARCHAR(50)` | Attribute | `erp_px_cat_g1v2.subcat` | Subcategory classification |
| `maintenance` | `NVARCHAR(20)` | Attribute | `erp_px_cat_g1v2.maintenance` | Maintenance service requirement flag (`Yes` / `No`) |
| `cost` | `INT` | Attribute | `ISNULL(crm_prd_info.prd_cost, 0)` | Unit manufacturing/acquisition cost |
| `product_line` | `NVARCHAR(50)` | Attribute | `crm_prd_info.prd_line` | `Mountain`, `Road`, `Touring`, `Other Sales`, or `n/a` |
| `start_date` | `DATE` | Attribute | `crm_prd_info.prd_start_dt` | Effective launch date of current product version |

---

## 3. `gold.fact_sales`
- **Purpose:** Core transactional sales fact table linking line-item revenue and unit volume strictly through surrogate keys.
- **Grain:** **One row per product line item per sales order.**

| Column Name | Data Type | Key Type | Description |
| :--- | :--- | :---: | :--- |
| `order_number` | `NVARCHAR(50)` | Degenerate Dim | Sales order header number (`SO43698`) |
| `product_key` | `INT` | Surrogate FK | References `gold.dim_products(product_key)` |
| `customer_key` | `INT` | Surrogate FK | References `gold.dim_customers(customer_key)` |
| `order_date` | `DATE` | Date FK | References `gold.dim_date(date)` |
| `shipping_date` | `DATE` | Date FK | Order shipment date |
| `due_date` | `DATE` | Date FK | Invoice payment due date |
| `sales_amount` | `INT` | Additive Measure | Validated line-item revenue (`quantity * price`) |
| `quantity` | `INT` | Additive Measure | Units sold on line item |
| `price` | `INT` | Non-Additive Measure | Unit selling price |

---

## 4. `gold.dim_date`
- **Purpose:** Continuous calendar dimension (`2020-01-01` through `2025-12-31`) enabling Power BI Time Intelligence (`SAMEPERIODLASTYEAR`, `TOTALYTD`, running totals).
