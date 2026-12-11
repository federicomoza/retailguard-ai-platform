-- =========================================================================
-- RetailGuard AI — Gold Star Schema Analytical Queries
-- =========================================================================

-- 1. Executive GMV, Margin & Fraud Exposure by City
SELECT
    c.city_name,
    c.region,
    COUNT(f.tx_id) AS total_tx,
    ROUND(SUM(f.amount_cop), 2) AS gmv_cop,
    ROUND(SUM(f.gross_margin_cop), 2) AS gross_margin_cop,
    SUM(CASE WHEN f.decision = 'BLOCK' THEN 1 ELSE 0 END) AS blocked_tx,
    ROUND(SUM(CASE WHEN f.decision = 'BLOCK' THEN f.amount_cop ELSE 0 END), 2) AS fraud_prevented_cop
FROM fact_transactions f
JOIN dim_cities c ON f.tx_city = c.city_name
GROUP BY c.city_name, c.region
ORDER BY gmv_cop DESC;

-- 2. Channel Performance & Alert Rate
SELECT
    channel,
    COUNT(*) AS tx_count,
    ROUND(AVG(amount_cop), 2) AS avg_ticket_cop,
    ROUND(100.0 * SUM(CASE WHEN decision IN ('BLOCK', 'REVIEW') THEN 1 ELSE 0 END) / COUNT(*), 2) AS alert_rate_pct
FROM fact_transactions
GROUP BY channel
ORDER BY alert_rate_pct DESC;

-- 3. RFM Customer Segment Summary & Churn Risk
SELECT
    rfm_segment,
    COUNT(*) AS customer_count,
    ROUND(SUM(monetary_cop), 2) AS total_ltv_cop,
    ROUND(AVG(churn_probability), 2) AS avg_churn_prob
FROM gold_customer_rfm
GROUP BY rfm_segment
ORDER BY total_ltv_cop DESC;
