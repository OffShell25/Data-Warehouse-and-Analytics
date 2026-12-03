/*
===============================================================================
Database & Schema Initialization — Medallion Data Warehouse
===============================================================================
Purpose:
    Creates a clean 'DataWarehouse' database with three strictly decoupled
    Medallion Architecture schemas:
      - bronze : Raw ERP & CRM extracts loaded verbatim for full auditability
      - silver : Cleansed, deduplicated, standardized & conformed layer
      - gold   : Business-ready Star Schema analytical views for Power BI
===============================================================================
*/

USE master;
GO

IF EXISTS (SELECT 1 FROM sys.databases WHERE name = 'DataWarehouse')
BEGIN
    ALTER DATABASE DataWarehouse SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE DataWarehouse;
END;
GO

CREATE DATABASE DataWarehouse;
GO

USE DataWarehouse;
GO

CREATE SCHEMA bronze;
GO
CREATE SCHEMA silver;
GO
CREATE SCHEMA gold;
GO
