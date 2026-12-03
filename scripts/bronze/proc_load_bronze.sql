/*
===============================================================================
Bronze Layer ETL Stored Procedure: bronze.load_bronze
===============================================================================
Purpose:
    Performs full-refresh raw ingestion (TRUNCATE + BULK INSERT with TABLOCK)
    from CRM and ERP CSV files into the bronze schema, wrapped in TRY...CATCH
    with per-table and total batch duration instrumentation.

Usage:
    EXEC bronze.load_bronze @data_root_path = N'C:\path\to\datasets';
===============================================================================
*/

USE DataWarehouse;
GO

CREATE OR ALTER PROCEDURE bronze.load_bronze
    @data_root_path NVARCHAR(500)
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE
        @start_time       DATETIME2,
        @end_time         DATETIME2,
        @batch_start_time DATETIME2,
        @batch_end_time   DATETIME2,
        @sql              NVARCHAR(MAX),
        @safe_root        NVARCHAR(500);

    SET @safe_root = REPLACE(
        CASE WHEN RIGHT(@data_root_path, 1) IN ('\', '/')
             THEN LEFT(@data_root_path, LEN(@data_root_path) - 1)
             ELSE @data_root_path
        END,
        '''',
        ''''''
    );

    BEGIN TRY
        SET @batch_start_time = SYSDATETIME();
        PRINT '================================================';
        PRINT 'Loading Bronze Layer (CRM & ERP Raw Extracts)';
        PRINT '================================================';

        -- ---------------------------------------------------------------------
        -- CRM Source Tables
        -- ---------------------------------------------------------------------
        PRINT '--- Loading CRM Tables ---';

        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE bronze.crm_cust_info;
        SET @sql = N'BULK INSERT bronze.crm_cust_info FROM ''' + @safe_root + N'\source_crm\cust_info.csv''
                     WITH (FIRSTROW = 2, FIELDTERMINATOR = '','', ROWTERMINATOR = ''0x0a'', TABLOCK);';
        EXEC sp_executesql @sql;
        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded bronze.crm_cust_info in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE bronze.crm_prd_info;
        SET @sql = N'BULK INSERT bronze.crm_prd_info FROM ''' + @safe_root + N'\source_crm\prd_info.csv''
                     WITH (FIRSTROW = 2, FIELDTERMINATOR = '','', ROWTERMINATOR = ''0x0a'', TABLOCK);';
        EXEC sp_executesql @sql;
        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded bronze.crm_prd_info in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE bronze.crm_sales_details;
        SET @sql = N'BULK INSERT bronze.crm_sales_details FROM ''' + @safe_root + N'\source_crm\sales_details.csv''
                     WITH (FIRSTROW = 2, FIELDTERMINATOR = '','', ROWTERMINATOR = ''0x0a'', TABLOCK);';
        EXEC sp_executesql @sql;
        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded bronze.crm_sales_details in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        -- ---------------------------------------------------------------------
        -- ERP Source Tables
        -- ---------------------------------------------------------------------
        PRINT '--- Loading ERP Tables ---';

        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE bronze.erp_cust_az12;
        SET @sql = N'BULK INSERT bronze.erp_cust_az12 FROM ''' + @safe_root + N'\source_erp\cust_az12.csv''
                     WITH (FIRSTROW = 2, FIELDTERMINATOR = '','', ROWTERMINATOR = ''0x0a'', TABLOCK);';
        EXEC sp_executesql @sql;
        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded bronze.erp_cust_az12 in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE bronze.erp_loc_a101;
        SET @sql = N'BULK INSERT bronze.erp_loc_a101 FROM ''' + @safe_root + N'\source_erp\loc_a101.csv''
                     WITH (FIRSTROW = 2, FIELDTERMINATOR = '','', ROWTERMINATOR = ''0x0a'', TABLOCK);';
        EXEC sp_executesql @sql;
        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded bronze.erp_loc_a101 in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        SET @start_time = SYSDATETIME();
        TRUNCATE TABLE bronze.erp_px_cat_g1v2;
        SET @sql = N'BULK INSERT bronze.erp_px_cat_g1v2 FROM ''' + @safe_root + N'\source_erp\px_cat_g1v2.csv''
                     WITH (FIRSTROW = 2, FIELDTERMINATOR = '','', ROWTERMINATOR = ''0x0a'', TABLOCK);';
        EXEC sp_executesql @sql;
        SET @end_time = SYSDATETIME();
        PRINT '>> Loaded bronze.erp_px_cat_g1v2 in ' + CAST(DATEDIFF(MILLISECOND, @start_time, @end_time) AS NVARCHAR) + ' ms';

        SET @batch_end_time = SYSDATETIME();
        PRINT '================================================';
        PRINT 'Bronze Layer Load Completed Successfully!';
        PRINT 'Total Duration: ' + CAST(DATEDIFF(MILLISECOND, @batch_start_time, @batch_end_time) AS NVARCHAR) + ' ms';
        PRINT '================================================';
    END TRY
    BEGIN CATCH
        PRINT '================================================';
        PRINT 'ERROR OCCURRED DURING LOADING BRONZE LAYER';
        PRINT 'Error Message : ' + ERROR_MESSAGE();
        PRINT 'Error Number  : ' + CAST(ERROR_NUMBER() AS NVARCHAR);
        PRINT 'Error State   : ' + CAST(ERROR_STATE() AS NVARCHAR);
        PRINT '================================================';
        THROW;
    END CATCH
END;
GO
