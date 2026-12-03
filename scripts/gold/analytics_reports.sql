/*
===============================================================================
Gold Layer Executive Analytics Queries
===============================================================================
Purpose:
    Demonstrates high-value analytical SQL over the Gold Star Schema:
      1. Yearly Revenue, Orders, AOV & YoY Growth %
      2. Monthly Revenue & Cumulative Running Total
      3. Product Category & Subcategory Pareto Revenue Mix
      4. Regional Performance by Country
      5. Customer Cohort Segmentation (VIP / Regular / New)
===============================================================================
*/

USE DataWarehouse;
GO

-- 1. Annual Revenue Performance & YoY Growth %
WITH yearly_kpis AS (
    SELECT
        YEAR(order_date)               AS sales_year,
        SUM(sales_amount)              AS total_sales,
        COUNT(DISTINCT order_number)   AS total_orders,
        COUNT(DISTINCT customer_key)   AS active_customers,
        SUM(quantity)                  AS total_units
    FROM gold.fact_sales
    WHERE order_date IS NOT NULL
    GROUP BY YEAR(order_date)
)
SELECT
    sales_year,
    total_sales,
    total_orders,
    active_customers,
    CAST(total_sales * 1.0 / NULLIF(total_orders, 0) AS DECIMAL(10, 2)) AS avg_order_value,
    LAG(total_sales) OVER (ORDER BY sales_year) AS prev_year_sales,
    CAST(
        (total_sales - LAG(total_sales) OVER (ORDER BY sales_year)) * 100.0
        / NULLIF(LAG(total_sales) OVER (ORDER BY sales_year), 0)
        AS DECIMAL(8, 2)
    ) AS yoy_growth_pct
FROM yearly_kpis
ORDER BY sales_year;
GO

-- 2. Monthly Revenue Trend & Running Total
WITH monthly_sales AS (
    SELECT
        DATEFROMPARTS(YEAR(order_date), MONTH(order_date), 1) AS order_month,
        SUM(sales_amount) AS monthly_revenue,
        COUNT(DISTINCT order_number) AS monthly_orders
    FROM gold.fact_sales
    WHERE order_date IS NOT NULL
    GROUP BY DATEFROMPARTS(YEAR(order_date), MONTH(order_date), 1)
)
SELECT
    order_month,
    monthly_revenue,
    monthly_orders,
    SUM(monthly_revenue) OVER (ORDER BY order_month ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_total_sales,
    AVG(monthly_revenue) OVER (ORDER BY order_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) AS rolling_3m_avg_sales
FROM monthly_sales
ORDER BY order_month;
GO

-- 3. Product Category Pareto Revenue & Margin Mix
WITH cat_sales AS (
    SELECT
        p.category,
        SUM(f.sales_amount) AS total_sales,
        SUM(f.quantity * p.cost) AS total_cogs,
        SUM(f.quantity) AS total_units,
        COUNT(DISTINCT f.order_number) AS total_orders
    FROM gold.fact_sales f
    INNER JOIN gold.dim_products p ON f.product_key = p.product_key
    GROUP BY p.category
)
SELECT
    category,
    total_sales,
    total_cogs,
    (total_sales - total_cogs) AS gross_margin,
    CAST((total_sales - total_cogs) * 100.0 / NULLIF(total_sales, 0) AS DECIMAL(6, 2)) AS gross_margin_pct,
    CAST(total_sales * 100.0 / SUM(total_sales) OVER () AS DECIMAL(6, 2)) AS revenue_share_pct,
    total_units,
    total_orders
FROM cat_sales
ORDER BY total_sales DESC;
GO

-- 4. Regional Performance by Country
SELECT
    c.country,
    COUNT(DISTINCT c.customer_key) AS unique_buyers,
    COUNT(DISTINCT f.order_number) AS total_orders,
    SUM(f.sales_amount) AS total_sales,
    CAST(SUM(f.sales_amount) * 1.0 / NULLIF(COUNT(DISTINCT f.order_number), 0) AS DECIMAL(10, 2)) AS aov
FROM gold.fact_sales f
INNER JOIN gold.dim_customers c ON f.customer_key = c.customer_key
GROUP BY c.country
ORDER BY total_sales DESC;
GO

-- 5. Customer Cohort Segmentation (VIP / Regular / New)
--    VIP     : Lifespan >= 12 months AND Total Spend >= 5,000
--    Regular : Lifespan >= 12 months AND Total Spend <  5,000
--    New     : Lifespan <  12 months
WITH customer_spending AS (
    SELECT
        c.customer_key,
        SUM(f.sales_amount) AS total_spend,
        COUNT(DISTINCT f.order_number) AS total_orders,
        MIN(f.order_date) AS first_order_date,
        MAX(f.order_date) AS last_order_date,
        DATEDIFF(MONTH, MIN(f.order_date), MAX(f.order_date)) AS lifespan_months
    FROM gold.fact_sales f
    INNER JOIN gold.dim_customers c ON f.customer_key = c.customer_key
    WHERE f.order_date IS NOT NULL
    GROUP BY c.customer_key
),
segmented AS (
    SELECT
        customer_key,
        total_spend,
        total_orders,
        lifespan_months,
        CASE
            WHEN lifespan_months >= 12 AND total_spend >= 5000 THEN 'VIP'
            WHEN lifespan_months >= 12 AND total_spend <  5000 THEN 'Regular'
            ELSE 'New'
        END AS customer_segment
    FROM customer_spending
)
SELECT
    customer_segment,
    COUNT(*) AS customer_count,
    SUM(total_spend) AS segment_revenue,
    CAST(AVG(total_spend * 1.0) AS DECIMAL(10, 2)) AS avg_ltv,
    CAST(SUM(total_spend) * 100.0 / SUM(SUM(total_spend)) OVER () AS DECIMAL(6, 2)) AS revenue_share_pct
FROM segmented
GROUP BY customer_segment
ORDER BY segment_revenue DESC;
GO
