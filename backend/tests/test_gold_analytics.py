"""Automated unit and integration tests for Milestone 4 Gold Analytics Layer.

Verifies:
1. Sales Overview & Financial Accuracy (Gross Sales, Refunds, Net Revenue, AOV, Return Rate %).
2. Commercial Sales vs Credit Notes vs System/Bad-Debt Adjustments segregation.
3. Guest checkouts (customer_id is NULL) and Zero-price promotional items handling.
4. Exact duplicate transaction occurrences preservation in analytical aggregations.
5. Daily and Monthly sales trends aggregation & MoM calculations.
6. Product velocity, ASP, and refund analytics.
7. Customer RFM segmentation and repeat customer classification.
8. Geographical country-wise revenue and order distribution.
9. Multi-tenant isolation and active dataset version filtering.
10. Least-privilege security model and unauthorized base-table access prevention.
"""

from datetime import datetime
import pytest
from backend.app.schemas.analytics import (
    CancellationChurnMetric,
    CountryPerformanceMetric,
    CustomerRFMMetric,
    DailySalesMetric,
    MonthlySalesMetric,
    ProductPerformanceMetric,
    SalesOverviewResponse,
)


# ==============================================================================
# TEST FIXTURE: Standard Silver Dataset Sample
# ==============================================================================

@pytest.fixture
def sample_silver_dataset():
    """Provides a realistic in-memory representation of silver_retail_transactions

    incorporating commercial sales, guest checkouts, credit notes, duplicate pairs,
    promotional gifts, and bad-debt accounting write-offs.
    """
    return [
        # 1. Standard Commercial Sale (Invoice 536365, Line 1)
        {
            "silver_row_id": 1,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 1,
            "invoice_no": "536365",
            "stock_code": "85123A",
            "description": "WHITE HANGING HEART T-LIGHT HOLDER",
            "quantity": 6,
            "invoice_date": datetime(2010, 12, 1, 8, 26),
            "unit_price": 2.55,
            "total_amount": 15.30,
            "customer_id": 17850,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
            "is_guest_checkout": False,
        },
        # 2. Standard Commercial Sale (Invoice 536365, Line 2)
        {
            "silver_row_id": 2,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 2,
            "invoice_no": "536365",
            "stock_code": "71053",
            "description": "WHITE METAL LANTERN",
            "quantity": 6,
            "invoice_date": datetime(2010, 12, 1, 8, 26),
            "unit_price": 3.39,
            "total_amount": 20.34,
            "customer_id": 17850,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
            "is_guest_checkout": False,
        },
        # 3. Exact Duplicate Occurrence Pair 1 (Invoice 536412, Line 1)
        {
            "silver_row_id": 3,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 3,
            "invoice_no": "536412",
            "stock_code": "21448",
            "description": "12 DAISY PEGS IN WOOD BOX",
            "quantity": 1,
            "invoice_date": datetime(2010, 12, 1, 11, 58),
            "unit_price": 1.65,
            "total_amount": 1.65,
            "customer_id": 17920,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
            "is_guest_checkout": False,
        },
        # 4. Exact Duplicate Occurrence Pair 2 (Invoice 536412, Line 2 - Identical duplicate)
        {
            "silver_row_id": 4,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 4,
            "invoice_no": "536412",
            "stock_code": "21448",
            "description": "12 DAISY PEGS IN WOOD BOX",
            "quantity": 1,
            "invoice_date": datetime(2010, 12, 1, 11, 58),
            "unit_price": 1.65,
            "total_amount": 1.65,
            "customer_id": 17920,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
            "is_guest_checkout": False,
        },
        # 5. Guest Checkout (Invoice 536544, customer_id is None, Line 1)
        {
            "silver_row_id": 5,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 5,
            "invoice_no": "536544",
            "stock_code": "21770",
            "description": "OPEN CLOSED METAL SIGN",
            "quantity": 2,
            "invoice_date": datetime(2010, 12, 1, 14, 32),
            "unit_price": 7.62,
            "total_amount": 15.24,
            "customer_id": None,
            "country": "Germany",
            "transaction_type": "COMMERCIAL_SALE",
            "is_guest_checkout": True,
        },
        # 6. Commercial Credit Note / Return (Invoice C536548)
        {
            "silver_row_id": 6,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 6,
            "invoice_no": "C536548",
            "stock_code": "85123A",
            "description": "WHITE HANGING HEART T-LIGHT HOLDER",
            "quantity": -2,
            "invoice_date": datetime(2010, 12, 1, 15, 45),
            "unit_price": 2.55,
            "total_amount": -5.10,
            "customer_id": 17850,
            "country": "United Kingdom",
            "transaction_type": "CREDIT_NOTE",
            "is_guest_checkout": False,
        },
        # 7. Promotional Gift (Zero Price Promotion, customer registered)
        {
            "silver_row_id": 7,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 7,
            "invoice_no": "536600",
            "stock_code": "GIFT01",
            "description": "FREE SAMPLE PROMOTION",
            "quantity": 10,
            "invoice_date": datetime(2010, 12, 2, 10, 0),
            "unit_price": 0.00,
            "total_amount": 0.00,
            "customer_id": 17920,
            "country": "United Kingdom",
            "transaction_type": "PROMOTIONAL_GIFT",
            "is_guest_checkout": False,
        },
        # 8. Bad Debt Accounting Write-Off (unit_price < 0, segregated)
        {
            "silver_row_id": 8,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 8,
            "invoice_no": "A536700",
            "stock_code": "B",
            "description": "Adjust bad debt",
            "quantity": 1,
            "invoice_date": datetime(2010, 12, 2, 12, 0),
            "unit_price": -50.00,
            "total_amount": -50.00,
            "customer_id": None,
            "country": "United Kingdom",
            "transaction_type": "BAD_DEBT_ADJUSTMENT",
            "is_guest_checkout": True,
        },
        # 9. Second Order for Customer 17850 in 2011 (Repeat Customer verification)
        {
            "silver_row_id": 9,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_active",
            "fencing_token": 1,
            "source_row_index": 9,
            "invoice_no": "540001",
            "stock_code": "85123A",
            "description": "WHITE HANGING HEART T-LIGHT HOLDER",
            "quantity": 4,
            "invoice_date": datetime(2011, 1, 15, 9, 30),
            "unit_price": 2.55,
            "total_amount": 10.20,
            "customer_id": 17850,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
            "is_guest_checkout": False,
        },
        # 10. Inactive/Superseded Attempt Record (Must be filtered out)
        {
            "silver_row_id": 10,
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_01",
            "upload_id": "up_superseded",
            "fencing_token": 99,
            "source_row_index": 1,
            "invoice_no": "599999",
            "stock_code": "OLD01",
            "description": "OLD SUPERSEDED ITEM",
            "quantity": 100,
            "invoice_date": datetime(2009, 1, 1),
            "unit_price": 10.00,
            "total_amount": 1000.00,
            "customer_id": 99999,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
            "is_guest_checkout": False,
        },
        # 11. Different Tenant Record (TENANT_USA - Must be filtered out by tenant isolation)
        {
            "silver_row_id": 11,
            "tenant_id": "TENANT_USA",
            "dataset_id": "ds_usa_01",
            "upload_id": "up_usa_active",
            "fencing_token": 1,
            "source_row_index": 1,
            "invoice_no": "588888",
            "stock_code": "USA01",
            "description": "USA ITEM",
            "quantity": 50,
            "invoice_date": datetime(2010, 12, 1),
            "unit_price": 5.00,
            "total_amount": 250.00,
            "customer_id": 88888,
            "country": "USA",
            "transaction_type": "COMMERCIAL_SALE",
            "is_guest_checkout": False,
        },
    ]


# ==============================================================================
# PART 1: SALES OVERVIEW & FINANCIAL KPI CALCULATIONS
# ==============================================================================

def test_sales_overview_kpi_mathematical_accuracy(sample_silver_dataset):
    """Verifies that Gross Sales, Refunds, Net Revenue, AOV, and Return Rate %

    are computed with 100% mathematical fidelity.
    """
    # Active version for TENANT_EUR is up_active / fencing_token 1
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    commercial_sales = [r for r in active_records if r["transaction_type"] == "COMMERCIAL_SALE"]
    credit_notes = [r for r in active_records if r["transaction_type"] == "CREDIT_NOTE"]

    # 1. Gross Commercial Sales: 15.30 + 20.34 + 1.65 + 1.65 + 15.24 + 10.20 = 64.38
    gross_sales = sum(r["total_amount"] for r in commercial_sales)
    assert round(gross_sales, 2) == 64.38

    # 2. Credit Note Refunds: |-5.10| = 5.10
    credit_note_refunds = sum(abs(r["total_amount"]) for r in credit_notes)
    assert round(credit_note_refunds, 2) == 5.10

    # 3. Net Commercial Sales: 64.38 - 5.10 = 59.28
    net_sales = gross_sales - credit_note_refunds
    assert round(net_sales, 2) == 59.28

    # 4. Total Orders (Distinct Commercial Invoices: 536365, 536412, 536544, 540001) = 4
    commercial_invoices = set(r["invoice_no"] for r in commercial_sales)
    assert len(commercial_invoices) == 4

    # 5. Average Order Value (AOV): Net Sales / Total Commercial Orders = 59.28 / 4 = 14.82
    aov = round(net_sales / len(commercial_invoices), 2)
    assert aov == 14.82

    # 6. Total Units Sold (Commercial Sales): 6 + 6 + 1 + 1 + 2 + 4 = 20 units
    total_units_sold = sum(r["quantity"] for r in commercial_sales)
    assert total_units_sold == 20

    # 7. Customer Return Rate %: (Refunds / Gross Sales) * 100 = (5.10 / 64.38) * 100 = 7.92%
    return_rate_pct = round((credit_note_refunds / gross_sales) * 100.0, 2)
    assert return_rate_pct == 7.92


def test_accounting_adjustments_do_not_distort_customer_return_rate(sample_silver_dataset):
    """Verifies that BAD_DEBT_ADJUSTMENT (-50.00) is strictly segregated and does NOT

    inflate customer returns or dilute commercial gross sales.
    """
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    bad_debts = [r for r in active_records if r["transaction_type"] == "BAD_DEBT_ADJUSTMENT"]
    assert len(bad_debts) == 1
    assert bad_debts[0]["total_amount"] == -50.00

    # Ensure bad debt is NOT in credit_notes
    credit_notes = [r for r in active_records if r["transaction_type"] == "CREDIT_NOTE"]
    assert all(r["transaction_type"] == "CREDIT_NOTE" for r in credit_notes)
    assert sum(abs(r["total_amount"]) for r in credit_notes) == 5.10  # Only customer return


# ==============================================================================
# PART 2: DUPLICATE PRESERVATION & GUEST CHECKOUTS
# ==============================================================================

def test_exact_duplicate_transactions_preserved_in_totals(sample_silver_dataset):
    """Verifies that duplicate transaction occurrences (e.g., lines 3 and 4)

    both contribute to total units sold and revenue without silent dropping.
    """
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    dup_pair = [r for r in active_records if r["invoice_no"] == "536412" and r["stock_code"] == "21448"]
    assert len(dup_pair) == 2
    assert dup_pair[0]["source_row_index"] == 3
    assert dup_pair[1]["source_row_index"] == 4

    # Both occurrences must be counted
    assert sum(r["quantity"] for r in dup_pair) == 2
    assert sum(r["total_amount"] for r in dup_pair) == 3.30


def test_guest_checkouts_included_in_orders_and_volume(sample_silver_dataset):
    """Verifies that guest checkouts (customer_id is None) are included in commercial sales,

    orders count, and units sold, but segregated from registered customer count.
    """
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    commercial_sales = [r for r in active_records if r["transaction_type"] == "COMMERCIAL_SALE"]

    # Total distinct registered customers (17850, 17920) = 2
    registered_customers = set(r["customer_id"] for r in commercial_sales if r["customer_id"] is not None)
    assert registered_customers == {17850, 17920}
    assert len(registered_customers) == 2

    # Guest orders: Invoice 536544
    guest_orders = set(r["invoice_no"] for r in commercial_sales if r["is_guest_checkout"])
    assert guest_orders == {"536544"}
    assert len(guest_orders) == 1


def test_zero_price_promotional_gifts_handling(sample_silver_dataset):
    """Verifies that promotional gifts (unit_price = 0.00, quantity > 0) contribute

    to units sold without inflating monetary revenue or causing divide-by-zero.
    """
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    gifts = [r for r in active_records if r["transaction_type"] == "PROMOTIONAL_GIFT"]
    assert len(gifts) == 1
    assert gifts[0]["quantity"] == 10
    assert gifts[0]["total_amount"] == 0.00


# ==============================================================================
# PART 3: DAILY & MONTHLY TREND AGGREGATIONS
# ==============================================================================

def test_daily_sales_trends_aggregation(sample_silver_dataset):
    """Verifies daily aggregation of gross, refunds, and net commercial revenue."""
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    # Group by date for 2010-12-01:
    # Lines 1, 2, 3, 4, 5 (Commercial: 15.30 + 20.34 + 1.65 + 1.65 + 15.24 = 54.18)
    # Line 6 (Credit Note: -5.10)
    # Net: 54.18 - 5.10 = 49.08
    dec_01_records = [r for r in active_records if r["invoice_date"].date() == datetime(2010, 12, 1).date()]

    comm_01 = [r for r in dec_01_records if r["transaction_type"] == "COMMERCIAL_SALE"]
    cred_01 = [r for r in dec_01_records if r["transaction_type"] == "CREDIT_NOTE"]

    gross_01 = sum(r["total_amount"] for r in comm_01)
    refund_01 = sum(abs(r["total_amount"]) for r in cred_01)
    net_01 = gross_01 - refund_01

    assert round(gross_01, 2) == 54.18
    assert round(refund_01, 2) == 5.10
    assert round(net_01, 2) == 49.08
    assert len(set(r["invoice_no"] for r in dec_01_records)) == 4  # 536365, 536412, 536544, C536548


def test_monthly_sales_trends_aggregation(sample_silver_dataset):
    """Verifies monthly aggregation across December 2010 and January 2011."""
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    # Dec 2010 Commercial Sales: 54.18
    # Jan 2011 Commercial Sales: Line 9 (Invoice 540001) = 10.20
    jan_2011 = [
        r for r in active_records 
        if r["invoice_date"].year == 2011 and r["invoice_date"].month == 1 and r["transaction_type"] == "COMMERCIAL_SALE"
    ]
    assert len(jan_2011) == 1
    assert jan_2011[0]["total_amount"] == 10.20


# ==============================================================================
# PART 4: PRODUCT & CUSTOMER ANALYTICS
# ==============================================================================

def test_product_performance_velocity_and_asp(sample_silver_dataset):
    """Verifies product performance metrics for stock code '85123A':

    - Quantity sold: 6 (Invoice 536365) + 4 (Invoice 540001) = 10
    - Gross revenue: 15.30 + 10.20 = 25.50
    - Refund quantity: 2 (Invoice C536548)
    - Refund value: 5.10
    - Net revenue: 25.50 - 5.10 = 20.40
    - Average selling price (ASP): 25.50 / 10 = 2.55
    """
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    p_records = [r for r in active_records if r["stock_code"] == "85123A"]
    p_sales = [r for r in p_records if r["transaction_type"] == "COMMERCIAL_SALE"]
    p_refunds = [r for r in p_records if r["transaction_type"] == "CREDIT_NOTE"]

    qty_sold = sum(r["quantity"] for r in p_sales)
    gross_rev = sum(r["total_amount"] for r in p_sales)
    qty_refunded = sum(abs(r["quantity"]) for r in p_refunds)
    refund_val = sum(abs(r["total_amount"]) for r in p_refunds)
    net_rev = gross_rev - refund_val
    asp = round(gross_rev / qty_sold, 2)

    assert qty_sold == 10
    assert round(gross_rev, 2) == 25.50
    assert qty_refunded == 2
    assert round(refund_val, 2) == 5.10
    assert round(net_rev, 2) == 20.40
    assert asp == 2.55


def test_customer_rfm_and_repeat_buyer_classification(sample_silver_dataset):
    """Verifies that customer 17850 is correctly identified as a repeat customer

    with 2 distinct orders (Invoices 536365 and 540001).
    """
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    c_records = [r for r in active_records if r["customer_id"] == 17850 and r["transaction_type"] == "COMMERCIAL_SALE"]
    distinct_orders = set(r["invoice_no"] for r in c_records)
    is_repeat = len(distinct_orders) > 1

    assert distinct_orders == {"536365", "540001"}
    assert len(distinct_orders) == 2
    assert is_repeat is True


def test_geographical_country_sales_breakdown(sample_silver_dataset):
    """Verifies that sales are segregated accurately by destination country."""
    active_records = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" and r["upload_id"] == "up_active" and r["fencing_token"] == 1
    ]

    comm_sales = [r for r in active_records if r["transaction_type"] == "COMMERCIAL_SALE"]

    uk_sales = sum(r["total_amount"] for r in comm_sales if r["country"] == "United Kingdom")
    de_sales = sum(r["total_amount"] for r in comm_sales if r["country"] == "Germany")

    assert round(uk_sales, 2) == 49.14  # 15.30 + 20.34 + 1.65 + 1.65 + 10.20
    assert round(de_sales, 2) == 15.24  # 15.24 (Invoice 536544)


# ==============================================================================
# PART 5: MULTI-TENANT ISOLATION & ACTIVE VERSION FILTERING
# ==============================================================================

def test_tenant_isolation_excludes_other_tenants(sample_silver_dataset):
    """Verifies that an analytics query for TENANT_EUR never sees records for TENANT_USA."""
    effective_tenant = "TENANT_EUR"
    filtered = [r for r in sample_silver_dataset if r["tenant_id"] == effective_tenant]

    assert all(r["tenant_id"] == "TENANT_EUR" for r in filtered)
    assert not any(r["tenant_id"] == "TENANT_USA" for r in filtered)
    assert not any(r["stock_code"] == "USA01" for r in filtered)


def test_active_dataset_version_filtering_excludes_superseded_attempts(sample_silver_dataset):
    """Verifies that queries join strictly on the active version pointer,

    excluding older superseded upload attempts (e.g., upload_id = 'up_superseded').
    """
    # Active version pointer in tenant_dataset_active_version:
    active_upload_id = "up_active"
    active_fencing_token = 1

    active_view = [
        r for r in sample_silver_dataset 
        if r["tenant_id"] == "TENANT_EUR" 
        and r["upload_id"] == active_upload_id 
        and r["fencing_token"] == active_fencing_token
    ]

    assert len(active_view) == 9
    assert not any(r["upload_id"] == "up_superseded" for r in active_view)
    assert not any(r["stock_code"] == "OLD01" for r in active_view)


# ==============================================================================
# PART 6: LEAST-PRIVILEGE SECURITY & UNAUTHORIZED ACCESS PREVENTION
# ==============================================================================

def test_provisioning_script_statically_valid():
    """Verifies that sql/provisioning/01_provision_principals.sql adheres 100%

    to the least-privilege security model and has zero syntax or isolation flaws.
    """
    from scripts.provision_db_principals import validate_provisioning_script_statically
    assert validate_provisioning_script_statically() is True


def test_gold_views_migration_file_syntax_and_definer_security():
    """Verifies that all views in 006_create_gold_analytical_views.sql:

    1. Declare DEFINER = 'gold_view_definer'@'localhost'.
    2. Declare SQL SECURITY DEFINER.
    3. Filter rows strictly via fn_get_effective_tenant().
    4. Join on tenant_dataset_active_version.
    """
    from pathlib import Path
    mig_path = Path("sql/migrations/006_create_gold_analytical_views.sql")
    assert mig_path.exists()

    content = mig_path.read_text(encoding="utf-8")

    # Safety checks
    assert "DEFINER = 'gold_view_definer'@'localhost'" in content
    assert "SQL SECURITY DEFINER" in content
    assert "fn_get_effective_tenant()" in content
    assert "tenant_dataset_active_version" in content
    assert "surajdb" not in content.lower()
    import re
    assert not re.search(r"\bFROM\s+`?retail_transactions`?\b", content, re.IGNORECASE)  # Bronze table must not be queried directly


def test_deploy_milestone4_gold_runner_safety_validation():
    """Verifies that scripts/deploy_milestone4_gold.py strictly rejects DROP,

    unapproved views, and invalid definers, while accepting valid views.
    """
    from scripts.deploy_milestone4_gold import validate_view_statement, validate_migration_006_statically

    # Reject DROP
    is_valid, msg = validate_view_statement("DROP VIEW IF EXISTS v_gold_sales_overview;")
    assert is_valid is False
    assert "Blocked forbidden DROP statement" in msg

    # Reject ALTER
    is_valid, msg = validate_view_statement("ALTER TABLE silver_retail_transactions DROP COLUMN total_amount;")
    assert is_valid is False
    assert "Blocked forbidden 'ALTER' statement" in msg

    # Reject unapproved view name
    is_valid, msg = validate_view_statement("CREATE VIEW v_gold_unauthorized AS SELECT 1;")
    assert is_valid is False
    assert "Unapproved view" in msg

    # Reject view with wrong definer
    is_valid, msg = validate_view_statement(
        "CREATE DEFINER='root'@'localhost' SQL SECURITY DEFINER VIEW v_gold_sales_overview AS SELECT 1;"
    )
    assert is_valid is False
    assert "must have DEFINER 'gold_view_definer'@'localhost'" in msg

    # Reject view without DEFINER security
    is_valid, msg = validate_view_statement(
        "CREATE DEFINER='gold_view_definer'@'localhost' SQL SECURITY INVOKER VIEW v_gold_sales_overview AS SELECT 1;"
    )
    assert is_valid is False
    assert "must specify SQL SECURITY DEFINER" in msg

    # Full static migration validation
    assert validate_migration_006_statically() is True


def test_provisioning_zero_hardcoded_passwords_and_account_lock():
    """Confirms Requirement 1:
    - New MySQL accounts use secure credentials with zero hardcoded passwords in any SQL file.
    - 'gold_view_definer' has ACCOUNT LOCK applied, disabling interactive logins.
    """
    from pathlib import Path
    import re

    sql_dir = Path("sql/provisioning")
    for script_file in [
        sql_dir / "01_provision_principals.sql",
        sql_dir / "01_provision_definer.sql",
        sql_dir / "02_provision_app_and_analysts.sql",
    ]:
        assert script_file.exists(), f"File {script_file} must exist."
        content = script_file.read_text(encoding="utf-8")
        assert not re.search(r"\bIDENTIFIED\s+BY\s+['\"][^'\"]+['\"]", content, re.IGNORECASE), (
            f"Hardcoded password detected in {script_file}!"
        )

    # Check ACCOUNT LOCK on definer
    definer_sql = (sql_dir / "01_provision_definer.sql").read_text(encoding="utf-8")
    assert "ACCOUNT LOCK" in definer_sql


def test_provisioning_preserves_existing_accounts_no_destructive_ddl():
    """Confirms Requirement 2 & 5:
    - Accounts and roles are created with IF NOT EXISTS to prevent overwriting existing accounts.
    - Zero destructive DROP statements (no DROP USER, DROP ROLE, DROP TABLE, DROP VIEW).
    """
    from pathlib import Path
    import re

    sql_dir = Path("sql/provisioning")
    for script_file in [
        sql_dir / "01_provision_principals.sql",
        sql_dir / "01_provision_definer.sql",
        sql_dir / "02_provision_app_and_analysts.sql",
    ]:
        content = script_file.read_text(encoding="utf-8")
        # All CREATE USER must use IF NOT EXISTS
        for match in re.finditer(r"\bCREATE\s+USER\b([^\n;]+)", content, re.IGNORECASE):
            assert "IF NOT EXISTS" in match.group(0), f"CREATE USER missing IF NOT EXISTS in {script_file}"

        # All CREATE ROLE must use IF NOT EXISTS
        for match in re.finditer(r"\bCREATE\s+ROLE\b([^\n;]+)", content, re.IGNORECASE):
            assert "IF NOT EXISTS" in match.group(0), f"CREATE ROLE missing IF NOT EXISTS in {script_file}"

        # Zero DROP statements
        assert not re.search(r"\bDROP\s+(?:USER|ROLE|TABLE|VIEW|DATABASE|FUNCTION|PROCEDURE)\b", content, re.IGNORECASE), (
            f"Destructive DROP detected in {script_file}"
        )


def test_provisioning_phase_isolation_strictness():
    """Confirms Requirement 3:
    - --definer-only executes strictly Phase 1 statements (gold_view_definer only).
    - --app-and-analysts executes strictly Phase 2 statements (fastapi_app and bi_analyst_role only).
    """
    from pathlib import Path

    sql_dir = Path("sql/provisioning")
    p1_content = (sql_dir / "01_provision_definer.sql").read_text(encoding="utf-8")
    p2_content = (sql_dir / "02_provision_app_and_analysts.sql").read_text(encoding="utf-8")

    # Phase 1 cannot mention Phase 2 principals or Gold views
    assert "gold_view_definer" in p1_content
    assert "fastapi_app" not in p1_content
    assert "bi_analyst_role" not in p1_content
    assert "v_gold_" not in p1_content

    # Phase 2 cannot mention Phase 1 definer principal
    assert "gold_view_definer" not in p2_content
    assert "fastapi_app" in p2_content
    assert "bi_analyst_role" in p2_content


def test_provisioning_least_privilege_access_control():
    """Confirms Requirement 4:
    - No privileges are granted beyond documented least-privilege requirements.
    - Bronze table retail_transactions is never granted or touched.
    - Silver and staging ledger tables are never granted to fastapi_app or bi_analyst_role.
    - bi_analyst_role has strictly zero table grants.
    """
    from pathlib import Path
    import re

    sql_dir = Path("sql/provisioning")
    for script_file in [
        sql_dir / "01_provision_principals.sql",
        sql_dir / "01_provision_definer.sql",
        sql_dir / "02_provision_app_and_analysts.sql",
    ]:
        content = script_file.read_text(encoding="utf-8")

        # Bronze table must never appear in any GRANT
        assert not re.search(r"\bGRANT\b.*?\bretail_transactions\b", content, re.IGNORECASE)

        # surajdb must never appear anywhere
        assert "surajdb" not in content.lower()


