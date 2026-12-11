"""Pydantic schemas for Gold Layer BI Analytics endpoints."""

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class SalesOverviewResponse(BaseModel):
    """Executive KPI summary of tenant sales, orders, returns, and customers."""
    tenant_id: str
    total_orders: int = Field(default=0, description="Total distinct commercial orders (invoices)")
    total_customers: int = Field(default=0, description="Total distinct registered customers")
    guest_orders: int = Field(default=0, description="Total commercial orders from guest checkouts")
    total_units_sold: int = Field(default=0, description="Total quantity of items sold in commercial sales")
    gross_sales: float = Field(default=0.0, description="Gross commercial sales revenue")
    credit_note_refunds: float = Field(default=0.0, description="Total value of credit note refunds")
    net_sales: float = Field(default=0.0, description="Net sales revenue (Gross Sales - Refunds)")
    average_order_value: float = Field(default=0.0, description="Average order value (AOV)")
    return_rate_pct: float = Field(default=0.0, description="Customer refund rate as a percentage of gross sales")


class DailySalesMetric(BaseModel):
    """Daily revenue, order volume, and refund metrics."""
    tenant_id: str
    sales_date: str
    total_invoices: int
    total_customers: int
    total_units_sold: int
    gross_commercial_revenue: float
    credit_note_refunds: float
    net_commercial_revenue: float
    average_order_value: float


class DailySalesResponse(BaseModel):
    items: List[DailySalesMetric]
    total_count: int


class MonthlySalesMetric(BaseModel):
    """Monthly aggregated sales trends, revenue, and customer activity."""
    tenant_id: str
    sales_year: int
    sales_month: int
    year_month_label: str
    total_invoices: int
    total_customers: int
    total_units_sold: int
    gross_commercial_revenue: float
    credit_note_refunds: float
    net_commercial_revenue: float
    average_order_value: float


class MonthlySalesResponse(BaseModel):
    items: List[MonthlySalesMetric]
    total_count: int


class ProductPerformanceMetric(BaseModel):
    """Product-level sales velocity, revenue, refund rates, and ASP."""
    tenant_id: str
    stock_code: str
    description: Optional[str] = None
    total_quantity_sold: int
    gross_revenue: float
    total_quantity_refunded: int
    refund_value: float
    net_revenue: float
    orders_count: int
    average_selling_price: float


class ProductPerformanceResponse(BaseModel):
    items: List[ProductPerformanceMetric]
    total_count: int


class CustomerRFMMetric(BaseModel):
    """Customer-level RFM metrics, monetary spend, and return behavior."""
    tenant_id: str
    customer_id: Optional[int] = None
    first_purchase_date: Optional[str] = None
    last_purchase_date: Optional[str] = None
    total_orders: int
    is_repeat_customer: bool
    total_units_purchased: int
    total_monetary_value: float
    total_refunds: float
    net_monetary_value: float
    return_rate_pct: float


class CustomerRFMResponse(BaseModel):
    items: List[CustomerRFMMetric]
    total_count: int


class CountryPerformanceMetric(BaseModel):
    """Geographical distribution of revenue, orders, and customer volume."""
    tenant_id: str
    country: str
    total_orders: int
    total_customers: int
    total_units_sold: int
    gross_revenue: float
    refund_value: float
    net_revenue: float
    average_order_value: float


class CountryPerformanceResponse(BaseModel):
    items: List[CountryPerformanceMetric]
    total_count: int


class CancellationChurnMetric(BaseModel):
    """Credit note returns, order cancellations, and segregated accounting adjustments."""
    tenant_id: str
    customer_id: Optional[int] = None
    return_year: int
    return_month: int
    return_value: float
    return_invoice_count: Optional[int] = None
    sale_value: Optional[float] = None
    sale_invoice_count: Optional[int] = None
    return_rate_pct: Optional[float] = None
    adjustment_type_note: str


class CancellationChurnResponse(BaseModel):
    items: List[CancellationChurnMetric]
    total_count: int


class DataQualityMetric(BaseModel):
    """Data quality audit summary covering quarantine counts and validation flags."""
    tenant_id: str
    dataset_id: str
    upload_id: str
    total_staged_records: int
    quarantined_records_count: int
    missing_customer_id_count: int
    missing_description_count: int
    zero_unit_price_count: int
    negative_quantity_count: int


class DataQualityResponse(BaseModel):
    items: List[DataQualityMetric]
    total_count: int


class ProductAffinityMetric(BaseModel):
    """Basket analysis affinity pair showing co-purchased items."""
    tenant_id: str
    item_a: str
    item_b: str
    co_purchase_count: int


class ProductAffinityResponse(BaseModel):
    items: List[ProductAffinityMetric]
    total_count: int


class DataQualityExceptionMetric(BaseModel):
    """Detailed audit exception row for quarantined records."""
    tenant_id: str
    dataset_id: str
    upload_id: str
    staging_row_id: int
    source_row_index: int
    raw_invoice_no: Optional[str] = None
    raw_stock_code: Optional[str] = None
    raw_description: Optional[str] = None
    raw_quantity: Optional[str] = None
    raw_unit_price: Optional[str] = None
    raw_customer_id: Optional[str] = None
    is_quarantined: bool
    quarantine_reason: Optional[str] = None
    staged_at: str


class DataQualityExceptionResponse(BaseModel):
    items: List[DataQualityExceptionMetric]
    total_count: int


class FXRatesResponse(BaseModel):
    """Cached live foreign exchange rates anchored on canonical GBP base currency."""
    base_currency: str = "GBP"
    rates: Dict[str, float]
    is_live: bool
    source: str
    fetched_at: str
    provider_updated_at: str
    cache_ttl_seconds: int

