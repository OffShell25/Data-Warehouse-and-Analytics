/*
===============================================================================
Automated Silver Layer Data Quality Assertion Suite
===============================================================================
Contract:
    EVERY query below MUST return 0 failing rows (fail_count = 0).
    Executed automatically by run_pipeline.py after silver.load_silver.
===============================================================================
*/

USE DataWarehouse;
GO

SET NOCOUNT ON;

WITH qa_checks AS (
    -- Check 1: Zero duplicate or NULL primary keys in silver.crm_cust_info
    SELECT 'silver_cust_duplicate_or_null_pk' AS check_name, COUNT(*) AS fail_count
    FROM (
        SELECT cst_id
        FROM silver.crm_cust_info
        GROUP BY cst_id
        HAVING COUNT(*) > 1 OR cst_id IS NULL
    ) t

    UNION ALL

    -- Check 2: Zero unwanted leading/trailing whitespace in customer names
    SELECT 'silver_cust_unwanted_whitespace', COUNT(*)
    FROM silver.crm_cust_info
    WHERE cst_firstname != TRIM(cst_firstname)
       OR cst_lastname != TRIM(cst_lastname)
       OR cst_key != TRIM(cst_key)

    UNION ALL

    -- Check 3: Standardized marital status & gender domain values only
    SELECT 'silver_cust_invalid_domain_values', COUNT(*)
    FROM silver.crm_cust_info
    WHERE cst_marital_status NOT IN ('Single', 'Married', 'n/a')
       OR cst_gndr NOT IN ('Male', 'Female', 'n/a')

    UNION ALL

    -- Check 4: Zero negative or NULL product costs
    SELECT 'silver_prd_negative_or_null_cost', COUNT(*)
    FROM silver.crm_prd_info
    WHERE prd_cost < 0 OR prd_cost IS NULL

    UNION ALL

    -- Check 5: Zero invalid product date ranges (prd_end_dt < prd_start_dt)
    SELECT 'silver_prd_inverted_date_range', COUNT(*)
    FROM silver.crm_prd_info
    WHERE prd_end_dt IS NOT NULL AND prd_end_dt < prd_start_dt

    UNION ALL

    -- Check 6: Zero invalid sales ordering dates (order_dt > ship_dt or due_dt)
    SELECT 'silver_sales_order_after_ship_or_due', COUNT(*)
    FROM silver.crm_sales_details
    WHERE (sls_order_dt IS NOT NULL AND sls_ship_dt IS NOT NULL AND sls_order_dt > sls_ship_dt)
       OR (sls_order_dt IS NOT NULL AND sls_due_dt IS NOT NULL AND sls_order_dt > sls_due_dt)

    UNION ALL

    -- Check 7: Deterministic sales arithmetic consistency (sales = quantity * price > 0)
    SELECT 'silver_sales_broken_arithmetic', COUNT(*)
    FROM silver.crm_sales_details
    WHERE sls_sales IS NULL
       OR sls_quantity IS NULL
       OR sls_price IS NULL
       OR sls_sales <= 0
       OR sls_quantity <= 0
       OR sls_price <= 0
       OR sls_sales != sls_quantity * sls_price

    UNION ALL

    -- Check 8: Zero legacy 'NAS' prefixes or future birthdates in ERP cust_az12
    SELECT 'silver_erp_az12_prefix_or_future_bdate', COUNT(*)
    FROM silver.erp_cust_az12
    WHERE cid LIKE 'NAS%'
       OR bdate > CAST(GETDATE() AS DATE)

    UNION ALL

    -- Check 9: Zero raw hyphenated IDs or unstandardized country codes in ERP loc_a101
    SELECT 'silver_erp_loc_dirty_id_or_country', COUNT(*)
    FROM silver.erp_loc_a101
    WHERE cid LIKE '%-%'
       OR cntry IN ('DE', 'US', 'USA', '')
       OR cntry IS NULL
)
SELECT check_name, fail_count
FROM qa_checks
ORDER BY check_name;
GO
