/*
===============================================================================
Silver Layer DDL — Cleansed, Standardized & Conformed Tables
===============================================================================
Purpose:
    Defines strongly-typed Silver tables enriched with an audit timestamp
    (dwh_create_date DATETIME2 DEFAULT GETDATE()) and cross-system conformed
    keys ready for Gold Star Schema views.
===============================================================================
*/

USE DataWarehouse;
GO

IF OBJECT_ID('silver.crm_cust_info', 'U') IS NOT NULL DROP TABLE silver.crm_cust_info;
CREATE TABLE silver.crm_cust_info (
    cst_id              INT NOT NULL,
    cst_key             NVARCHAR(50) NOT NULL,
    cst_firstname       NVARCHAR(50) NULL,
    cst_lastname        NVARCHAR(50) NULL,
    cst_marital_status  NVARCHAR(20) NULL,
    cst_gndr            NVARCHAR(20) NULL,
    cst_create_date     DATE NULL,
    dwh_create_date     DATETIME2 DEFAULT GETDATE()
);
GO

IF OBJECT_ID('silver.crm_prd_info', 'U') IS NOT NULL DROP TABLE silver.crm_prd_info;
CREATE TABLE silver.crm_prd_info (
    prd_id              INT NOT NULL,
    cat_id              NVARCHAR(50) NULL,
    prd_key             NVARCHAR(50) NOT NULL,
    prd_nm              NVARCHAR(100) NULL,
    prd_cost            INT NULL,
    prd_line            NVARCHAR(50) NULL,
    prd_start_dt        DATE NULL,
    prd_end_dt          DATE NULL,
    dwh_create_date     DATETIME2 DEFAULT GETDATE()
);
GO

IF OBJECT_ID('silver.crm_sales_details', 'U') IS NOT NULL DROP TABLE silver.crm_sales_details;
CREATE TABLE silver.crm_sales_details (
    sls_ord_num         NVARCHAR(50) NOT NULL,
    sls_prd_key         NVARCHAR(50) NOT NULL,
    sls_cust_id         INT NOT NULL,
    sls_order_dt        DATE NULL,
    sls_ship_dt         DATE NULL,
    sls_due_dt          DATE NULL,
    sls_sales           INT NULL,
    sls_quantity        INT NULL,
    sls_price           INT NULL,
    dwh_create_date     DATETIME2 DEFAULT GETDATE()
);
GO

IF OBJECT_ID('silver.erp_cust_az12', 'U') IS NOT NULL DROP TABLE silver.erp_cust_az12;
CREATE TABLE silver.erp_cust_az12 (
    cid                 NVARCHAR(50) NOT NULL,
    bdate               DATE NULL,
    gen                 NVARCHAR(20) NULL,
    dwh_create_date     DATETIME2 DEFAULT GETDATE()
);
GO

IF OBJECT_ID('silver.erp_loc_a101', 'U') IS NOT NULL DROP TABLE silver.erp_loc_a101;
CREATE TABLE silver.erp_loc_a101 (
    cid                 NVARCHAR(50) NOT NULL,
    cntry               NVARCHAR(50) NULL,
    dwh_create_date     DATETIME2 DEFAULT GETDATE()
);
GO

IF OBJECT_ID('silver.erp_px_cat_g1v2', 'U') IS NOT NULL DROP TABLE silver.erp_px_cat_g1v2;
CREATE TABLE silver.erp_px_cat_g1v2 (
    id                  NVARCHAR(50) NOT NULL,
    cat                 NVARCHAR(50) NULL,
    subcat              NVARCHAR(50) NULL,
    maintenance         NVARCHAR(20) NULL,
    dwh_create_date     DATETIME2 DEFAULT GETDATE()
);
GO
