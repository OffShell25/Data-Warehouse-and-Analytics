/*
===============================================================================
Automated Gold Layer Star Schema & Referential Integrity Suite
===============================================================================
Contract:
    EVERY assertion MUST return fail_count = 0:
      - Unique surrogate keys in dim_customers & dim_products
      - Zero orphan customer_key or product_key foreign keys in fact_sales
      - Zero NULL metrics in fact_sales
===============================================================================
*/

USE DataWarehouse;
GO

SET NOCOUNT ON;

WITH gold_qa AS (
    -- Check 1: Surrogate key uniqueness in gold.dim_customers
    SELECT 'gold_dim_customers_duplicate_sk' AS check_name, COUNT(*) AS fail_count
    FROM (
        SELECT customer_key
        FROM gold.dim_customers
        GROUP BY customer_key
        HAVING COUNT(*) > 1
    ) t

    UNION ALL

    -- Check 2: Surrogate key uniqueness in gold.dim_products
    SELECT 'gold_dim_products_duplicate_sk', COUNT(*)
    FROM (
        SELECT product_key
        FROM gold.dim_products
        GROUP BY product_key
        HAVING COUNT(*) > 1
    ) t

    UNION ALL

    -- Check 3: Referential integrity — zero orphan customer_key in fact_sales
    SELECT 'gold_fact_sales_orphan_customer_fk', COUNT(*)
    FROM gold.fact_sales f
    LEFT JOIN gold.dim_customers c ON f.customer_key = c.customer_key
    WHERE c.customer_key IS NULL

    UNION ALL

    -- Check 4: Referential integrity — zero orphan product_key in fact_sales
    SELECT 'gold_fact_sales_orphan_product_fk', COUNT(*)
    FROM gold.fact_sales f
    LEFT JOIN gold.dim_products p ON f.product_key = p.product_key
    WHERE p.product_key IS NULL

    UNION ALL

    -- Check 5: Zero NULL or non-positive revenue rows in fact_sales
    SELECT 'gold_fact_sales_invalid_measures', COUNT(*)
    FROM gold.fact_sales
    WHERE sales_amount IS NULL OR sales_amount <= 0
       OR quantity IS NULL OR quantity <= 0
)
SELECT check_name, fail_count
FROM gold_qa
ORDER BY check_name;
GO
