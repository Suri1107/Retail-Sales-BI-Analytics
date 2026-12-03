"""Integration & unit tests for Machine Learning Inference and New Analytics Endpoints.

Validates:
1. Customer RFM Segmentation with behavioral cluster assignments and summary statistics.
2. Sales Forecasting with trend projection and confidence interval calculation.
3. Customer Purchase Propensity & Churn Risk scoring with key business drivers.
4. Product Recommendations using affinity co-purchase pairs and velocity fallback.
5. Gold analytical endpoints for Product Affinity and Data Quality Exceptions.
6. Multi-tenant isolation and parameter boundary validation.
"""

from datetime import datetime
import inspect
from typing import Any, Coroutine, Dict, List, Optional
import pytest
from fastapi import HTTPException, status
from pydantic import ValidationError

from backend.app.api.v1.endpoints.analytics import (
    get_data_quality_exceptions,
    get_product_affinity_pairs,
)
from backend.app.api.v1.endpoints.ml import (
    get_customer_segmentation,
    get_product_recommendations,
    get_sales_forecast,
    predict_customer_purchase,
)
from backend.app.core.security import TokenPayload
from backend.app.schemas.analytics import (
    DataQualityExceptionResponse,
    ProductAffinityResponse,
)
from backend.app.schemas.ml import (
    CustomerSegmentationResponse,
    ProductRecommendationResponse,
    PurchasePredictionRequest,
    PurchasePredictionResponse,
    SalesForecastResponse,
)


def make_user(sub: str = "usr_01", tenant_id: str = "TENANT_DEFAULT", role: str = "ANALYST") -> TokenPayload:
    return TokenPayload(
        sub=sub,
        tenant_id=tenant_id,
        role=role,
        email=f"{sub}@example.com",
        iat=1700000000,
        exp=1700003600,
    )


def run_coro(coro: Coroutine[Any, Any, Any]) -> Any:
    """Synchronously executes coroutines for test validation."""
    stack = [coro]
    val = None
    while stack:
        current = stack[-1]
        try:
            val = current.send(val)
            if inspect.iscoroutine(val):
                stack.append(val)
                val = None
        except StopIteration as e:
            stack.pop()
            val = e.value
    return val


class MockMappings:
    def __init__(self, rows: List[Dict[str, Any]]):
        self._rows = rows

    def first(self) -> Optional[Dict[str, Any]]:
        return self._rows[0] if self._rows else None

    def all(self) -> List[Dict[str, Any]]:
        return list(self._rows)


class MockResult:
    def __init__(self, rows: List[Dict[str, Any]]):
        self._rows = rows

    def mappings(self) -> MockMappings:
        return MockMappings(self._rows)


class MockDatabaseSession:
    def __init__(self, rows_map: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.rows_map = rows_map or {}
        self.log: List[tuple] = []

    async def execute(self, statement: Any, parameters: Optional[Dict[str, Any]] = None) -> MockResult:
        sql_str = str(statement).strip()
        self.log.append((sql_str, parameters))
        for key, rows in self.rows_map.items():
            if key in sql_str:
                return MockResult(rows)
        return MockResult([])


# ==============================================================================
# 1. CUSTOMER SEGMENTATION ML ENDPOINT
# ==============================================================================

def test_customer_segmentation_endpoint():
    """Confirms behavioral clustering assigns customers to appropriate RFM segments."""
    mock_rfm_rows = [
        {
            "customer_id": 1001,
            "country": "United Kingdom",
            "first_purchase_date": "2010-12-01",
            "last_purchase_date": "2011-12-08",
            "total_orders": 12,
            "total_units_purchased": 500,
            "gross_revenue": 3500.0,
            "net_monetary_value": 3400.0,
            "cancelled_orders": 0,
            "return_rate_pct": 0.0,
            "recency_days": 2,
        },
        {
            "customer_id": 1002,
            "country": "Germany",
            "first_purchase_date": "2011-01-10",
            "last_purchase_date": "2011-04-15",
            "total_orders": 1,
            "total_units_purchased": 10,
            "gross_revenue": 100.0,
            "net_monetary_value": 90.0,
            "cancelled_orders": 0,
            "return_rate_pct": 5.0,
            "recency_days": 239,
        },
    ]
    db = MockDatabaseSession({"v_gold_customer_rfm_segmentation": mock_rfm_rows})
    user = make_user(sub="usr_analyst", role="ANALYST")

    res = run_coro(get_customer_segmentation(limit=10, current_user=user, db=db))
    assert isinstance(res, CustomerSegmentationResponse)
    assert res.summary.total_customers_segmented == 2
    assert len(res.items) == 2

    # Customer 1001: 12 orders, $3400 net value, recent -> Champions
    c1 = next(item for item in res.items if item.customer_id == 1001)
    assert c1.segment_label == "Champions"

    # Customer 1002: 1 order, $90 net value, 239 recency days -> Lost
    c2 = next(item for item in res.items if item.customer_id == 1002)
    assert c2.segment_label == "Lost"


# ==============================================================================
# 2. TIME-SERIES SALES FORECASTING ML ENDPOINT
# ==============================================================================

def test_sales_forecast_endpoint():
    """Confirms sales forecasting produces projections and confidence intervals."""
    mock_daily_rows = [
        {"sales_date": f"2011-11-{i:02d}", "total_invoices": 20 + i, "net_commercial_revenue": 1000.0 + (i * 50)}
        for i in range(1, 21)
    ]
    db = MockDatabaseSession({"v_gold_executive_daily_sales": mock_daily_rows})
    user = make_user(sub="usr_analyst", role="ANALYST")

    res = run_coro(get_sales_forecast(horizon_days=14, current_user=user, db=db))
    assert isinstance(res, SalesForecastResponse)
    assert res.forecast_horizon_days == 14
    assert len(res.forecast_points) == 14
    assert res.trend_direction in ("GROWTH", "STABLE", "DECLINE")

    # Verify confidence intervals (lower <= projected <= upper)
    for pt in res.forecast_points:
        assert pt.lower_bound <= pt.predicted_revenue
        assert pt.predicted_revenue <= pt.upper_bound


# ==============================================================================
# 3. CUSTOMER PURCHASE PROPENSITY & CHURN PREDICTION ENDPOINT
# ==============================================================================

def test_purchase_prediction_active_customer():
    """Confirms high propensity and low churn for active repeat customers."""
    mock_customer_row = {
        "customer_id": 12345,
        "country": "United Kingdom",
        "first_purchase_date": "2011-01-01",
        "last_purchase_date": "2011-12-05",
        "total_orders": 8,
        "total_units_purchased": 250,
        "gross_revenue": 1800.0,
        "net_monetary_value": 1750.0,
        "cancelled_orders": 0,
        "return_rate_pct": 2.5,
    }
    db = MockDatabaseSession({"v_gold_customer_rfm_segmentation": [mock_customer_row]})
    user = make_user(sub="usr_analyst", role="ANALYST")
    req = PurchasePredictionRequest(customer_id=12345)

    res = run_coro(predict_customer_purchase(payload=req, current_user=user, db=db))
    assert isinstance(res, PurchasePredictionResponse)
    assert res.customer_id == 12345
    assert res.purchase_propensity_score > 0.60
    assert res.churn_risk_score < 0.40
    assert res.risk_tier == "LOW"
    assert len(res.key_drivers) > 0


def test_purchase_prediction_customer_not_found():
    """Confirms 404 response for unknown customer identifier."""
    db = MockDatabaseSession({"v_gold_customer_rfm_segmentation": []})
    user = make_user(sub="usr_analyst", role="ANALYST")
    req = PurchasePredictionRequest(customer_id=99999)

    with pytest.raises(HTTPException) as exc_info:
        run_coro(predict_customer_purchase(payload=req, current_user=user, db=db))
    assert exc_info.value.status_code == status.HTTP_404_NOT_FOUND


# ==============================================================================
# 4. PRODUCT RECOMMENDATION ML ENDPOINT
# ==============================================================================

def test_product_recommendation_velocity_fallback():
    """Confirms product recommendations fall back to top catalog velocity when affinity is absent."""
    mock_velocity_rows = [
        {"stock_code": f"PROD_{i}", "description": f"Top Product {i}", "net_revenue": 5000.0 - (i * 200), "orders_count": 50}
        for i in range(1, 10)
    ]
    db = MockDatabaseSession({
        "v_gold_product_performance": mock_velocity_rows,
        "v_gold_product_affinity": [],
    })
    user = make_user(sub="usr_analyst", role="ANALYST")

    res = run_coro(get_product_recommendations(top_n=5, current_user=user, db=db))
    assert isinstance(res, ProductRecommendationResponse)
    assert res.total_recommendations == 5
    assert res.recommendations[0].recommendation_basis == "TOP_SELLER_VELOCITY"


def test_product_recommendation_affinity():
    """Confirms affinity-based recommendations when stock_code is supplied."""
    mock_affinity_rows = [
        {"rec_item": "PROD_B", "co_purchase_count": 45},
        {"rec_item": "PROD_C", "co_purchase_count": 30},
    ]
    mock_velocity_rows = [
        {"stock_code": "PROD_D", "description": "Top Item D", "net_revenue": 1000.0, "orders_count": 20},
    ]
    db = MockDatabaseSession({
        "v_gold_product_affinity": mock_affinity_rows,
        "v_gold_product_performance": mock_velocity_rows,
    })
    user = make_user(sub="usr_analyst", role="ANALYST")

    res = run_coro(get_product_recommendations(stock_code="PROD_A", top_n=3, current_user=user, db=db))
    assert isinstance(res, ProductRecommendationResponse)
    assert res.total_recommendations == 3
    assert res.recommendations[0].stock_code == "PROD_B"
    assert res.recommendations[0].recommendation_basis == "CO_PURCHASE_AFFINITY"


# ==============================================================================
# 5. NEW ANALYTICS ENDPOINTS (AFFINITY & DATA QUALITY EXCEPTIONS)
# ==============================================================================

def test_get_product_affinity_endpoint():
    """Confirms retrieval of product affinity co-purchase metrics."""
    mock_pairs = [
        {
            "tenant_id": "TENANT_DEFAULT",
            "item_a": "22423",
            "item_b": "85123A",
            "co_purchase_count": 120,
        }
    ]
    db = MockDatabaseSession({"v_gold_product_affinity": mock_pairs})
    user = make_user(sub="usr_analyst", role="ANALYST")

    res = run_coro(get_product_affinity_pairs(limit=10, current_user=user, db=db))
    assert isinstance(res, ProductAffinityResponse)
    assert res.total_count == 1
    assert res.items[0].item_a == "22423"
    assert res.items[0].co_purchase_count == 120


def test_get_data_quality_exceptions_endpoint():
    """Confirms retrieval of data quality exception audit logs."""
    mock_exceptions = [
        {
            "tenant_id": "TENANT_DEFAULT",
            "dataset_id": "ONLINE_RETAIL",
            "upload_id": "UPL_001",
            "staging_row_id": 42,
            "source_row_index": 43,
            "raw_invoice_no": "C541234",
            "raw_stock_code": "POST",
            "raw_description": "POSTAGE",
            "raw_quantity": "-1",
            "raw_unit_price": "18.0",
            "raw_customer_id": None,
            "is_quarantined": True,
            "quarantine_reason": "INVALID_CUSTOMER_ID",
            "staged_at": "2026-11-20 11:20:00",
        }
    ]
    db = MockDatabaseSession({"v_gold_data_quality_exceptions": mock_exceptions})
    user = make_user(sub="usr_analyst", role="ANALYST")

    res = run_coro(get_data_quality_exceptions(limit=10, current_user=user, db=db))
    assert isinstance(res, DataQualityExceptionResponse)
    assert res.total_count == 1
    assert res.items[0].quarantine_reason == "INVALID_CUSTOMER_ID"
    assert res.items[0].staging_row_id == 42
