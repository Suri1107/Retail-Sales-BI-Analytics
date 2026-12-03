-- ==============================================================================
-- Candidate Migration: 006_optimized_gold_views.sql
-- Milestone 8: Gold Layer Query Optimization
-- Specification: Evaluates fn_get_effective_tenant() once against active dataset pointer
-- Preserves: SQL SECURITY DEFINER ('gold_view_definer'@'localhost')
-- Preserves: fn_get_effective_tenant() security validation and fail-closed behavior
-- Target: Sub-second analytics response times (<1.5s)
-- Status: CANDIDATE DESIGN (DO NOT EXECUTE WITHOUT EXPLICIT USER APPROVAL)
-- ==============================================================================

USE retail_sales_db;

-- ------------------------------------------------------------------------------
-- View 1: Executive Sales Overview & Financial KPIs
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_sales_overview AS
SELECT
    av.tenant_id,
    COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) AS total_orders,
    COUNT(DISTINCT sr.customer_id) AS total_customers,
    COUNT(DISTINCT CASE WHEN sr.is_guest_checkout = TRUE THEN sr.invoice_no END) AS guest_orders,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS total_units_sold,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00) AS gross_sales,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS credit_note_refunds,
    COALESCE(SUM(CASE 
        WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount 
        WHEN sr.transaction_type = 'CREDIT_NOTE' THEN sr.total_amount 
        ELSE 0.00 
    END), 0.00) AS net_sales,
    CASE 
        WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 0 
        THEN ROUND(
            SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount WHEN sr.transaction_type = 'CREDIT_NOTE' THEN sr.total_amount ELSE 0.00 END) / 
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END), 
            2
        )
        ELSE 0.00 
    END AS average_order_value,
    CASE 
        WHEN SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) > 0 
        THEN ROUND(
            SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END) / 
            SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) * 100.0, 
            2
        )
        ELSE 0.00 
    END AS return_rate_pct
FROM tenant_dataset_active_version av
JOIN silver_retail_transactions sr
  ON sr.tenant_id = av.tenant_id
 AND sr.dataset_id = av.dataset_id
 AND sr.upload_id = av.active_upload_id
 AND sr.fencing_token = av.active_fencing_token
WHERE av.tenant_id = fn_get_effective_tenant()
GROUP BY av.tenant_id;


-- ------------------------------------------------------------------------------
-- View 2: Executive Daily Sales Performance
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_executive_daily_sales AS
SELECT
    av.tenant_id,
    DATE(sr.invoice_date)                      AS sales_date,
    COUNT(DISTINCT sr.invoice_no)              AS total_invoices,
    COUNT(DISTINCT sr.customer_id)             AS total_customers,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS total_units_sold,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' 
             THEN sr.total_amount ELSE 0.00 END), 0.00) AS gross_commercial_revenue,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' 
             THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS credit_note_refunds,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' 
             THEN sr.total_amount 
             WHEN sr.transaction_type = 'CREDIT_NOTE' 
             THEN sr.total_amount ELSE 0.00 END), 0.00) AS net_commercial_revenue,
    CASE
        WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 0
        THEN ROUND(
            SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END) /
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            2
        )
        ELSE 0.00
    END AS average_order_value
FROM tenant_dataset_active_version av
JOIN silver_retail_transactions sr
  ON sr.tenant_id = av.tenant_id
 AND sr.dataset_id = av.dataset_id
 AND sr.upload_id = av.active_upload_id
 AND sr.fencing_token = av.active_fencing_token
WHERE av.tenant_id = fn_get_effective_tenant()
GROUP BY av.tenant_id, DATE(sr.invoice_date);


-- ------------------------------------------------------------------------------
-- View 3: Monthly Sales Trends & Aggregations
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_monthly_sales_trends AS
SELECT
    av.tenant_id,
    YEAR(sr.invoice_date)                      AS sales_year,
    MONTH(sr.invoice_date)                     AS sales_month,
    DATE_FORMAT(sr.invoice_date, '%Y-%m')      AS year_month_label,
    COUNT(DISTINCT sr.invoice_no)              AS total_invoices,
    COUNT(DISTINCT sr.customer_id)             AS total_customers,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS total_units_sold,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' 
             THEN sr.total_amount ELSE 0.00 END), 0.00) AS gross_commercial_revenue,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' 
             THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS credit_note_refunds,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' 
             THEN sr.total_amount 
             WHEN sr.transaction_type = 'CREDIT_NOTE' 
             THEN sr.total_amount ELSE 0.00 END), 0.00) AS net_commercial_revenue,
    CASE
        WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 0
        THEN ROUND(
            SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END) /
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            2
        )
        ELSE 0.00
    END AS average_order_value
FROM tenant_dataset_active_version av
JOIN silver_retail_transactions sr
  ON sr.tenant_id = av.tenant_id
 AND sr.dataset_id = av.dataset_id
 AND sr.upload_id = av.active_upload_id
 AND sr.fencing_token = av.active_fencing_token
WHERE av.tenant_id = fn_get_effective_tenant()
GROUP BY av.tenant_id, YEAR(sr.invoice_date), MONTH(sr.invoice_date), DATE_FORMAT(sr.invoice_date, '%Y-%m');


-- ------------------------------------------------------------------------------
-- View 4: Product Performance & Velocity
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_product_performance AS
SELECT
    av.tenant_id,
    sr.stock_code,
    sr.description,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS total_quantity_sold,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00) AS gross_revenue,
    SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.quantity) ELSE 0 END) AS total_quantity_refunded,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS refund_value,
    COALESCE(SUM(CASE 
        WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount 
        WHEN sr.transaction_type = 'CREDIT_NOTE' THEN sr.total_amount 
        ELSE 0.00 
    END), 0.00) AS net_revenue,
    COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) AS orders_count,
    CASE 
        WHEN SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) > 0
        THEN ROUND(
            SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) /
            SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END),
            2
        )
        ELSE 0.00
    END AS average_selling_price
FROM tenant_dataset_active_version av
JOIN silver_retail_transactions sr
  ON sr.tenant_id = av.tenant_id
 AND sr.dataset_id = av.dataset_id
 AND sr.upload_id = av.active_upload_id
 AND sr.fencing_token = av.active_fencing_token
WHERE av.tenant_id = fn_get_effective_tenant()
GROUP BY av.tenant_id, sr.stock_code, sr.description;


-- ------------------------------------------------------------------------------
-- View 5: Customer RFM Segmentation & Behavior
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_customer_rfm_segmentation AS
SELECT
    av.tenant_id,
    sr.customer_id,
    MIN(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_date END) AS first_purchase_date,
    MAX(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_date END) AS last_purchase_date,
    COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) AS total_orders,
    CASE WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 1 THEN TRUE ELSE FALSE END AS is_repeat_customer,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS total_units_purchased,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00) AS total_monetary_value,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS total_refunds,
    COALESCE(SUM(CASE 
        WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount 
        WHEN sr.transaction_type = 'CREDIT_NOTE' THEN sr.total_amount 
        ELSE 0.00 
    END), 0.00) AS net_monetary_value,
    CASE 
        WHEN SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) > 0
        THEN ROUND(
            SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END) /
            SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) * 100.0,
            2
        )
        ELSE 0.00
    END AS return_rate_pct
FROM tenant_dataset_active_version av
JOIN silver_retail_transactions sr
  ON sr.tenant_id = av.tenant_id
 AND sr.dataset_id = av.dataset_id
 AND sr.upload_id = av.active_upload_id
 AND sr.fencing_token = av.active_fencing_token
WHERE av.tenant_id = fn_get_effective_tenant()
  AND sr.customer_id IS NOT NULL
GROUP BY av.tenant_id, sr.customer_id;


-- ------------------------------------------------------------------------------
-- View 6: Geographical Performance by Country
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_country_performance AS
SELECT
    av.tenant_id,
    sr.country,
    COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) AS total_orders,
    COUNT(DISTINCT sr.customer_id) AS total_customers,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS total_units_sold,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00) AS gross_revenue,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS refund_value,
    COALESCE(SUM(CASE 
        WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount 
        WHEN sr.transaction_type = 'CREDIT_NOTE' THEN sr.total_amount 
        ELSE 0.00 
    END), 0.00) AS net_revenue,
    CASE
        WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 0
        THEN ROUND(
            SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END) /
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            2
        )
        ELSE 0.00
    END AS average_order_value
FROM tenant_dataset_active_version av
JOIN silver_retail_transactions sr
  ON sr.tenant_id = av.tenant_id
 AND sr.dataset_id = av.dataset_id
 AND sr.upload_id = av.active_upload_id
 AND sr.fencing_token = av.active_fencing_token
WHERE av.tenant_id = fn_get_effective_tenant()
GROUP BY av.tenant_id, sr.country;


-- ------------------------------------------------------------------------------
-- View 7: Customer Cancellation & Churn Analysis
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_cancellation_and_churn_analysis AS
WITH
customer_returns AS (
    SELECT
        av.tenant_id,
        sr.customer_id,
        YEAR(sr.invoice_date)            AS return_year,
        MONTH(sr.invoice_date)           AS return_month,
        SUM(sr.total_amount)             AS return_value,
        COUNT(DISTINCT sr.invoice_no)    AS return_invoice_count,
        COUNT(*)                         AS return_line_count
    FROM tenant_dataset_active_version av
    JOIN silver_retail_transactions sr
      ON sr.tenant_id = av.tenant_id
     AND sr.dataset_id = av.dataset_id
     AND sr.upload_id = av.active_upload_id
     AND sr.fencing_token = av.active_fencing_token
    WHERE av.tenant_id = fn_get_effective_tenant()
      AND sr.transaction_type = 'CREDIT_NOTE'
      AND sr.customer_id IS NOT NULL
    GROUP BY av.tenant_id, sr.customer_id, return_year, return_month
),
commercial_sales AS (
    SELECT
        av.tenant_id,
        sr.customer_id,
        YEAR(sr.invoice_date)            AS sale_year,
        MONTH(sr.invoice_date)           AS sale_month,
        SUM(sr.total_amount)             AS sale_value,
        COUNT(DISTINCT sr.invoice_no)    AS sale_invoice_count
    FROM tenant_dataset_active_version av
    JOIN silver_retail_transactions sr
      ON sr.tenant_id = av.tenant_id
     AND sr.dataset_id = av.dataset_id
     AND sr.upload_id = av.active_upload_id
     AND sr.fencing_token = av.active_fencing_token
    WHERE av.tenant_id = fn_get_effective_tenant()
      AND sr.transaction_type = 'COMMERCIAL_SALE'
    GROUP BY av.tenant_id, sr.customer_id, sale_year, sale_month
),
adjustment_summary AS (
    SELECT
        av.tenant_id,
        sr.transaction_type,
        YEAR(sr.invoice_date)            AS adj_year,
        MONTH(sr.invoice_date)           AS adj_month,
        SUM(sr.total_amount)             AS adjustment_value,
        COUNT(*)                         AS adjustment_count
    FROM tenant_dataset_active_version av
    JOIN silver_retail_transactions sr
      ON sr.tenant_id = av.tenant_id
     AND sr.dataset_id = av.dataset_id
     AND sr.upload_id = av.active_upload_id
     AND sr.fencing_token = av.active_fencing_token
    WHERE av.tenant_id = fn_get_effective_tenant()
      AND sr.transaction_type IN ('SYSTEM_ADJUSTMENT', 'BAD_DEBT_ADJUSTMENT')
    GROUP BY av.tenant_id, sr.transaction_type, adj_year, adj_month
)
SELECT
    r.tenant_id,
    r.customer_id,
    r.return_year,
    r.return_month,
    r.return_value,
    r.return_invoice_count,
    s.sale_value,
    s.sale_invoice_count,
    CASE
        WHEN s.sale_value IS NULL OR s.sale_value = 0 THEN NULL
        ELSE ROUND(ABS(r.return_value) / s.sale_value * 100.0, 2)
    END AS return_rate_pct,
    'CREDIT_NOTE' AS adjustment_type_note
FROM customer_returns r
LEFT JOIN commercial_sales s
       ON s.tenant_id   = r.tenant_id
      AND s.customer_id = r.customer_id
      AND s.sale_year   = r.return_year
      AND s.sale_month  = r.return_month
UNION ALL
SELECT
    a.tenant_id,
    NULL               AS customer_id,
    a.adj_year         AS return_year,
    a.adj_month        AS return_month,
    a.adjustment_value AS return_value,
    NULL               AS return_invoice_count,
    NULL               AS sale_value,
    NULL               AS sale_invoice_count,
    NULL               AS return_rate_pct,
    a.transaction_type AS adjustment_type_note
FROM adjustment_summary a;


-- ------------------------------------------------------------------------------
-- View 8: Product Affinity & Basket Analysis
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_product_affinity AS
SELECT
    av.tenant_id,
    a.stock_code AS item_a,
    b.stock_code AS item_b,
    COUNT(DISTINCT a.invoice_no) AS co_purchase_count
FROM tenant_dataset_active_version av
JOIN silver_retail_transactions a
  ON a.tenant_id = av.tenant_id
 AND a.dataset_id = av.dataset_id
 AND a.upload_id = av.active_upload_id
 AND a.fencing_token = av.active_fencing_token
JOIN silver_retail_transactions b
  ON b.tenant_id = a.tenant_id
 AND b.dataset_id = a.dataset_id
 AND b.upload_id = a.upload_id
 AND b.fencing_token = a.fencing_token
 AND b.invoice_no = a.invoice_no
 AND a.stock_code < b.stock_code
WHERE av.tenant_id = fn_get_effective_tenant()
  AND a.transaction_type = 'COMMERCIAL_SALE'
  AND b.transaction_type = 'COMMERCIAL_SALE'
GROUP BY av.tenant_id, a.stock_code, b.stock_code;


-- ------------------------------------------------------------------------------
-- View 9: Data Quality Metrics Summary
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_data_quality_metrics AS
SELECT
    av.tenant_id,
    s.dataset_id,
    s.upload_id,
    COUNT(*) AS total_staged_records,
    SUM(CASE WHEN s.is_quarantined = TRUE THEN 1 ELSE 0 END) AS quarantined_records_count,
    SUM(CASE WHEN s.raw_customer_id IS NULL OR TRIM(s.raw_customer_id) = '' THEN 1 ELSE 0 END) AS missing_customer_id_count,
    SUM(CASE WHEN s.raw_description IS NULL OR TRIM(s.raw_description) = '' THEN 1 ELSE 0 END) AS missing_description_count,
    SUM(CASE WHEN s.raw_unit_price = '0.0' OR s.raw_unit_price = '0.00' OR s.raw_unit_price = '0' THEN 1 ELSE 0 END) AS zero_unit_price_count,
    SUM(CASE WHEN s.raw_quantity LIKE '-%' THEN 1 ELSE 0 END) AS negative_quantity_count
FROM tenant_dataset_active_version av
JOIN stg_retail_transactions s
  ON s.tenant_id = av.tenant_id
 AND s.dataset_id = av.dataset_id
 AND s.upload_id = av.active_upload_id
 AND s.fencing_token = av.active_fencing_token
WHERE av.tenant_id = fn_get_effective_tenant()
GROUP BY av.tenant_id, s.dataset_id, s.upload_id;


-- ------------------------------------------------------------------------------
-- View 10: Data Quality Exceptions & Quarantine Log
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_data_quality_exceptions AS
SELECT
    av.tenant_id,
    s.dataset_id,
    s.upload_id,
    s.staging_row_id,
    s.source_row_index,
    s.raw_invoice_no,
    s.raw_stock_code,
    s.raw_description,
    s.raw_quantity,
    s.raw_unit_price,
    s.raw_customer_id,
    s.is_quarantined,
    s.quarantine_reason,
    s.staged_at
FROM tenant_dataset_active_version av
JOIN stg_retail_transactions s
  ON s.tenant_id = av.tenant_id
 AND s.dataset_id = av.dataset_id
 AND s.upload_id = av.active_upload_id
 AND s.fencing_token = av.active_fencing_token
WHERE av.tenant_id = fn_get_effective_tenant()
  AND s.is_quarantined = TRUE;
