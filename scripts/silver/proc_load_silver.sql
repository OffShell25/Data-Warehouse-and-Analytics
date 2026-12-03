/*
===============================================================================
Silver Layer ETL Stored Procedure: silver.load_silver
===============================================================================
Purpose:
    Transforms raw Bronze tables into clean, standardized, deduplicated Silver
    tables resolving all 6 enterprise CRM/ERP data quality defects:
      1. Duplicate & NULL primary keys (deduplicated via ROW_NUMBER())
      2. Leading/trailing whitespace & inconsistent status/gender/country codes
      3. Cross-system key mismatches (CO-RF -> CO_RF; stripping 'NAS' & '-')
      4. Overlapping historical product dates (fixed via LEAD() - 1 day)
      5. Malformed integer-encoded sales dates (0 or length != 8 -> NULL)
      6. Broken/negative/NULL sales math (deterministic recalculation)
===============================================================================
*/

USE DataWarehouse;
GO

CREATE OR ALTER PROCEDURE silver.load_silver
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE
        @start_time       DATETIME2,
        @end_time         DATETIME2,
        @batch_start_time DATETIME2,
        @batch_end_time   DATETIME2;

    BEGIN TRY
        SET @batch_start_time = SYSDATETIME();
        PRINT '================================================';
        PRINT 'Loading Silver Layer (Cleansing & Conformance)';
        PRINT '================================================';

        -- ---------------------------------------------------------------------
        -- 1. silver.crm_cust_info
        --    Deduplicates cst_id keeping latest cst_create_date, strips NULLs,
        --    trims whitespace, and normalizes marital status & gender codes.
        -- ---------------------------------------------------------------------
        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE silver.crm_cust_info;

        INSERT INTO silver.crm_cust_info (
            cst_id,
            cst_key,
            cst_firstname,
            cst_lastname,
            cst_marital_status,
            cst_gndr,
            cst_create_date
        )
        SELECT
            cst_id,
            TRIM(cst_key) AS cst_key,
            TRIM(cst_firstname) AS cst_firstname,
            TRIM(cst_lastname) AS cst_lastname,
            CASE UPPER(TRIM(cst_marital_status))
                WHEN 'S' THEN 'Single'
                WHEN 'M' THEN 'Married'
                ELSE 'n/a'
            END AS cst_marital_status,
            CASE UPPER(TRIM(cst_gndr))
                WHEN 'F' THEN 'Female'
                WHEN 'M' THEN 'Male'
                ELSE 'n/a'
            END AS cst_gndr,
            cst_create_date
        FROM (
            SELECT
                *,
                ROW_NUMBER() OVER (
                    PARTITION BY cst_id
                    ORDER BY cst_create_date DESC
                ) AS flag_last
            FROM bronze.crm_cust_info
            WHERE cst_id IS NOT NULL
        ) t
        WHERE flag_last = 1;

        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded silver.crm_cust_info in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        -- ---------------------------------------------------------------------
        -- 2. silver.crm_prd_info
        --    Extracts cat_id (converting hyphen to underscore to match ERP),
        --    extracts clean product SKU key, replaces NULL cost with 0, expands
        --    product lines, and repairs overlapping history dates via LEAD().
        -- ---------------------------------------------------------------------
        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE silver.crm_prd_info;

        INSERT INTO silver.crm_prd_info (
            prd_id,
            cat_id,
            prd_key,
            prd_nm,
            prd_cost,
            prd_line,
            prd_start_dt,
            prd_end_dt
        )
        SELECT
            prd_id,
            REPLACE(SUBSTRING(prd_key, 1, 5), '-', '_') AS cat_id,
            SUBSTRING(prd_key, 7, LEN(prd_key)) AS prd_key,
            TRIM(prd_nm) AS prd_nm,
            ISNULL(prd_cost, 0) AS prd_cost,
            CASE UPPER(TRIM(prd_line))
                WHEN 'M' THEN 'Mountain'
                WHEN 'R' THEN 'Road'
                WHEN 'S' THEN 'Other Sales'
                WHEN 'T' THEN 'Touring'
                ELSE 'n/a'
            END AS prd_line,
            CAST(prd_start_dt AS DATE) AS prd_start_dt,
            CAST(
                DATEADD(
                    DAY,
                    -1,
                    LEAD(prd_start_dt) OVER (
                        PARTITION BY prd_key
                        ORDER BY prd_start_dt
                    )
                ) AS DATE
            ) AS prd_end_dt
        FROM bronze.crm_prd_info;

        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded silver.crm_prd_info in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        -- ---------------------------------------------------------------------
        -- 3. silver.crm_sales_details
        --    Cleans malformed integer dates and enforces deterministic sales
        --    arithmetic (sales = quantity * price).
        -- ---------------------------------------------------------------------
        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE silver.crm_sales_details;

        INSERT INTO silver.crm_sales_details (
            sls_ord_num,
            sls_prd_key,
            sls_cust_id,
            sls_order_dt,
            sls_ship_dt,
            sls_due_dt,
            sls_sales,
            sls_quantity,
            sls_price
        )
        SELECT
            TRIM(sls_ord_num) AS sls_ord_num,
            TRIM(sls_prd_key) AS sls_prd_key,
            sls_cust_id,
            CASE
                WHEN sls_order_dt = 0 OR LEN(sls_order_dt) != 8 THEN NULL
                ELSE CAST(CAST(sls_order_dt AS VARCHAR(8)) AS DATE)
            END AS sls_order_dt,
            CASE
                WHEN sls_ship_dt = 0 OR LEN(sls_ship_dt) != 8 THEN NULL
                ELSE CAST(CAST(sls_ship_dt AS VARCHAR(8)) AS DATE)
            END AS sls_ship_dt,
            CASE
                WHEN sls_due_dt = 0 OR LEN(sls_due_dt) != 8 THEN NULL
                ELSE CAST(CAST(sls_due_dt AS VARCHAR(8)) AS DATE)
            END AS sls_due_dt,
            CASE
                WHEN sls_sales IS NULL OR sls_sales <= 0 OR sls_sales != sls_quantity * ABS(sls_price)
                    THEN sls_quantity * ABS(sls_price)
                ELSE sls_sales
            END AS sls_sales,
            sls_quantity,
            CASE
                WHEN sls_price IS NULL OR sls_price <= 0
                    THEN sls_sales / NULLIF(sls_quantity, 0)
                ELSE sls_price
            END AS sls_price
        FROM bronze.crm_sales_details;

        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded silver.crm_sales_details in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        -- ---------------------------------------------------------------------
        -- 4. silver.erp_cust_az12
        --    Strips legacy 'NAS' prefix to align with CRM cst_key, nulls out
        --    impossible future birthdates, and standardizes gender strings.
        -- ---------------------------------------------------------------------
        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE silver.erp_cust_az12;

        INSERT INTO silver.erp_cust_az12 (cid, bdate, gen)
        SELECT
            CASE
                WHEN cid LIKE 'NAS%' THEN SUBSTRING(cid, 4, LEN(cid))
                ELSE TRIM(cid)
            END AS cid,
            CASE
                WHEN bdate > CAST(GETDATE() AS DATE) THEN NULL
                ELSE bdate
            END AS bdate,
            CASE
                WHEN UPPER(TRIM(gen)) IN ('F', 'FEMALE') THEN 'Female'
                WHEN UPPER(TRIM(gen)) IN ('M', 'MALE') THEN 'Male'
                ELSE 'n/a'
            END AS gen
        FROM bronze.erp_cust_az12;

        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded silver.erp_cust_az12 in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        -- ---------------------------------------------------------------------
        -- 5. silver.erp_loc_a101
        --    Strips hyphens from customer ID ('AW-00011000' -> 'AW00011000')
        --    and normalizes country codes ('DE', 'US', 'USA', blanks).
        -- ---------------------------------------------------------------------
        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE silver.erp_loc_a101;

        INSERT INTO silver.erp_loc_a101 (cid, cntry)
        SELECT
            REPLACE(TRIM(cid), '-', '') AS cid,
            CASE
                WHEN UPPER(TRIM(cntry)) = 'DE' THEN 'Germany'
                WHEN UPPER(TRIM(cntry)) IN ('US', 'USA') THEN 'United States'
                WHEN TRIM(ISNULL(cntry, '')) = '' THEN 'n/a'
                ELSE TRIM(cntry)
            END AS cntry
        FROM bronze.erp_loc_a101;

        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded silver.erp_loc_a101 in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        -- ---------------------------------------------------------------------
        -- 6. silver.erp_px_cat_g1v2
        -- ---------------------------------------------------------------------
        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE silver.erp_px_cat_g1v2;

        INSERT INTO silver.erp_px_cat_g1v2 (id, cat, subcat, maintenance)
        SELECT
            TRIM(id) AS id,
            TRIM(cat) AS cat,
            TRIM(subcat) AS subcat,
            TRIM(maintenance) AS maintenance
        FROM bronze.erp_px_cat_g1v2;

        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded silver.erp_px_cat_g1v2 in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        SET @batch_end_time = SYSDATETIME();
        PRINT '================================================';
        PRINT 'Silver Layer Load Completed Successfully!';
        PRINT 'Total Duration: ' + CAST(DATEDIFF(MILLISECOND, @batch_start_time, @batch_end_time) AS NVARCHAR) + ' ms';
        PRINT '================================================';
    END TRY
    BEGIN CATCH
        PRINT '================================================';
        PRINT 'ERROR OCCURRED DURING LOADING SILVER LAYER';
        PRINT 'Error Message : ' + ERROR_MESSAGE();
        PRINT 'Error Number  : ' + CAST(ERROR_NUMBER() AS NVARCHAR);
        PRINT 'Error State   : ' + CAST(ERROR_STATE() AS NVARCHAR);
        PRINT '================================================';
        THROW;
    END CATCH
END;
GO
