// =========================================================================
// RetailGuard AI — Power Query (M) Gold Layer & Dynamic Dim_Date
// Author: Federico Moza (@federicomoza)
// =========================================================================

let
    Source = Odbc.DataSource("dsn=RetailGuard_SQLite", [HierarchicalNavigation = true]),
    GoldFact = Source{[Name = "fact_transactions"]}[Data],
    TypedFact = Table.TransformColumnTypes(
        GoldFact,
        {
            {"tx_id", type text},
            {"tx_timestamp", type datetime},
            {"customer_id", type text},
            {"product_sku", type text},
            {"tx_city", type text},
            {"channel", type text},
            {"quantity", Int64.Type},
            {"amount_cop", Currency.Type},
            {"cost_cop", Currency.Type},
            {"gross_margin_cop", Currency.Type},
            {"risk_score", Int64.Type},
            {"risk_tier", type text},
            {"decision", type text}
        }
    ),
    AddedTxDate = Table.AddColumn(TypedFact, "tx_date", each DateTime.Date([tx_timestamp]), type date)
in
    AddedTxDate
