/*
===============================================================================
Production Scale Reference: Incremental MERGE, SCD Type 2 & Columnstore Index
===============================================================================
Purpose:
    Demonstrates how the Medallion warehouse scales from 60K rows to 100M+ rows:
      1. High-watermark metadata table for idempotent incremental delta loads
      2. SCD Type 2 customer dimension preserving historical country attribution
      3. Materialized Gold Fact table with Clustered Columnstore Index for OLAP
===============================================================================
*/

USE DataWarehouse;
GO

-- 1. ETL Watermark Control Table (for Incremental Loads / CDC)
IF OBJECT_ID('silver.etl_watermarks', 'U') IS NULL
CREATE TABLE silver.etl_watermarks (
    pipeline_name       NVARCHAR(100) PRIMARY KEY,
    last_watermark_dt   DATETIME2 NOT NULL,
    last_run_status     NVARCHAR(20) NOT NULL,
    updated_at          DATETIME2 DEFAULT SYSDATETIME()
);
GO

-- 2. SCD Type 2 Customer Dimension Pattern (Point-in-Time Historical Accuracy)
IF OBJECT_ID('gold.dim_customers_scd2', 'U') IS NULL
CREATE TABLE gold.dim_customers_scd2 (
    customer_sk          INT IDENTITY(1, 1) PRIMARY KEY,
    customer_id          INT NOT NULL,
    customer_number      NVARCHAR(50) NOT NULL,
    full_name            NVARCHAR(110) NULL,
    country              NVARCHAR(50) NULL,
    marital_status       NVARCHAR(20) NULL,
    gender               NVARCHAR(20) NULL,
    effective_start_date DATE NOT NULL,
    effective_end_date   DATE NOT NULL DEFAULT ('9999-12-31'),
    is_current           BIT NOT NULL DEFAULT (1)
);
GO

-- 3. Materialized Fact Table Pattern with Clustered Columnstore Index
IF OBJECT_ID('gold.fact_sales_materialized', 'U') IS NULL
BEGIN
    SELECT
        order_number,
        product_key,
        customer_key,
        order_date,
        shipping_date,
        due_date,
        sales_amount,
        quantity,
        price
    INTO gold.fact_sales_materialized
    FROM gold.fact_sales;

    CREATE CLUSTERED COLUMNSTORE INDEX cci_fact_sales_materialized
        ON gold.fact_sales_materialized;
END;
GO
