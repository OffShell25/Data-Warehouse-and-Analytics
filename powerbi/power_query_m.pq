// =============================================================================
// Power Query (M) — Direct SQL Server Connection to Gold Star Schema Views
// Configure ServerName parameter (default: localhost\SQLEXPRESS)
// =============================================================================

let
    ServerName = "localhost\SQLEXPRESS",
    DatabaseName = "DataWarehouse",
    Source = Sql.Database(ServerName, DatabaseName),

    gold_fact_sales    = Source{[Schema="gold", Item="fact_sales"]}[Data],
    gold_dim_customers = Source{[Schema="gold", Item="dim_customers"]}[Data],
    gold_dim_products  = Source{[Schema="gold", Item="dim_products"]}[Data],
    gold_dim_date      = Source{[Schema="gold", Item="dim_date"]}[Data]
in
    [
        fact_sales    = gold_fact_sales,
        dim_customers = gold_dim_customers,
        dim_products  = gold_dim_products,
        dim_date      = gold_dim_date
    ]
