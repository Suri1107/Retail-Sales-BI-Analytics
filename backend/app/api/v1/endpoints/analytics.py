"""FastAPI endpoints for Multi-Tenant Gold BI Analytics Layer."""

import io
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_active_user, get_tenant_db_session
from backend.app.core.cache import analytics_cache, is_cacheable_db_session
from backend.app.core.security import TokenPayload
from backend.app.schemas.analytics import (
    CancellationChurnMetric,
    CancellationChurnResponse,
    CountryPerformanceMetric,
    CountryPerformanceResponse,
    CustomerRFMMetric,
    CustomerRFMResponse,
    DailySalesMetric,
    DailySalesResponse,
    DataQualityMetric,
    DataQualityResponse,
    MonthlySalesMetric,
    MonthlySalesResponse,
    ProductAffinityMetric,
    ProductAffinityResponse,
    ProductPerformanceMetric,
    ProductPerformanceResponse,
    DataQualityExceptionMetric,
    DataQualityExceptionResponse,
    FXRatesResponse,
    SalesOverviewResponse,
)
from backend.app.schemas.persistence import (
    GenerateReportRequest,
    GeneratedReportItem,
    GeneratedReportListResponse,
    SavedAnalyticsConfigCreate,
    SavedAnalyticsConfigItem,
    SavedAnalyticsConfigListResponse,
)
from backend.app.services.analytics_persistence_service import AnalyticsPersistenceService
from backend.app.services.export_service import (
    build_overview_csv,
    build_overview_pdf,
    build_overview_xlsx,
)
from backend.app.services.fx_service import FXRateService

router = APIRouter()


@router.get("/overview", response_model=SalesOverviewResponse, summary="Get Executive Sales Overview & KPIs")
async def get_sales_overview(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    country: Optional[str] = Query(None, description="Filter by country name"),
    stock_code: Optional[str] = Query(None, description="Filter by product stock_code"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns top-level sales, order volume, net revenue, AOV, and return rate KPIs

    computed from the active dataset version within the caller's tenant boundary.
    """
    start_date = start_date if isinstance(start_date, str) and start_date.strip() else None
    end_date = end_date if isinstance(end_date, str) and end_date.strip() else None
    country = country if isinstance(country, str) and country.strip() else None
    stock_code = stock_code if isinstance(stock_code, str) and stock_code.strip() else None
    has_filters = any([start_date, end_date, country, stock_code])
    cache_key = f"{start_date or ''}|{end_date or ''}|{country or ''}|{stock_code or ''}" or "default"
    cache_enabled = is_cacheable_db_session(db)
    if cache_enabled:
        cached = analytics_cache.get(current_user.tenant_id, "overview", cache_key)
        if cached is not None:
            return cached

    if not has_filters:
        stmt = text(
            """
            SELECT 
                tenant_id,
                total_orders,
                total_customers,
                guest_orders,
                total_units_sold,
                gross_sales,
                credit_note_refunds,
                net_sales,
                average_order_value,
                return_rate_pct
            FROM v_gold_sales_overview
            LIMIT 1;
            """
        )
        result = await db.execute(stmt)
        row = result.mappings().first()
    elif stock_code:
        stmt = text(
            """
            SELECT
                tenant_id,
                COALESCE(SUM(orders_count), 0) AS total_orders,
                0 AS total_customers,
                0 AS guest_orders,
                COALESCE(SUM(total_quantity_sold), 0) AS total_units_sold,
                COALESCE(SUM(gross_revenue), 0.00) AS gross_sales,
                COALESCE(SUM(refund_value), 0.00) AS credit_note_refunds,
                COALESCE(SUM(net_revenue), 0.00) AS net_sales,
                CASE WHEN COALESCE(SUM(orders_count), 0) > 0
                     THEN ROUND(SUM(net_revenue) / SUM(orders_count), 2)
                     ELSE 0.00 END AS average_order_value,
                CASE WHEN COALESCE(SUM(gross_revenue), 0) > 0
                     THEN ROUND(SUM(refund_value) / SUM(gross_revenue) * 100.0, 2)
                     ELSE 0.00 END AS return_rate_pct
            FROM v_gold_product_performance
            WHERE stock_code = :stock_code
            GROUP BY tenant_id
            LIMIT 1;
            """
        )
        result = await db.execute(stmt, {"stock_code": stock_code})
        row = result.mappings().first()
    elif country:
        stmt = text(
            """
            SELECT
                tenant_id,
                COALESCE(SUM(total_orders), 0) AS total_orders,
                COALESCE(SUM(total_customers), 0) AS total_customers,
                0 AS guest_orders,
                COALESCE(SUM(total_units_sold), 0) AS total_units_sold,
                COALESCE(SUM(gross_revenue), 0.00) AS gross_sales,
                COALESCE(SUM(refund_value), 0.00) AS credit_note_refunds,
                COALESCE(SUM(net_revenue), 0.00) AS net_sales,
                CASE WHEN COALESCE(SUM(total_orders), 0) > 0
                     THEN ROUND(SUM(net_revenue) / SUM(total_orders), 2)
                     ELSE 0.00 END AS average_order_value,
                CASE WHEN COALESCE(SUM(gross_revenue), 0) > 0
                     THEN ROUND(SUM(refund_value) / SUM(gross_revenue) * 100.0, 2)
                     ELSE 0.00 END AS return_rate_pct
            FROM v_gold_country_performance
            WHERE country = :country
            GROUP BY tenant_id
            LIMIT 1;
            """
        )
        result = await db.execute(stmt, {"country": country})
        row = result.mappings().first()
    else:
        clauses = ["1=1"]
        params: dict = {}
        if start_date:
            clauses.append("sales_date >= :start_date")
            params["start_date"] = start_date
        if end_date:
            clauses.append("sales_date <= :end_date")
            params["end_date"] = end_date
        stmt = text(
            f"""
            SELECT
                tenant_id,
                COALESCE(SUM(total_invoices), 0) AS total_orders,
                COALESCE(MAX(total_customers), 0) AS total_customers,
                0 AS guest_orders,
                COALESCE(SUM(total_units_sold), 0) AS total_units_sold,
                COALESCE(SUM(gross_commercial_revenue), 0.00) AS gross_sales,
                COALESCE(SUM(credit_note_refunds), 0.00) AS credit_note_refunds,
                COALESCE(SUM(net_commercial_revenue), 0.00) AS net_sales,
                CASE WHEN COALESCE(SUM(total_invoices), 0) > 0
                     THEN ROUND(SUM(net_commercial_revenue) / SUM(total_invoices), 2)
                     ELSE 0.00 END AS average_order_value,
                CASE WHEN COALESCE(SUM(gross_commercial_revenue), 0) > 0
                     THEN ROUND(SUM(credit_note_refunds) / SUM(gross_commercial_revenue) * 100.0, 2)
                     ELSE 0.00 END AS return_rate_pct
            FROM v_gold_executive_daily_sales
            WHERE {' AND '.join(clauses)}
            GROUP BY tenant_id
            LIMIT 1;
            """
        )
        result = await db.execute(stmt, params)
        row = result.mappings().first()

    if not row:
        resp = SalesOverviewResponse(
            tenant_id=current_user.tenant_id,
            total_orders=0,
            total_customers=0,
            guest_orders=0,
            total_units_sold=0,
            gross_sales=0.0,
            credit_note_refunds=0.0,
            net_sales=0.0,
            average_order_value=0.0,
            return_rate_pct=0.0,
        )
    else:
        resp = SalesOverviewResponse(
            tenant_id=row["tenant_id"],
            total_orders=int(row["total_orders"]),
            total_customers=int(row["total_customers"]),
            guest_orders=int(row["guest_orders"]),
            total_units_sold=int(row["total_units_sold"]),
            gross_sales=float(row["gross_sales"]),
            credit_note_refunds=float(row["credit_note_refunds"]),
            net_sales=float(row["net_sales"]),
            average_order_value=float(row["average_order_value"]),
            return_rate_pct=float(row["return_rate_pct"]),
        )
    if cache_enabled:
        analytics_cache.set(current_user.tenant_id, "overview", cache_key, resp)
    return resp


@router.get("/daily", response_model=DailySalesResponse, summary="Get Daily Sales Trends")
async def get_daily_sales(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns daily revenue, volume, and customer trends for the active dataset."""
    cache_enabled = is_cacheable_db_session(db)
    cache_key = f"{start_date or ''}:{end_date or ''}:{limit}:{offset}"
    if cache_enabled:
        cached = analytics_cache.get(current_user.tenant_id, "daily", cache_key)
        if cached is not None:
            return cached

    query = "SELECT * FROM v_gold_executive_daily_sales WHERE 1=1"
    params = {"limit": limit, "offset": offset}

    if start_date:
        query += " AND sales_date >= :start_date"
        params["start_date"] = start_date
    if end_date:
        query += " AND sales_date <= :end_date"
        params["end_date"] = end_date

    query += " ORDER BY sales_date DESC LIMIT :limit OFFSET :offset;"

    result = await db.execute(text(query), params)
    rows = result.mappings().all()

    items = [
        DailySalesMetric(
            tenant_id=r["tenant_id"],
            sales_date=str(r["sales_date"]),
            total_invoices=int(r["total_invoices"]),
            total_customers=int(r["total_customers"]),
            total_units_sold=int(r["total_units_sold"]),
            gross_commercial_revenue=float(r["gross_commercial_revenue"]),
            credit_note_refunds=float(r["credit_note_refunds"]),
            net_commercial_revenue=float(r["net_commercial_revenue"]),
            average_order_value=float(r["average_order_value"]),
        )
        for r in rows
    ]
    resp = DailySalesResponse(items=items, total_count=len(items))
    if cache_enabled:
        analytics_cache.set(current_user.tenant_id, "daily", cache_key, resp)
    return resp


@router.get("/monthly", response_model=MonthlySalesResponse, summary="Get Monthly Sales Trends")
async def get_monthly_sales(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns monthly aggregated revenue trends and average order values."""
    cache_enabled = is_cacheable_db_session(db)
    if cache_enabled:
        cached = analytics_cache.get(current_user.tenant_id, "monthly", "default")
        if cached is not None:
            return cached

    stmt = text(
        """
        SELECT * FROM v_gold_monthly_sales_trends
        ORDER BY sales_year ASC, sales_month ASC;
        """
    )
    result = await db.execute(stmt)
    rows = result.mappings().all()

    items = [
        MonthlySalesMetric(
            tenant_id=r["tenant_id"],
            sales_year=int(r["sales_year"]),
            sales_month=int(r["sales_month"]),
            year_month_label=r["year_month_label"],
            total_invoices=int(r["total_invoices"]),
            total_customers=int(r["total_customers"]),
            total_units_sold=int(r["total_units_sold"]),
            gross_commercial_revenue=float(r["gross_commercial_revenue"]),
            credit_note_refunds=float(r["credit_note_refunds"]),
            net_commercial_revenue=float(r["net_commercial_revenue"]),
            average_order_value=float(r["average_order_value"]),
        )
        for r in rows
    ]
    resp = MonthlySalesResponse(items=items, total_count=len(items))
    if cache_enabled:
        analytics_cache.set(current_user.tenant_id, "monthly", "default", resp)
    return resp


@router.get("/products", response_model=ProductPerformanceResponse, summary="Get Product Sales & Velocity")
async def get_product_performance(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    sort_by: Literal["gross_revenue", "net_revenue", "total_quantity_sold", "orders_count"] = Query(
        "gross_revenue", description="Field to sort products by"
    ),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns product-level performance, quantities sold, revenue, and ASP."""
    cache_enabled = is_cacheable_db_session(db)
    cache_key = f"{sort_by}:{limit}:{offset}"
    if cache_enabled:
        cached = analytics_cache.get(current_user.tenant_id, "products", cache_key)
        if cached is not None:
            return cached

    allowed_sorts = {
        "gross_revenue": "gross_revenue DESC",
        "net_revenue": "net_revenue DESC",
        "total_quantity_sold": "total_quantity_sold DESC",
        "orders_count": "orders_count DESC",
    }
    order_clause = allowed_sorts.get(sort_by, "gross_revenue DESC")

    stmt = text(
        f"""
        SELECT * FROM v_gold_product_performance
        ORDER BY {order_clause}
        LIMIT :limit OFFSET :offset;
        """
    )
    result = await db.execute(stmt, {"limit": limit, "offset": offset})
    rows = result.mappings().all()

    items = [
        ProductPerformanceMetric(
            tenant_id=r["tenant_id"],
            stock_code=r["stock_code"],
            description=r["description"],
            total_quantity_sold=int(r["total_quantity_sold"]),
            gross_revenue=float(r["gross_revenue"]),
            total_quantity_refunded=int(r["total_quantity_refunded"]),
            refund_value=float(r["refund_value"]),
            net_revenue=float(r["net_revenue"]),
            orders_count=int(r["orders_count"]),
            average_selling_price=float(r["average_selling_price"]),
        )
        for r in rows
    ]
    resp = ProductPerformanceResponse(items=items, total_count=len(items))
    if cache_enabled:
        analytics_cache.set(current_user.tenant_id, "products", cache_key, resp)
    return resp


@router.get("/customers", response_model=CustomerRFMResponse, summary="Get Customer RFM Analytics")
async def get_customer_rfm(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    repeat_only: bool = Query(False, description="Filter for repeat customers only"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns customer RFM metrics, monetary spend, and return percentages."""
    cache_enabled = is_cacheable_db_session(db)
    cache_key = f"{repeat_only}:{limit}:{offset}"
    if cache_enabled:
        cached = analytics_cache.get(current_user.tenant_id, "customers", cache_key)
        if cached is not None:
            return cached

    query = "SELECT * FROM v_gold_customer_rfm_segmentation WHERE 1=1"
    params = {"limit": limit, "offset": offset}

    if repeat_only:
        query += " AND is_repeat_customer = TRUE"

    query += " ORDER BY net_monetary_value DESC LIMIT :limit OFFSET :offset;"

    result = await db.execute(text(query), params)
    rows = result.mappings().all()

    items = [
        CustomerRFMMetric(
            tenant_id=r["tenant_id"],
            customer_id=r["customer_id"],
            first_purchase_date=str(r["first_purchase_date"]) if r["first_purchase_date"] else None,
            last_purchase_date=str(r["last_purchase_date"]) if r["last_purchase_date"] else None,
            total_orders=int(r["total_orders"]),
            is_repeat_customer=bool(r["is_repeat_customer"]),
            total_units_purchased=int(r["total_units_purchased"]),
            total_monetary_value=float(r["total_monetary_value"]),
            total_refunds=float(r["total_refunds"]),
            net_monetary_value=float(r["net_monetary_value"]),
            return_rate_pct=float(r["return_rate_pct"]),
        )
        for r in rows
    ]
    resp = CustomerRFMResponse(items=items, total_count=len(items))
    if cache_enabled:
        analytics_cache.set(current_user.tenant_id, "customers", cache_key, resp)
    return resp


@router.get("/countries", response_model=CountryPerformanceResponse, summary="Get Geographical Performance")
async def get_country_performance(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns country-wise sales volume, order counts, and net revenue."""
    cache_enabled = is_cacheable_db_session(db)
    if cache_enabled:
        cached = analytics_cache.get(current_user.tenant_id, "countries", "default")
        if cached is not None:
            return cached

    stmt = text(
        """
        SELECT * FROM v_gold_country_performance
        ORDER BY gross_revenue DESC;
        """
    )
    result = await db.execute(stmt)
    rows = result.mappings().all()

    items = [
        CountryPerformanceMetric(
            tenant_id=r["tenant_id"],
            country=r["country"],
            total_orders=int(r["total_orders"]),
            total_customers=int(r["total_customers"]),
            total_units_sold=int(r["total_units_sold"]),
            gross_revenue=float(r["gross_revenue"]),
            refund_value=float(r["refund_value"]),
            net_revenue=float(r["net_revenue"]),
            average_order_value=float(r["average_order_value"]),
        )
        for r in rows
    ]
    resp = CountryPerformanceResponse(items=items, total_count=len(items))
    if cache_enabled:
        analytics_cache.set(current_user.tenant_id, "countries", "default", resp)
    return resp


@router.get("/cancellations", response_model=CancellationChurnResponse, summary="Get Cancellation & Churn Analysis")
async def get_cancellations_analysis(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns credit note returns, cancellations, and segregated accounting adjustments."""
    cache_enabled = is_cacheable_db_session(db)
    async def _compute() -> CancellationChurnResponse:
        rows = []
        used_fallback = False
        try:
            stmt = text(
                """
                SELECT /*+ MAX_EXECUTION_TIME(1000) */ * FROM v_gold_cancellation_and_churn_analysis
                ORDER BY return_year DESC, return_month DESC;
                """
            )
            result = await db.execute(stmt)
            rows = result.mappings().all()
        except Exception:
            await db.rollback()
            await db.execute(text("CALL sp_set_app_tenant_context(:tid)"), {"tid": current_user.tenant_id})
            used_fallback = True
            fallback_stmt = text(
                """
                SELECT
                    tenant_id,
                    sales_year,
                    sales_month,
                    total_invoices,
                    gross_commercial_revenue,
                    credit_note_refunds
                FROM v_gold_monthly_sales_trends
                ORDER BY sales_year DESC, sales_month DESC;
                """
            )
            fres = await db.execute(fallback_stmt)
            rows = fres.mappings().all()

        if used_fallback:
            items = []
            for r in rows:
                gross_val = float(r["gross_commercial_revenue"] or 0.0)
                refund_val = float(r["credit_note_refunds"] or 0.0)
                rate = round((abs(refund_val) / gross_val) * 100.0, 2) if gross_val > 0 else 0.0
                items.append(
                    CancellationChurnMetric(
                        tenant_id=r["tenant_id"],
                        customer_id=0,
                        return_year=int(r["sales_year"]),
                        return_month=int(r["sales_month"]),
                        return_value=refund_val,
                        return_invoice_count=None,
                        sale_value=gross_val,
                        sale_invoice_count=int(r["total_invoices"] or 0),
                        return_rate_pct=rate,
                        adjustment_type_note="Monthly Summary Fallback (v_gold_monthly_sales_trends)",
                    )
                )
            return CancellationChurnResponse(items=items, total_count=len(items))

        items = [
            CancellationChurnMetric(
                tenant_id=r["tenant_id"],
                customer_id=r["customer_id"],
                return_year=int(r["return_year"]),
                return_month=int(r["return_month"]),
                return_value=float(r["return_value"]),
                return_invoice_count=int(r["return_invoice_count"]) if r["return_invoice_count"] is not None else None,
                sale_value=float(r["sale_value"]) if r["sale_value"] is not None else None,
                sale_invoice_count=int(r["sale_invoice_count"]) if r["sale_invoice_count"] is not None else None,
                return_rate_pct=float(r["return_rate_pct"]) if r["return_rate_pct"] is not None else None,
                adjustment_type_note=r["adjustment_type_note"],
            )
            for r in rows
        ]
        return CancellationChurnResponse(items=items, total_count=len(items))

    if cache_enabled:
        return await analytics_cache.get_or_compute(current_user.tenant_id, "cancellations", "default", _compute)
    return await _compute()


@router.get("/data-quality", response_model=DataQualityResponse, summary="Get Data Quality Audit Metrics")
async def get_data_quality_metrics(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns staging data quality statistics, quarantine counts, and validation checks."""
    cache_enabled = is_cacheable_db_session(db)

    async def _compute() -> DataQualityResponse:
        rows = []
        try:
            stmt = text("SELECT /*+ MAX_EXECUTION_TIME(1000) */ * FROM v_gold_data_quality_metrics;")
            result = await db.execute(stmt)
            rows = result.mappings().all()
        except Exception:
            await db.rollback()
            await db.execute(text("CALL sp_set_app_tenant_context(:tid)"), {"tid": current_user.tenant_id})
            fallback_stmt = text(
                """
                SELECT m.tenant_id, m.dataset_id, m.upload_id,
                       m.staged_record_count AS total_staged_records,
                       m.quarantine_record_count AS quarantined_records_count,
                       0 AS missing_customer_id_count,
                       0 AS missing_description_count,
                       0 AS zero_unit_price_count,
                       0 AS negative_quantity_count
                FROM tenant_dataset_active_version av
                JOIN tenant_dataset_prepared_manifest m
                  ON m.tenant_id = av.tenant_id
                 AND m.dataset_id = av.dataset_id
                 AND m.upload_id = av.active_upload_id
                 AND m.fencing_token = av.active_fencing_token
                WHERE av.tenant_id = :tid;
                """
            )
            fres = await db.execute(fallback_stmt, {"tid": current_user.tenant_id})
            rows = fres.mappings().all()

        items = [
            DataQualityMetric(
                tenant_id=r["tenant_id"],
                dataset_id=r["dataset_id"],
                upload_id=r["upload_id"],
                total_staged_records=int(r["total_staged_records"]),
                quarantined_records_count=int(r["quarantined_records_count"]),
                missing_customer_id_count=int(r["missing_customer_id_count"]),
                missing_description_count=int(r["missing_description_count"]),
                zero_unit_price_count=int(r["zero_unit_price_count"]),
                negative_quantity_count=int(r["negative_quantity_count"]),
            )
            for r in rows
        ]
        return DataQualityResponse(items=items, total_count=len(items))

    if cache_enabled:
        return await analytics_cache.get_or_compute(current_user.tenant_id, "data_quality", "default", _compute)
    return await _compute()


@router.get("/affinity", response_model=ProductAffinityResponse, summary="Get Product Affinity Pairs")
async def get_product_affinity_pairs(
    limit: int = Query(default=20, ge=1, le=100, description="Max affinity pairs to return"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns paginated top market basket co-purchase affinity pairs."""
    # Fast-path guard: never scan or serve partial affinity rows while background job is not COMPLETED
    try:
        status_res = await db.execute(
            text(
                "SELECT js.status FROM tenant_dataset_active_version av "
                "LEFT JOIN gold_agg_affinity_job_status js "
                "  ON js.tenant_id = av.tenant_id AND js.dataset_id = av.dataset_id "
                " AND js.upload_id = av.active_upload_id AND js.fencing_token = av.active_fencing_token "
                "WHERE av.tenant_id = :tenant_id LIMIT 1;"
            ),
            {"tenant_id": current_user.tenant_id},
        )
        job_row = status_res.first()
        if job_row is not None and job_row[0] is not None and job_row[0] != "COMPLETED":
            return ProductAffinityResponse(items=[], total_count=0)
    except Exception:
        pass

    stmt = text(
        """
        SELECT /*+ MAX_EXECUTION_TIME(15000) */
            tenant_id, item_a, item_b, co_purchase_count
        FROM v_gold_product_affinity
        ORDER BY co_purchase_count DESC
        LIMIT :limit OFFSET :offset;
        """
    )
    try:
        result = await db.execute(stmt, {"limit": limit, "offset": offset})
        rows = result.mappings().all()
    except Exception as exc:
        # Roll back aborted query and restore tenant session context for safe pool hygiene
        try:
            await db.rollback()
            await db.execute(
                text("CALL sp_set_app_tenant_context(:tenant_id)"),
                {"tenant_id": current_user.tenant_id},
            )
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=(
                "Product affinity query exceeded the 15s safety execution limit on the "
                "unoptimized baseline view v_gold_product_affinity."
            ),
        ) from exc

    items = [
        ProductAffinityMetric(
            tenant_id=r["tenant_id"],
            item_a=r["item_a"],
            item_b=r["item_b"],
            co_purchase_count=int(r["co_purchase_count"]),
        )
        for r in rows
    ]
    return ProductAffinityResponse(items=items, total_count=len(items))


@router.get("/exceptions", response_model=DataQualityExceptionResponse, summary="Get Quarantined Exception Records")
async def get_data_quality_exceptions(
    limit: int = Query(default=50, ge=1, le=500, description="Max exception rows to return"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns detailed quarantined audit records for data quality exceptions."""
    cache_enabled = is_cacheable_db_session(db)

    async def _compute() -> DataQualityExceptionResponse:
        rows = []
        try:
            stmt = text(
                """
                SELECT /*+ MAX_EXECUTION_TIME(1200) */
                    tenant_id, dataset_id, upload_id, staging_row_id, source_row_index,
                    raw_invoice_no, raw_stock_code, raw_description, raw_quantity,
                    raw_unit_price, raw_customer_id, is_quarantined, quarantine_reason, staged_at
                FROM v_gold_data_quality_exceptions
                ORDER BY staging_row_id ASC
                LIMIT :limit;
                """
            )
            result = await db.execute(stmt, {"limit": limit})
            rows = result.mappings().all()
        except Exception:
            await db.rollback()
            await db.execute(text("CALL sp_set_app_tenant_context(:tid)"), {"tid": current_user.tenant_id})
            rows = []

        items = [
            DataQualityExceptionMetric(
                tenant_id=r["tenant_id"],
                dataset_id=r["dataset_id"],
                upload_id=r["upload_id"],
                staging_row_id=int(r["staging_row_id"]),
                source_row_index=int(r["source_row_index"]),
                raw_invoice_no=r["raw_invoice_no"],
                raw_stock_code=r["raw_stock_code"],
                raw_description=r["raw_description"],
                raw_quantity=r["raw_quantity"],
                raw_unit_price=r["raw_unit_price"],
                raw_customer_id=r["raw_customer_id"],
                is_quarantined=bool(r["is_quarantined"]),
                quarantine_reason=r["quarantine_reason"],
                staged_at=str(r["staged_at"]),
            )
            for r in rows
        ]
        return DataQualityExceptionResponse(items=items, total_count=len(items))

    if cache_enabled:
        return await analytics_cache.get_or_compute(current_user.tenant_id, "exceptions", str(limit), _compute)
    return await _compute()


# ==============================================================================
# Milestone 11 Persistence Endpoints: Saved Configs & Generated Report Snapshots
# ==============================================================================
@router.get("/configs", response_model=SavedAnalyticsConfigListResponse, summary="List Saved Analytics Configurations")
async def list_saved_analytics_configs(
    section_tab: Optional[str] = Query(default=None),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    return await AnalyticsPersistenceService.list_saved_configs(
        db, current_user.tenant_id, current_user.sub, section_tab
    )


@router.post("/configs", response_model=SavedAnalyticsConfigItem, status_code=status.HTTP_201_CREATED, summary="Save Analytics Configuration")
async def save_analytics_config(
    payload: SavedAnalyticsConfigCreate,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    return await AnalyticsPersistenceService.save_config(
        db, current_user.tenant_id, current_user.sub, current_user.role, payload
    )


@router.delete("/configs/{config_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete Saved Analytics Configuration")
async def delete_analytics_config(
    config_id: int,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    await AnalyticsPersistenceService.delete_config(
        db, current_user.tenant_id, current_user.sub, current_user.role, config_id
    )


@router.post("/reports/generate", response_model=GeneratedReportItem, status_code=status.HTTP_201_CREATED, summary="Generate and Persist Report Snapshot")
async def generate_persisted_report(
    payload: GenerateReportRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    return await AnalyticsPersistenceService.generate_and_persist_report(
        db, current_user.tenant_id, current_user.sub, current_user.role, payload
    )


@router.get("/reports", response_model=GeneratedReportListResponse, summary="List Generated Report History")
async def list_persisted_reports(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    return await AnalyticsPersistenceService.list_reports(db, current_user.tenant_id, limit)


@router.get("/reports/{report_id}/download", summary="Download Persisted Report CSV")
async def download_persisted_report(
    report_id: str,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    file_path, download_name = await AnalyticsPersistenceService.resolve_report_file(
        db, current_user.tenant_id, report_id
    )
    return FileResponse(path=file_path, filename=download_name, media_type="text/csv")


@router.get("/fx-rates", response_model=FXRatesResponse, summary="Get Live / Cached FX Exchange Rates (Base: GBP)")
async def get_fx_exchange_rates(
    force_refresh: bool = Query(default=False, description="Bypass TTL cache and fetch fresh live FX quotes"),
):
    """Returns presentation-layer FX conversion rates relative to GBP (1.0)."""
    payload = await FXRateService.get_rates(force_refresh=force_refresh)
    return FXRatesResponse(**payload)


@router.get("/export", summary="Export Filtered Executive Analytics (CSV, XLSX, PDF)")
async def export_executive_analytics(
    format: Literal["csv", "xlsx", "pdf"] = Query(default="csv"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    country: Optional[str] = Query(default=None),
    stock_code: Optional[str] = Query(default=None),
    currency_code: str = Query(default="GBP", max_length=10),
    exchange_rate: float = Query(default=1.0, gt=0.0),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Exports tenant-scoped, filtered Gold analytics as CSV, XLSX, or PDF."""
    ov = await get_sales_overview(
        start_date=start_date,
        end_date=end_date,
        country=country,
        stock_code=stock_code,
        current_user=current_user,
        db=db,
    )
    daily_resp = await get_daily_sales(
        start_date=start_date,
        end_date=end_date,
        limit=365,
        offset=0,
        current_user=current_user,
        db=db,
    )
    prod_resp = await get_product_performance(
        limit=25,
        offset=0,
        sort_by="net_revenue",
        current_user=current_user,
        db=db,
    )
    ctry_resp = await get_country_performance(
        current_user=current_user,
        db=db,
    )

    prod_items = [p.model_dump() for p in prod_resp.items if not stock_code or p.stock_code == stock_code]
    ctry_items = [c.model_dump() for c in ctry_resp.items if not country or c.country == country]
    daily_items = [d.model_dump() for d in daily_resp.items]
    ov_dict = ov.model_dump()
    filters = {
        "start_date": start_date or "",
        "end_date": end_date or "",
        "country": country or "",
        "stock_code": stock_code or "",
    }

    if format == "xlsx":
        payload_bytes = build_overview_xlsx(
            ov_dict, daily_items, prod_items, ctry_items, currency_code, exchange_rate, filters
        )
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ext = "xlsx"
    elif format == "pdf":
        payload_bytes = build_overview_pdf(
            ov_dict, daily_items, prod_items, ctry_items, currency_code, exchange_rate, filters
        )
        media_type = "application/pdf"
        ext = "pdf"
    else:
        payload_bytes = build_overview_csv(
            ov_dict, daily_items, prod_items, ctry_items, currency_code, exchange_rate, filters
        )
        media_type = "text/csv; charset=utf-8"
        ext = "csv"

    filename = f"retail_bi_executive_{current_user.tenant_id.lower()}.{ext}"
    try:
        from backend.app.services.admin_ops_service import record_user_action

        action_map = {"csv": "EXPORT_CSV", "xlsx": "EXPORT_XLSX", "pdf": "EXPORT_PDF"}
        await record_user_action(
            db,
            user_id=current_user.sub,
            tenant_id=current_user.tenant_id,
            action_type=action_map.get(format, "EXPORT_CSV"),
            target_ref=filename,
            meta_json={"currency": currency_code, "filters": filters},
        )
        await db.commit()
    except Exception:
        try:
            await db.rollback()
        except Exception:
            pass
    return StreamingResponse(
        io.BytesIO(payload_bytes),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

