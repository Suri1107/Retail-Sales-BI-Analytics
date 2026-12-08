"""Analytics Persistence Service: Saved Filter Configs and Generated Report Snapshots."""

import csv
import hashlib
import io
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.schemas.persistence import (
    GenerateReportRequest,
    GeneratedReportItem,
    GeneratedReportListResponse,
    SavedAnalyticsConfigCreate,
    SavedAnalyticsConfigItem,
    SavedAnalyticsConfigListResponse,
)
from backend.app.services.audit_service import parse_json_field, record_activity


class AnalyticsPersistenceService:
    @staticmethod
    async def list_saved_configs(
        db: AsyncSession, tenant_id: str, user_id: str, section_tab: Optional[str] = None
    ) -> SavedAnalyticsConfigListResponse:
        query = """
            SELECT config_id, tenant_id, user_id, config_name, section_tab, filters_json, is_shared, created_at, updated_at
            FROM analytics_saved_configs
            WHERE tenant_id = :tenant_id AND (user_id = :user_id OR is_shared = TRUE)
        """
        params: dict = {"tenant_id": tenant_id, "user_id": user_id}
        if section_tab:
            query += " AND section_tab = :section_tab"
            params["section_tab"] = section_tab
        query += " ORDER BY updated_at DESC;"

        res = await db.execute(text(query), params)
        rows = res.mappings().all()
        items = [
            SavedAnalyticsConfigItem(
                config_id=int(r["config_id"]),
                tenant_id=r["tenant_id"],
                user_id=r["user_id"],
                config_name=r["config_name"],
                section_tab=r["section_tab"],
                filters_json=parse_json_field(r["filters_json"], {}),
                is_shared=bool(r["is_shared"]),
                created_at=str(r["created_at"]),
                updated_at=str(r["updated_at"]),
            )
            for r in rows
        ]
        return SavedAnalyticsConfigListResponse(items=items, total_count=len(items))

    @staticmethod
    async def save_config(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        payload: SavedAnalyticsConfigCreate,
    ) -> SavedAnalyticsConfigItem:
        await db.execute(
            text(
                """
                INSERT INTO analytics_saved_configs (
                    tenant_id, user_id, config_name, section_tab, filters_json, is_shared
                ) VALUES (
                    :tenant_id, :user_id, :config_name, :section_tab, :filters_json, :is_shared
                )
                ON DUPLICATE KEY UPDATE
                    section_tab = VALUES(section_tab),
                    filters_json = VALUES(filters_json),
                    is_shared = VALUES(is_shared);
                """
            ),
            {
                "tenant_id": tenant_id,
                "user_id": user_id,
                "config_name": payload.config_name.strip(),
                "section_tab": payload.section_tab.strip(),
                "filters_json": json.dumps(payload.filters_json),
                "is_shared": payload.is_shared,
            },
        )
        await record_activity(
            db, tenant_id, user_id, user_role,
            action_type="ANALYTICS_CONFIG_SAVE", resource_type="ANALYTICS_CONFIG",
            resource_id=payload.config_name.strip(),
            details={"section_tab": payload.section_tab, "is_shared": payload.is_shared},
        )
        await db.commit()

        res = await db.execute(
            text(
                """
                SELECT config_id, tenant_id, user_id, config_name, section_tab, filters_json, is_shared, created_at, updated_at
                FROM analytics_saved_configs
                WHERE tenant_id = :tenant_id AND user_id = :user_id AND config_name = :config_name
                LIMIT 1;
                """
            ),
            {"tenant_id": tenant_id, "user_id": user_id, "config_name": payload.config_name.strip()},
        )
        r = res.mappings().first()
        if not r:
            return SavedAnalyticsConfigItem(
                config_id=0,
                tenant_id=tenant_id,
                user_id=user_id,
                config_name=payload.config_name.strip(),
                section_tab=payload.section_tab.strip(),
                filters_json=payload.filters_json,
                is_shared=payload.is_shared,
                created_at="",
                updated_at="",
            )
        return SavedAnalyticsConfigItem(
            config_id=int(r["config_id"]),
            tenant_id=r["tenant_id"],
            user_id=r["user_id"],
            config_name=r["config_name"],
            section_tab=r["section_tab"],
            filters_json=parse_json_field(r["filters_json"], {}),
            is_shared=bool(r["is_shared"]),
            created_at=str(r["created_at"]),
            updated_at=str(r["updated_at"]),
        )

    @staticmethod
    async def delete_config(
        db: AsyncSession, tenant_id: str, user_id: str, user_role: str, config_id: int
    ) -> None:
        res = await db.execute(
            text(
                "DELETE FROM analytics_saved_configs WHERE config_id = :cid AND tenant_id = :tid AND user_id = :uid;"
            ),
            {"cid": config_id, "tid": tenant_id, "uid": user_id},
        )
        if getattr(res, "rowcount", 1) == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved config not found.")
        await record_activity(
            db, tenant_id, user_id, user_role,
            action_type="ANALYTICS_CONFIG_DELETE", resource_type="ANALYTICS_CONFIG",
            resource_id=str(config_id),
        )
        await db.commit()

    @staticmethod
    async def generate_and_persist_report(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        payload: GenerateReportRequest,
    ) -> GeneratedReportItem:
        """Captures an auditable financial/DQ snapshot from Gold views and saves CSV to storage/reports/."""
        overview_res = await db.execute(text("SELECT * FROM v_gold_sales_overview LIMIT 1;"))
        ov = overview_res.mappings().first()

        av_res = await db.execute(
            text(
                """
                SELECT active_upload_id, active_fencing_token
                FROM tenant_dataset_active_version
                WHERE tenant_id = :tenant_id AND dataset_id = :dataset_id
                LIMIT 1;
                """
            ),
            {"tenant_id": tenant_id, "dataset_id": payload.dataset_id},
        )
        av = av_res.mappings().first()
        active_upload_id = av["active_upload_id"] if av else None
        active_token = int(av["active_fencing_token"]) if av else None

        snapshot: Dict[str, Any] = {
            "tenant_id": tenant_id,
            "total_orders": int(ov["total_orders"]) if ov else 0,
            "total_customers": int(ov["total_customers"]) if ov else 0,
            "guest_orders": int(ov["guest_orders"]) if ov else 0,
            "total_units_sold": int(ov["total_units_sold"]) if ov else 0,
            "gross_sales": float(ov["gross_sales"]) if ov else 0.0,
            "credit_note_refunds": float(ov["credit_note_refunds"]) if ov else 0.0,
            "net_sales": float(ov["net_sales"]) if ov else 0.0,
            "average_order_value": float(ov["average_order_value"]) if ov else 0.0,
            "return_rate_pct": float(ov["return_rate_pct"]) if ov else 0.0,
        }

        if payload.report_type in ("AUDIT_LINEAGE", "DATA_QUALITY_SUMMARY"):
            dq_res = await db.execute(text("SELECT * FROM v_gold_data_quality_metrics LIMIT 1;"))
            dq = dq_res.mappings().first()
            if dq:
                snapshot["data_quality"] = {
                    "total_staged_records": int(dq["total_staged_records"]),
                    "quarantined_records_count": int(dq["quarantined_records_count"]),
                    "missing_customer_id_count": int(dq["missing_customer_id_count"]),
                    "missing_description_count": int(dq["missing_description_count"]),
                    "zero_unit_price_count": int(dq["zero_unit_price_count"]),
                    "negative_quantity_count": int(dq["negative_quantity_count"]),
                }

        report_id = f"RPT_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8].upper()}"
        title = payload.report_title or f"{payload.report_type.replace('_', ' ').title()} ({tenant_id})"

        # Write CSV report file to storage/reports/<tenant_id>/ outside Git
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Metric", "Value"])
        for k, v in snapshot.items():
            if isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    writer.writerow([f"{k}.{sub_k}", sub_v])
            else:
                writer.writerow([k, v])
        csv_bytes = buf.getvalue().encode("utf-8")
        file_sha = hashlib.sha256(csv_bytes).hexdigest().lower()

        safe_tenant = re.sub(r"[^A-Za-z0-9_-]", "_", tenant_id)
        rel_path = Path(safe_tenant) / f"{report_id}.csv"
        base_dir = settings.REPORT_ARCHIVE_DIR.resolve()
        full_path = (base_dir / rel_path).resolve()
        if base_dir not in full_path.parents:
            raise ValueError("Invalid report storage path.")
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(csv_bytes)

        await db.execute(
            text(
                """
                INSERT INTO analytics_generated_reports (
                    report_id, tenant_id, dataset_id, active_upload_id, active_fencing_token,
                    generated_by_user, report_type, report_title, parameters_json,
                    snapshot_metrics_json, storage_relative_path, file_sha256
                ) VALUES (
                    :report_id, :tenant_id, :dataset_id, :active_upload_id, :active_fencing_token,
                    :generated_by_user, :report_type, :report_title, :parameters_json,
                    :snapshot_metrics_json, :storage_relative_path, :file_sha256
                );
                """
            ),
            {
                "report_id": report_id,
                "tenant_id": tenant_id,
                "dataset_id": payload.dataset_id,
                "active_upload_id": active_upload_id,
                "active_fencing_token": active_token,
                "generated_by_user": user_id,
                "report_type": payload.report_type,
                "report_title": title,
                "parameters_json": json.dumps(payload.parameters_json),
                "snapshot_metrics_json": json.dumps(snapshot),
                "storage_relative_path": rel_path.as_posix(),
                "file_sha256": file_sha,
            },
        )
        await record_activity(
            db, tenant_id, user_id, user_role,
            action_type="REPORT_GENERATE", resource_type="ANALYTICS_REPORT", resource_id=report_id,
            details={"report_type": payload.report_type, "active_upload_id": active_upload_id},
        )
        await db.commit()

        return GeneratedReportItem(
            report_id=report_id,
            tenant_id=tenant_id,
            dataset_id=payload.dataset_id,
            active_upload_id=active_upload_id,
            active_fencing_token=active_token,
            generated_by_user=user_id,
            report_type=payload.report_type,
            report_title=title,
            parameters_json=payload.parameters_json,
            snapshot_metrics_json=snapshot,
            file_sha256=file_sha,
            download_available=True,
            generated_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        )

    @staticmethod
    async def list_reports(
        db: AsyncSession, tenant_id: str, limit: int = 50
    ) -> GeneratedReportListResponse:
        res = await db.execute(
            text(
                """
                SELECT report_id, tenant_id, dataset_id, active_upload_id, active_fencing_token,
                       generated_by_user, report_type, report_title, parameters_json,
                       snapshot_metrics_json, storage_relative_path, file_sha256, generated_at
                FROM analytics_generated_reports
                WHERE tenant_id = :tenant_id
                ORDER BY generated_at DESC
                LIMIT :limit;
                """
            ),
            {"tenant_id": tenant_id, "limit": limit},
        )
        rows = res.mappings().all()
        items = [
            GeneratedReportItem(
                report_id=r["report_id"],
                tenant_id=r["tenant_id"],
                dataset_id=r["dataset_id"],
                active_upload_id=r["active_upload_id"],
                active_fencing_token=int(r["active_fencing_token"]) if r["active_fencing_token"] is not None else None,
                generated_by_user=r["generated_by_user"],
                report_type=r["report_type"],
                report_title=r["report_title"],
                parameters_json=parse_json_field(r["parameters_json"], {}),
                snapshot_metrics_json=parse_json_field(r["snapshot_metrics_json"], {}),
                file_sha256=r["file_sha256"],
                download_available=bool(r["storage_relative_path"]),
                generated_at=str(r["generated_at"]),
            )
            for r in rows
        ]
        return GeneratedReportListResponse(items=items, total_count=len(items))

    @staticmethod
    async def resolve_report_file(db: AsyncSession, tenant_id: str, report_id: str) -> tuple[Path, str]:
        res = await db.execute(
            text(
                """
                SELECT report_id, storage_relative_path
                FROM analytics_generated_reports
                WHERE tenant_id = :tenant_id AND report_id = :report_id
                LIMIT 1;
                """
            ),
            {"tenant_id": tenant_id, "report_id": report_id},
        )
        row = res.mappings().first()
        if not row or not row["storage_relative_path"]:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved report file not found.")
        base_dir = settings.REPORT_ARCHIVE_DIR.resolve()
        full_path = (base_dir / row["storage_relative_path"]).resolve()
        if base_dir not in full_path.parents or not full_path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report file missing from storage.")
        return full_path, f"{report_id}.csv"
