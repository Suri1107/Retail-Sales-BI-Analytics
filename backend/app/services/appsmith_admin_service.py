"""Read-only Platform Owner Administration Service for Private Appsmith Integration."""

from __future__ import annotations

import csv
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import openpyxl
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.cache import analytics_cache
from backend.app.core.config import settings
from backend.app.core.database import async_session_factory, engine
from backend.app.core.metrics import runtime_metrics
from backend.app.schemas.appsmith_admin import (
    AdminActivityPageResponse,
    AdminAnalyticsSnapshotResponse,
    AdminDatasetPreviewResponse,
    AdminLoginHistoryPageResponse,
    AdminMLAndAIPageResponse,
    AdminOverviewResponse,
    AdminReportsPageResponse,
    AdminSystemHealthResponse,
    AdminUploadItem,
    AdminUploadsPageResponse,
    AdminUserItem,
    AdminUsersPageResponse,
    DatabaseHealthSummary,
    PlatformStatsSummary,
    StorageAreaStats,
)
from backend.app.services.audit_service import parse_json_field, record_activity

_SENSITIVE_KEY_FRAGMENTS = ("password", "secret", "token", "api_key", "authorization", "jwt", "credential")


def _sanitize_details(data: Any) -> Any:
    """Recursively redact sensitive keys before returning audit/config payloads."""
    if isinstance(data, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in data.items():
            low = str(k).lower()
            if any(frag in low for frag in _SENSITIVE_KEY_FRAGMENTS):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = _sanitize_details(v)
        return cleaned
    if isinstance(data, list):
        return [_sanitize_details(item) for item in data]
    return data


def _compute_storage_stats() -> List[StorageAreaStats]:
    areas = [
        ("uploads", settings.UPLOAD_ARCHIVE_DIR),
        ("reports", settings.REPORT_ARCHIVE_DIR),
        ("models", settings.MODEL_ARTIFACT_DIR),
    ]
    results: List[StorageAreaStats] = []
    for area_name, base_path in areas:
        count = 0
        total_bytes = 0
        if base_path.exists():
            for p in base_path.rglob("*"):
                if p.is_file():
                    count += 1
                    try:
                        total_bytes += p.stat().st_size
                    except OSError:
                        pass
        results.append(
            StorageAreaStats(
                area=area_name,
                file_count=count,
                total_bytes=total_bytes,
                total_mb=round(total_bytes / (1024 * 1024), 3),
            )
        )
    return results


def _resolve_archive_path(storage_relative_path: Optional[str]) -> Optional[Path]:
    if not storage_relative_path:
        return None
    base_dir = settings.UPLOAD_ARCHIVE_DIR.resolve()
    target = (base_dir / storage_relative_path).resolve()
    if base_dir not in target.parents or not target.exists() or not target.is_file():
        return None
    return target


def _inspect_file_columns_and_preview(
    file_path: Optional[Path],
    max_rows: int = 25,
) -> tuple[Optional[int], List[str], List[Dict[str, Any]]]:
    if file_path is None:
        return None, [], []
    ext = file_path.suffix.lower()
    columns: List[str] = []
    rows_out: List[Dict[str, Any]] = []
    try:
        if ext == ".csv":
            with file_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                reader = csv.reader(fh)
                header = next(reader, None)
                if header:
                    columns = [str(h).strip() or f"col_{i+1}" for i, h in enumerate(header)]
                    for idx, raw_row in enumerate(reader):
                        if idx >= max_rows:
                            break
                        rows_out.append(
                            {
                                columns[i]: (raw_row[i] if i < len(raw_row) else None)
                                for i in range(len(columns))
                            }
                        )
        elif ext in (".xlsx", ".xls"):
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            sheet = wb.active
            iterator = sheet.iter_rows(values_only=True)
            header = next(iterator, None)
            if header:
                columns = [str(h).strip() if h is not None else f"col_{i+1}" for i, h in enumerate(header)]
                for idx, raw_row in enumerate(iterator):
                    if idx >= max_rows:
                        break
                    rows_out.append(
                        {
                            columns[i]: (
                                str(raw_row[i]) if i < len(raw_row) and raw_row[i] is not None else None
                            )
                            for i in range(len(columns))
                        }
                    )
            wb.close()
    except Exception:
        return None, [], []
    return (len(columns) if columns else None), columns, rows_out


class AppsmithAdminService:
    @staticmethod
    async def get_overview(db: AsyncSession) -> AdminOverviewResponse:
        now_iso = datetime.now(timezone.utc).isoformat()
        counts_res = await db.execute(
            text(
                """
                SELECT
                    (SELECT COUNT(*) FROM app_tenants) AS total_tenants,
                    (SELECT COUNT(*) FROM app_tenants WHERE is_active = TRUE) AS active_tenants,
                    (SELECT COUNT(*) FROM app_tenants WHERE tenant_id LIKE 'WS\\_%') AS private_workspaces,
                    (SELECT COUNT(*) FROM app_users) AS total_users,
                    (SELECT COUNT(*) FROM app_users WHERE is_active = TRUE) AS active_users,
                    (SELECT COUNT(*) FROM app_user_login_history) AS total_logins,
                    (SELECT COUNT(*) FROM app_user_login_history WHERE login_status <> 'SUCCESS') AS failed_logins,
                    (SELECT COUNT(*) FROM app_user_activity_logs) AS total_activity_logs,
                    (SELECT COUNT(*) FROM tenant_dataset_upload_registry) AS total_uploads,
                    (SELECT COUNT(*) FROM tenant_dataset_active_version) AS active_uploads,
                    (SELECT COALESCE(SUM(quarantine_record_count), 0) FROM tenant_dataset_prepared_manifest) AS quarantined_rows_total,
                    (SELECT COUNT(*) FROM analytics_generated_reports) AS total_reports,
                    (SELECT COUNT(*) FROM ml_model_registry) AS total_ml_models,
                    (SELECT COUNT(*) FROM ml_model_registry WHERE is_active = TRUE) AS active_ml_models,
                    (SELECT COUNT(*) FROM ml_prediction_history) AS total_ml_predictions,
                    (SELECT COUNT(*) FROM app_user_activity_logs WHERE action_type LIKE 'AGENT%') AS total_ai_events;
                """
            )
        )
        c = counts_res.mappings().first() or {}

        role_rows = (
            await db.execute(text("SELECT user_role, COUNT(*) AS cnt FROM app_users GROUP BY user_role;"))
        ).mappings().all()
        role_breakdown = {str(r["user_role"]): int(r["cnt"]) for r in role_rows}

        upload_rows = (
            await db.execute(
                text("SELECT COALESCE(status, 'UNKNOWN') AS st, COUNT(*) AS cnt FROM tenant_dataset_prepared_manifest GROUP BY st;")
            )
        ).mappings().all()
        upload_status_breakdown = {str(r["st"]): int(r["cnt"]) for r in upload_rows}

        reg_days = (
            await db.execute(
                text(
                    """
                    SELECT DATE(created_at) AS d, COUNT(*) AS cnt
                    FROM app_users
                    GROUP BY DATE(created_at)
                    ORDER BY d DESC
                    LIMIT 14;
                    """
                )
            )
        ).mappings().all()
        up_days = (
            await db.execute(
                text(
                    """
                    SELECT DATE(created_at) AS d, COUNT(*) AS cnt
                    FROM tenant_dataset_upload_registry
                    GROUP BY DATE(created_at)
                    ORDER BY d DESC
                    LIMIT 14;
                    """
                )
            )
        ).mappings().all()
        login_days = (
            await db.execute(
                text(
                    """
                    SELECT DATE(logged_at) AS d, COUNT(*) AS cnt
                    FROM app_user_login_history
                    GROUP BY DATE(logged_at)
                    ORDER BY d DESC
                    LIMIT 14;
                    """
                )
            )
        ).mappings().all()

        growth_map: Dict[str, Dict[str, Any]] = {}
        for key, rows_list in (("users", reg_days), ("uploads", up_days), ("logins", login_days)):
            for r in rows_list:
                day_str = str(r["d"])
                bucket = growth_map.setdefault(day_str, {"date": day_str, "users": 0, "uploads": 0, "logins": 0})
                bucket[key] = int(r["cnt"] or 0)
        growth_series = [growth_map[k] for k in sorted(growth_map.keys())[-14:]]

        pool = engine.pool
        db_health = DatabaseHealthSummary(
            status="connected",
            database_name=settings.MYSQL_DATABASE,
            pool_size=pool.size(),
            checked_in=pool.checkedin(),
            checked_out=pool.checkedout(),
            overflow=pool.overflow(),
        )

        return AdminOverviewResponse(
            refreshed_at=now_iso,
            stats=PlatformStatsSummary(
                total_tenants=int(c.get("total_tenants") or 0),
                active_tenants=int(c.get("active_tenants") or 0),
                private_workspaces=int(c.get("private_workspaces") or 0),
                total_users=int(c.get("total_users") or 0),
                active_users=int(c.get("active_users") or 0),
                total_logins=int(c.get("total_logins") or 0),
                failed_logins=int(c.get("failed_logins") or 0),
                total_activity_logs=int(c.get("total_activity_logs") or 0),
                total_uploads=int(c.get("total_uploads") or 0),
                active_uploads=int(c.get("active_uploads") or 0),
                quarantined_rows_total=int(c.get("quarantined_rows_total") or 0),
                total_reports=int(c.get("total_reports") or 0),
                total_ml_models=int(c.get("total_ml_models") or 0),
                active_ml_models=int(c.get("active_ml_models") or 0),
                total_ml_predictions=int(c.get("total_ml_predictions") or 0),
                total_ai_events=int(c.get("total_ai_events") or 0),
            ),
            database=db_health,
            storage=_compute_storage_stats(),
            role_breakdown=role_breakdown,
            upload_status_breakdown=upload_status_breakdown,
            growth_series=growth_series,
        )

    @staticmethod
    async def list_users(
        db: AsyncSession,
        q: Optional[str],
        role: Optional[str],
        tenant_id: Optional[str],
        is_active: Optional[bool],
        page: int,
        page_size: int,
    ) -> AdminUsersPageResponse:
        where_clauses = ["1=1"]
        params: Dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
        if q:
            where_clauses.append("(LOWER(u.email) LIKE :q OR LOWER(u.full_name) LIKE :q OR LOWER(u.user_id) LIKE :q)")
            params["q"] = f"%{q.strip().lower()}%"
        if role:
            where_clauses.append("u.user_role = :role")
            params["role"] = role.strip().upper()
        if tenant_id:
            where_clauses.append("u.tenant_id = :tenant_id")
            params["tenant_id"] = tenant_id.strip()
        if is_active is not None:
            where_clauses.append("u.is_active = :is_active")
            params["is_active"] = bool(is_active)

        where_sql = " AND ".join(where_clauses)
        total = int(
            (await db.execute(text(f"SELECT COUNT(*) FROM app_users u WHERE {where_sql};"), params)).scalar_one()
        )
        rows = (
            await db.execute(
                text(
                    f"""
                    SELECT u.user_id, u.tenant_id, t.tenant_name, u.email, u.full_name,
                           u.user_role, u.is_active, u.created_at, u.last_login_at
                    FROM app_users u
                    LEFT JOIN app_tenants t ON t.tenant_id = u.tenant_id
                    WHERE {where_sql}
                    ORDER BY u.created_at DESC
                    LIMIT :limit OFFSET :offset;
                    """
                ),
                params,
            )
        ).mappings().all()

        items = [
            AdminUserItem(
                user_id=r["user_id"],
                tenant_id=r["tenant_id"],
                tenant_name=r["tenant_name"],
                email=r["email"],
                full_name=r["full_name"],
                user_role=str(r["user_role"]),
                is_active=bool(r["is_active"]),
                created_at=str(r["created_at"]),
                last_login_at=str(r["last_login_at"]) if r["last_login_at"] else None,
            )
            for r in rows
        ]
        return AdminUsersPageResponse(items=items, total_count=total, page=page, page_size=page_size)

    @staticmethod
    async def list_login_history(
        db: AsyncSession,
        q: Optional[str],
        login_status: Optional[str],
        tenant_id: Optional[str],
        page: int,
        page_size: int,
    ) -> AdminLoginHistoryPageResponse:
        where_clauses = ["1=1"]
        params: Dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
        if q:
            where_clauses.append("(LOWER(email) LIKE :q OR LOWER(COALESCE(ip_address, '')) LIKE :q)")
            params["q"] = f"%{q.strip().lower()}%"
        if login_status:
            where_clauses.append("login_status = :login_status")
            params["login_status"] = login_status.strip().upper()
        if tenant_id:
            where_clauses.append("tenant_id = :tenant_id")
            params["tenant_id"] = tenant_id.strip()

        where_sql = " AND ".join(where_clauses)
        total = int(
            (await db.execute(text(f"SELECT COUNT(*) FROM app_user_login_history WHERE {where_sql};"), params)).scalar_one()
        )
        rows = (
            await db.execute(
                text(
                    f"""
                    SELECT login_id, tenant_id, user_id, email, login_status,
                           failure_reason, ip_address, user_agent, logged_at
                    FROM app_user_login_history
                    WHERE {where_sql}
                    ORDER BY logged_at DESC
                    LIMIT :limit OFFSET :offset;
                    """
                ),
                params,
            )
        ).mappings().all()

        items = [
            {
                "login_id": int(r["login_id"]),
                "tenant_id": r["tenant_id"],
                "user_id": r["user_id"],
                "email": r["email"],
                "login_status": r["login_status"],
                "failure_reason": r["failure_reason"],
                "ip_address": r["ip_address"],
                "user_agent": r["user_agent"],
                "logged_at": str(r["logged_at"]),
            }
            for r in rows
        ]
        return AdminLoginHistoryPageResponse(items=items, total_count=total, page=page, page_size=page_size)

    @staticmethod
    async def list_activity_logs(
        db: AsyncSession,
        q: Optional[str],
        action_type: Optional[str],
        tenant_id: Optional[str],
        page: int,
        page_size: int,
    ) -> AdminActivityPageResponse:
        where_clauses = ["1=1"]
        params: Dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
        if q:
            where_clauses.append(
                "(LOWER(user_id) LIKE :q OR LOWER(action_type) LIKE :q OR LOWER(COALESCE(resource_id, '')) LIKE :q)"
            )
            params["q"] = f"%{q.strip().lower()}%"
        if action_type:
            where_clauses.append("action_type = :action_type")
            params["action_type"] = action_type.strip().upper()
        if tenant_id:
            where_clauses.append("tenant_id = :tenant_id")
            params["tenant_id"] = tenant_id.strip()

        where_sql = " AND ".join(where_clauses)
        total = int(
            (await db.execute(text(f"SELECT COUNT(*) FROM app_user_activity_logs WHERE {where_sql};"), params)).scalar_one()
        )
        rows = (
            await db.execute(
                text(
                    f"""
                    SELECT activity_id, tenant_id, user_id, user_role, action_type,
                           resource_type, resource_id, details_json, ip_address, created_at
                    FROM app_user_activity_logs
                    WHERE {where_sql}
                    ORDER BY created_at DESC
                    LIMIT :limit OFFSET :offset;
                    """
                ),
                params,
            )
        ).mappings().all()

        items = [
            {
                "activity_id": int(r["activity_id"]),
                "tenant_id": r["tenant_id"],
                "user_id": r["user_id"],
                "user_role": r["user_role"],
                "action_type": r["action_type"],
                "resource_type": r["resource_type"],
                "resource_id": r["resource_id"],
                "details_json": _sanitize_details(parse_json_field(r["details_json"], {})),
                "ip_address": r["ip_address"],
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]
        return AdminActivityPageResponse(items=items, total_count=total, page=page, page_size=page_size)

    @staticmethod
    async def list_uploads(
        db: AsyncSession,
        q: Optional[str],
        upload_status: Optional[str],
        tenant_id: Optional[str],
        page: int,
        page_size: int,
    ) -> AdminUploadsPageResponse:
        where_clauses = ["1=1"]
        params: Dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
        if q:
            where_clauses.append(
                "(LOWER(r.upload_id) LIKE :q OR LOWER(COALESCE(r.source_file_name, '')) LIKE :q OR LOWER(r.tenant_id) LIKE :q)"
            )
            params["q"] = f"%{q.strip().lower()}%"
        if upload_status:
            where_clauses.append("m.status = :upload_status")
            params["upload_status"] = upload_status.strip().upper()
        if tenant_id:
            where_clauses.append("r.tenant_id = :tenant_id")
            params["tenant_id"] = tenant_id.strip()

        where_sql = " AND ".join(where_clauses)
        total = int(
            (
                await db.execute(
                    text(
                        f"""
                        SELECT COUNT(*)
                        FROM tenant_dataset_upload_registry r
                        LEFT JOIN tenant_dataset_prepared_manifest m
                          ON m.tenant_id = r.tenant_id AND m.dataset_id = r.dataset_id
                         AND m.upload_id = r.upload_id AND m.fencing_token = r.current_fencing_token
                        WHERE {where_sql};
                        """
                    ),
                    params,
                )
            ).scalar_one()
        )
        rows = (
            await db.execute(
                text(
                    f"""
                    SELECT r.tenant_id, r.dataset_id, r.upload_id,
                           r.current_fencing_token AS fencing_token,
                           r.upload_source_type AS source_type,
                           r.source_file_name, r.source_file_size_bytes,
                           r.worker_id AS lease_owner_worker_id, r.created_at,
                           m.status, m.staged_record_count, m.valid_work_record_count,
                           m.quarantine_record_count, m.activated_at,
                           a.storage_relative_path, a.file_sha256, a.uploaded_by_user
                    FROM tenant_dataset_upload_registry r
                    LEFT JOIN tenant_dataset_prepared_manifest m
                      ON m.tenant_id = r.tenant_id AND m.dataset_id = r.dataset_id
                     AND m.upload_id = r.upload_id AND m.fencing_token = r.current_fencing_token
                    LEFT JOIN tenant_dataset_file_archive a
                      ON a.tenant_id = r.tenant_id AND a.dataset_id = r.dataset_id
                     AND a.upload_id = r.upload_id AND a.fencing_token = r.current_fencing_token
                    WHERE {where_sql}
                    ORDER BY r.created_at DESC
                    LIMIT :limit OFFSET :offset;
                    """
                ),
                params,
            )
        ).mappings().all()

        items: List[AdminUploadItem] = []
        for r in rows:
            archive_path = _resolve_archive_path(r.get("storage_relative_path"))
            col_count, _, _ = _inspect_file_columns_and_preview(archive_path, max_rows=0)
            items.append(
                AdminUploadItem(
                    upload_id=r["upload_id"],
                    tenant_id=r["tenant_id"],
                    dataset_id=r["dataset_id"],
                    fencing_token=int(r["fencing_token"]),
                    file_name=r["source_file_name"],
                    file_size_bytes=int(r["source_file_size_bytes"]) if r["source_file_size_bytes"] is not None else None,
                    upload_source_type=r["source_type"],
                    status=r["status"] or "INITIALIZING",
                    staged_record_count=int(r["staged_record_count"] or 0),
                    valid_work_record_count=int(r["valid_work_record_count"] or 0),
                    quarantine_record_count=int(r["quarantine_record_count"] or 0),
                    column_count=col_count,
                    archive_available=archive_path is not None,
                    file_sha256=r["file_sha256"],
                    uploaded_by_user=r["uploaded_by_user"] or r["lease_owner_worker_id"],
                    created_at=str(r["created_at"]) if r["created_at"] else None,
                    activated_at=str(r["activated_at"]) if r["activated_at"] else None,
                )
            )
        return AdminUploadsPageResponse(items=items, total_count=total, page=page, page_size=page_size)

    @staticmethod
    async def preview_upload(
        db: AsyncSession, upload_id: str, limit: int = 20
    ) -> AdminDatasetPreviewResponse:
        res = await db.execute(
            text(
                """
                SELECT tenant_id, upload_id, original_file_name, storage_relative_path
                FROM tenant_dataset_file_archive
                WHERE upload_id = :upload_id
                ORDER BY created_at DESC
                LIMIT 1;
                """
            ),
            {"upload_id": upload_id},
        )
        row = res.mappings().first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Archived file metadata not found for upload '{upload_id}'.",
            )
        archive_path = _resolve_archive_path(row.get("storage_relative_path"))
        if archive_path is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Archived dataset binary is unavailable on disk for '{upload_id}'.",
            )
        col_count, columns, preview_rows = _inspect_file_columns_and_preview(archive_path, max_rows=limit)
        schema_fields: List[Dict[str, str]] = []
        for col in columns:
            vals = [row.get(col) for row in preview_rows if row.get(col) not in (None, "")]
            inferred = "string"
            if vals:
                if all(str(v).lstrip("-").isdigit() for v in vals):
                    inferred = "integer"
                else:
                    try:
                        for v in vals:
                            float(str(v))
                        inferred = "decimal"
                    except Exception:
                        inferred = "string"
            schema_fields.append({"column": col, "inferred_type": inferred})

        return AdminDatasetPreviewResponse(
            upload_id=row["upload_id"],
            tenant_id=row["tenant_id"],
            file_name=row["original_file_name"],
            column_count=col_count or len(columns),
            columns=columns,
            schema_fields=schema_fields,
            preview_rows=preview_rows,
            sampled_row_count=len(preview_rows),
        )

    @staticmethod
    async def get_system_health(db: AsyncSession) -> AdminSystemHealthResponse:
        now_iso = datetime.now(timezone.utc).isoformat()
        db_status = "connected"
        try:
            await db.execute(text("SELECT 1;"))
        except Exception:
            db_status = "degraded"
        pool = engine.pool
        return AdminSystemHealthResponse(
            refreshed_at=now_iso,
            database=DatabaseHealthSummary(
                status=db_status,
                database_name=settings.MYSQL_DATABASE,
                pool_size=pool.size(),
                checked_in=pool.checkedin(),
                checked_out=pool.checkedout(),
                overflow=pool.overflow(),
            ),
            storage=_compute_storage_stats(),
            api_metrics=runtime_metrics.snapshot(),
        )

    @staticmethod
    async def get_analytics_snapshot(
        db: AsyncSession, target_tenant_id: str = "TENANT_DEFAULT"
    ) -> AdminAnalyticsSnapshotResponse:
        """Reads platform-authorized Gold analytics snapshot for an active tenant with strict session hygiene."""
        safe_tenant = (target_tenant_id or "TENANT_DEFAULT").strip()
        tenants_rows = (
            await db.execute(
                text("SELECT tenant_id, tenant_name, is_active FROM app_tenants WHERE is_active = TRUE ORDER BY created_at DESC;")
            )
        ).mappings().all()
        available_tenants = [
            {"tenant_id": r["tenant_id"], "tenant_name": r["tenant_name"]}
            for r in tenants_rows
        ]
        valid_ids = {t["tenant_id"] for t in available_tenants}
        if safe_tenant not in valid_ids:
            safe_tenant = "TENANT_DEFAULT"

        lineage_row = (
            await db.execute(
                text(
                    """
                    SELECT active_upload_id, active_fencing_token, activated_by_user, activated_at
                    FROM tenant_dataset_active_version
                    WHERE tenant_id = :tenant_id
                    LIMIT 1;
                    """
                ),
                {"tenant_id": safe_tenant},
            )
        ).mappings().first()

        if lineage_row:
            analytics_cache.set_dataset_version(
                safe_tenant,
                f"{lineage_row['active_upload_id']}#{int(lineage_row['active_fencing_token'])}",
            )

        cached = analytics_cache.get(safe_tenant, "appsmith_analytics", "default")
        if cached is not None:
            return cached

        now_iso = datetime.now(timezone.utc).isoformat()

        sem = asyncio.Semaphore(2)

        async def _run_tenant_query(sql_str: str, fetch_one: bool = False):
            async with sem:
                async with async_session_factory() as scoped_sess:
                    try:
                        await scoped_sess.execute(
                            text("CALL sp_set_app_tenant_context(:tenant_id);"),
                            {"tenant_id": safe_tenant},
                        )
                        res = await scoped_sess.execute(text(sql_str))
                        return res.mappings().first() if fetch_one else res.mappings().all()
                    finally:
                        try:
                            await scoped_sess.execute(text("CALL sp_clear_app_tenant_context();"))
                            await scoped_sess.commit()
                        except Exception:
                            await scoped_sess.rollback()

        ov_row, monthly_rows, country_rows, product_rows = await asyncio.gather(
            _run_tenant_query(
                """
                SELECT tenant_id, total_orders, total_customers, guest_orders,
                       total_units_sold, gross_sales, credit_note_refunds,
                       net_sales, average_order_value, return_rate_pct
                FROM v_gold_sales_overview
                LIMIT 1;
                """,
                fetch_one=True,
            ),
            _run_tenant_query(
                """
                SELECT year_month_label, total_invoices, total_units_sold,
                       gross_commercial_revenue, net_commercial_revenue
                FROM v_gold_monthly_sales_trends
                ORDER BY sales_year ASC, sales_month ASC
                LIMIT 24;
                """
            ),
            _run_tenant_query(
                """
                SELECT country, total_orders, total_customers, net_revenue
                FROM v_gold_country_performance
                ORDER BY net_revenue DESC
                LIMIT 10;
                """
            ),
            _run_tenant_query(
                """
                SELECT stock_code, description, total_quantity_sold, net_revenue, orders_count
                FROM v_gold_product_performance
                ORDER BY net_revenue DESC
                LIMIT 10;
                """
            ),
        )

        snapshot = AdminAnalyticsSnapshotResponse(
            refreshed_at=now_iso,
            tenant_id=safe_tenant,
            base_currency="GBP",
            available_tenants=available_tenants,
            dataset_lineage={
                "active_upload_id": lineage_row["active_upload_id"],
                "active_fencing_token": int(lineage_row["active_fencing_token"]),
                "activated_by_user": lineage_row["activated_by_user"],
                "activated_at": str(lineage_row["activated_at"]),
            } if lineage_row else None,
            overview={k: (float(v) if isinstance(v, (float,)) or "Decimal" in type(v).__name__ else v) for k, v in dict(ov_row or {}).items()},
            monthly_trends=[
                {
                    "period": r["year_month_label"],
                    "orders": int(r["total_invoices"] or 0),
                    "units": int(r["total_units_sold"] or 0),
                    "gross_revenue": float(r["gross_commercial_revenue"] or 0.0),
                    "net_revenue": float(r["net_commercial_revenue"] or 0.0),
                }
                for r in monthly_rows
            ],
            top_countries=[
                {
                    "country": r["country"],
                    "orders": int(r["total_orders"] or 0),
                    "customers": int(r["total_customers"] or 0),
                    "net_revenue": float(r["net_revenue"] or 0.0),
                }
                for r in country_rows
            ],
            top_products=[
                {
                    "stock_code": r["stock_code"],
                    "description": r["description"],
                    "units_sold": int(r["total_quantity_sold"] or 0),
                    "net_revenue": float(r["net_revenue"] or 0.0),
                    "orders_count": int(r["orders_count"] or 0),
                }
                for r in product_rows
            ],
        )
        analytics_cache.set(safe_tenant, "appsmith_analytics", "default", snapshot)
        return snapshot

    @staticmethod
    async def list_reports(
        db: AsyncSession,
        q: Optional[str],
        report_type: Optional[str],
        tenant_id: Optional[str],
        page: int,
        page_size: int,
    ) -> AdminReportsPageResponse:
        where_clauses = ["1=1"]
        params: Dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
        if q:
            where_clauses.append("(LOWER(report_id) LIKE :q OR LOWER(report_title) LIKE :q)")
            params["q"] = f"%{q.strip().lower()}%"
        if report_type:
            where_clauses.append("report_type = :report_type")
            params["report_type"] = report_type.strip().upper()
        if tenant_id:
            where_clauses.append("tenant_id = :tenant_id")
            params["tenant_id"] = tenant_id.strip()

        where_sql = " AND ".join(where_clauses)
        total = int(
            (await db.execute(text(f"SELECT COUNT(*) FROM analytics_generated_reports WHERE {where_sql};"), params)).scalar_one()
        )
        rows = (
            await db.execute(
                text(
                    f"""
                    SELECT report_id, tenant_id, dataset_id, active_upload_id,
                           generated_by_user, report_type, report_title,
                           snapshot_metrics_json, generated_at
                    FROM analytics_generated_reports
                    WHERE {where_sql}
                    ORDER BY generated_at DESC
                    LIMIT :limit OFFSET :offset;
                    """
                ),
                params,
            )
        ).mappings().all()

        items = [
            {
                "report_id": r["report_id"],
                "tenant_id": r["tenant_id"],
                "dataset_id": r["dataset_id"],
                "active_upload_id": r["active_upload_id"],
                "generated_by_user": r["generated_by_user"],
                "report_type": r["report_type"],
                "report_title": r["report_title"],
                "snapshot_metrics_json": parse_json_field(r["snapshot_metrics_json"], {}),
                "generated_at": str(r["generated_at"]),
            }
            for r in rows
        ]
        return AdminReportsPageResponse(items=items, total_count=total, page=page, page_size=page_size)

    @staticmethod
    async def list_ml_and_ai(
        db: AsyncSession,
        q: Optional[str],
        tenant_id: Optional[str],
        page: int,
        page_size: int,
    ) -> AdminMLAndAIPageResponse:
        now_iso = datetime.now(timezone.utc).isoformat()
        where_t = "1=1"
        params: Dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
        if tenant_id:
            where_t = "tenant_id = :tenant_id"
            params["tenant_id"] = tenant_id.strip()

        model_rows = (
            await db.execute(
                text(
                    f"""
                    SELECT model_version_id, tenant_id, model_name, version_tag, algorithm,
                           is_heuristic, training_status, is_active, evaluation_metrics_json,
                           trained_by_user, trained_at
                    FROM ml_model_registry
                    WHERE {where_t}
                    ORDER BY trained_at DESC
                    LIMIT 50;
                    """
                ),
                params,
            )
        ).mappings().all()

        pred_where = [where_t]
        if q:
            pred_where.append("(LOWER(prediction_type) LIKE :q OR LOWER(model_version_id) LIKE :q OR LOWER(prediction_id) LIKE :q)")
            params["q"] = f"%{q.strip().lower()}%"
        pred_sql = " AND ".join(pred_where)

        pred_total = int(
            (await db.execute(text(f"SELECT COUNT(*) FROM ml_prediction_history WHERE {pred_sql};"), params)).scalar_one()
        )
        pred_rows = (
            await db.execute(
                text(
                    f"""
                    SELECT prediction_id, tenant_id, model_version_id, prediction_type,
                           requested_by_user, latency_ms,
                           output_summary_json, created_at
                    FROM ml_prediction_history
                    WHERE {pred_sql}
                    ORDER BY created_at DESC
                    LIMIT :limit OFFSET :offset;
                    """
                ),
                params,
            )
        ).mappings().all()

        ai_where = [where_t, "action_type LIKE 'AGENT%'"]
        if q:
            ai_where.append("(LOWER(action_type) LIKE :q OR LOWER(COALESCE(resource_id, '')) LIKE :q)")
        ai_sql = " AND ".join(ai_where)

        ai_total = int(
            (await db.execute(text(f"SELECT COUNT(*) FROM app_user_activity_logs WHERE {ai_sql};"), params)).scalar_one()
        )
        ai_rows = (
            await db.execute(
                text(
                    f"""
                    SELECT activity_id, tenant_id, user_id, user_role, action_type,
                           resource_id, details_json, created_at
                    FROM app_user_activity_logs
                    WHERE {ai_sql}
                    ORDER BY created_at DESC
                    LIMIT :limit OFFSET :offset;
                    """
                ),
                params,
            )
        ).mappings().all()

        return AdminMLAndAIPageResponse(
            refreshed_at=now_iso,
            models=[
                {
                    "model_version_id": r["model_version_id"],
                    "tenant_id": r["tenant_id"],
                    "model_name": r["model_name"],
                    "version_tag": r["version_tag"],
                    "algorithm": r["algorithm"],
                    "is_heuristic": bool(r["is_heuristic"]),
                    "training_status": r["training_status"],
                    "is_active": bool(r["is_active"]),
                    "evaluation_metrics_json": parse_json_field(r["evaluation_metrics_json"], {}),
                    "trained_by_user": r["trained_by_user"],
                    "trained_at": str(r["trained_at"]),
                }
                for r in model_rows
            ],
            predictions=[
                {
                    "prediction_id": r["prediction_id"],
                    "tenant_id": r["tenant_id"],
                    "model_version_id": r["model_version_id"],
                    "prediction_type": r["prediction_type"],
                    "requested_by_user": r["requested_by_user"],
                    "latency_ms": float(r["latency_ms"]) if r["latency_ms"] is not None else None,
                    "output_summary_json": _sanitize_details(parse_json_field(r["output_summary_json"], {})),
                    "created_at": str(r["created_at"]),
                }
                for r in pred_rows
            ],
            predictions_total=pred_total,
            ai_workflows=[
                {
                    "activity_id": int(r["activity_id"]),
                    "tenant_id": r["tenant_id"],
                    "user_id": r["user_id"],
                    "user_role": r["user_role"],
                    "action_type": r["action_type"],
                    "run_id": r["resource_id"],
                    "details_json": _sanitize_details(parse_json_field(r["details_json"], {})),
                    "created_at": str(r["created_at"]),
                }
                for r in ai_rows
            ],
            ai_workflows_total=ai_total,
            page=page,
            page_size=page_size,
        )
