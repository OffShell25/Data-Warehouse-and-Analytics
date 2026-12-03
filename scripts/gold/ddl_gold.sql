/*
===============================================================================
Gold Layer DDL — Star Schema Analytical Views (Power BI Semantic Layer)
===============================================================================
Objects Created:
    - gold.dim_customers : Conformed CRM + ERP customer dimension with integer
                           surrogate key and CRM-master gender resolution
    - gold.dim_products  : Active product catalog joined to ERP hierarchy with
                           integer surrogate key
    - gold.fact_sales    : Line-item grain sales fact linked strictly via
                           surrogate foreign keys (customer_key, product_key)
    - gold.dim_date      : Dedicated calendar dimension for Time Intelligence
===============================================================================
*/

USE DataWarehouse;
GO

-- =============================================================================
-- Dimension: gold.dim_customers
-- =============================================================================
IF OBJECT_ID('gold.dim_customers', 'V') IS NOT NULL DROP VIEW gold.dim_customers;
GO

CREATE VIEW gold.dim_customers AS
SELECT
    ROW_NUMBER() OVER (ORDER BY ci.cst_id) AS customer_key,
    ci.cst_id                              AS customer_id,
    ci.cst_key                             AS customer_number,
    ci.cst_firstname                       AS first_name,
    ci.cst_lastname                        AS last_name,
    COALESCE(la.cntry, 'n/a')              AS country,
    ci.cst_marital_status                  AS marital_status,
    CASE
        WHEN ci.cst_gndr != 'n/a' THEN ci.cst_gndr      -- CRM is Master System of Record
        ELSE COALESCE(ca.gen, 'n/a')                     -- ERP fallback for CRM unknowns
    END                                    AS gender,
    ca.bdate                               AS birthdate,
    ci.cst_create_date                     AS create_date
FROM silver.crm_cust_info ci
LEFT JOIN silver.erp_cust_az12 ca
    ON ci.cst_key = ca.cid
LEFT JOIN silver.erp_loc_a101 la
    ON ci.cst_key = la.cid;
GO

-- =============================================================================
-- Dimension: gold.dim_products
-- =============================================================================
IF OBJECT_ID('gold.dim_products', 'V') IS NOT NULL DROP VIEW gold.dim_products;
GO

CREATE VIEW gold.dim_products AS
SELECT
    ROW_NUMBER() OVER (ORDER BY pn.prd_start_dt, pn.prd_key) AS product_key,
    pn.prd_id                                                AS product_id,
    pn.prd_key                                               AS product_number,
    pn.prd_nm                                                AS product_name,
    pn.cat_id                                                AS category_id,
    COALESCE(pc.cat, 'n/a')                                  AS category,
    COALESCE(pc.subcat, 'n/a')                               AS subcategory,
    COALESCE(pc.maintenance, 'n/a')                          AS maintenance,
    pn.prd_cost                                              AS cost,
    pn.prd_line                                              AS product_line,
    pn.prd_start_dt                                          AS start_date
FROM silver.crm_prd_info pn
LEFT JOIN silver.erp_px_cat_g1v2 pc
    ON pn.cat_id = pc.id
WHERE pn.prd_end_dt IS NULL;  -- Filter strictly to current active catalog
GO

-- =============================================================================
-- Fact: gold.fact_sales
-- Grain: One row per product line item per sales order
-- =============================================================================
IF OBJECT_ID('gold.fact_sales', 'V') IS NOT NULL DROP VIEW gold.fact_sales;
GO

CREATE VIEW gold.fact_sales AS
SELECT
    sd.sls_ord_num  AS order_number,
    pr.product_key  AS product_key,
    cu.customer_key AS customer_key,
    sd.sls_order_dt AS order_date,
    sd.sls_ship_dt  AS shipping_date,
    sd.sls_due_dt   AS due_date,
    sd.sls_sales    AS sales_amount,
    sd.sls_quantity AS quantity,
    sd.sls_price    AS price
FROM silver.crm_sales_details sd
LEFT JOIN gold.dim_products pr
    ON sd.sls_prd_key = pr.product_number
LEFT JOIN gold.dim_customers cu
    ON sd.sls_cust_id = cu.customer_id;
GO

-- =============================================================================
-- Dimension: gold.dim_date (2020-01-01 to 2025-12-31)
-- Supports Power BI Time Intelligence (SAMEPERIODLASTYEAR, TOTALYTD)
-- =============================================================================
IF OBJECT_ID('gold.dim_date', 'V') IS NOT NULL DROP VIEW gold.dim_date;
GO

CREATE VIEW gold.dim_date AS
WITH n AS (
    SELECT TOP (2192)
        ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) - 1 AS offset_days
    FROM sys.all_objects a
    CROSS JOIN sys.all_objects b
),
dates AS (
    SELECT DATEADD(DAY, offset_days, CAST('2020-01-01' AS DATE)) AS full_date
    FROM n
)
SELECT
    CONVERT(INT, FORMAT(full_date, 'yyyyMMdd')) AS date_key,
    full_date                                   AS [date],
    YEAR(full_date)                             AS [year],
    DATEPART(QUARTER, full_date)                AS [quarter],
    CONCAT('Q', DATEPART(QUARTER, full_date))   AS quarter_label,
    MONTH(full_date)                            AS month_number,
    DATENAME(MONTH, full_date)                  AS month_name,
    FORMAT(full_date, 'yyyy-MM')                AS year_month,
    DATEPART(WEEKDAY, full_date)                AS day_of_week,
    DATENAME(WEEKDAY, full_date)                AS day_name,
    CASE WHEN DATEPART(WEEKDAY, full_date) IN (1, 7) THEN 1 ELSE 0 END AS is_weekend
FROM dates;
GO
