# Power BI Semantic Model & Executive Dashboard Specification

## 1. Star Schema Relationships

All relationships follow Kimball best practices: **1-to-Many (`1:*`)** with **Single-Direction Cross-Filtering** flowing strictly from Dimension tables to the Fact table (avoiding bidirectional ambiguity and VertiPaq performance overhead).

| From Table (One) | Column | To Table (Many) | Column | Cardinality | Filter Direction | Active |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| `gold.dim_customers` | `customer_key` | `gold.fact_sales` | `customer_key` | `1:*` | Single | Yes |
| `gold.dim_products` | `product_key` | `gold.fact_sales` | `product_key` | `1:*` | Single | Yes |
| `gold.dim_date` | `date` | `gold.fact_sales` | `order_date` | `1:*` | Single | Yes |
| `gold.dim_date` | `date` | `gold.fact_sales` | `shipping_date` | `1:*` | Single | Inactive (`USERELATIONSHIP`) |

> **Note:** `gold.dim_date` is explicitly marked as the model's **Date Table** on `dim_date[date]` to enable `SAMEPERIODLASTYEAR`, `TOTALYTD`, and `DATESINPERIOD`.

---

## 2. Three-Page Executive Report Architecture

### Page 1 — Executive Revenue Overview
- **KPI Cards:** `Total Sales`, `Total Orders`, `Average Order Value (AOV)`, `Gross Margin %`, `YoY Revenue Growth %`
- **Primary Visual:** Monthly Revenue & Cumulative Running Total Combo Chart (`dim_date[year_month]`)
- **Breakdown Visual:** Annual Sales & YoY Growth Bar/Line Chart (`2021–2024`)
- **Slicers:** Year, Product Category, Country

### Page 2 — Product Category Pareto & Margin Mix
- **Visual 1:** Category Revenue Share % & Gross Margin % Clustered Bar Chart (`Bikes`, `Components`, `Clothing`, `Accessories`)
- **Visual 2:** Top 10 Subcategories Pareto Curve (Cumulative Revenue %)
- **Visual 3:** Maintenance Flag vs Product Line Matrix Table

### Page 3 — Customer Cohort & Regional Performance
- **Visual 1:** Customer Cohort Donut/Bar (`VIP`, `Regular`, `New` by Customer Count vs Revenue Share %)
- **Visual 2:** Country Choropleth / Horizontal Ranked Bar (`United States`, `Australia`, `United Kingdom`, `Germany`, `France`, `Canada`)
- **Visual 3:** Gender & Marital Status AOV Breakdown

---

## 3. Interactive Local Preview
Running `python run_pipeline.py` queries the live SQL Server `gold` schema and generates a self-contained interactive 3-page HTML executive dashboard at `powerbi/executive_dashboard.html` so stakeholders can explore all KPIs and charts immediately in any browser without requiring a Power BI Pro license.
