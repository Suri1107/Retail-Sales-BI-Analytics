"""Dataset Service: Dynamic File Ingestion, Original File Archival, and Medallion Orchestration."""

import csv
import hashlib
import io
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from fastapi import HTTPException, UploadFile, status
import openpyxl
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import asyncio
import logging

from backend.app.core.config import settings
from backend.app.schemas.dataset import (
    ActiveVersionResponse,
    DatasetActivateResponse,
    DatasetProcessResponse,
    DatasetUploadResponse,
    ManifestItem,
    ManifestListResponse,
)
from backend.app.schemas.persistence import DatasetHistoryItem, DatasetHistoryResponse
from backend.app.services.audit_service import record_activity

RAW_BATCH_SIZE = 2000


def _sanitize_filename(filename: str) -> str:
    """Strips directory components and unsafe characters from uploaded filenames."""
    base = Path(filename or "upload.csv").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:200] or "upload.csv"


def _archive_upload_to_disk(
    tenant_id: str,
    dataset_id: str,
    upload_id: str,
    filename: str,
    content: bytes,
) -> tuple[str, str]:
    """Persists original uploaded CSV/XLSX bytes under storage/uploads/ outside Git."""
    safe_name = _sanitize_filename(filename)
    safe_tenant = re.sub(r"[^A-Za-z0-9_-]", "_", tenant_id)
    safe_dataset = re.sub(r"[^A-Za-z0-9_-]", "_", dataset_id)
    rel_path = Path(safe_tenant) / safe_dataset / upload_id / safe_name

    base_dir = settings.UPLOAD_ARCHIVE_DIR.resolve()
    target_path = (base_dir / rel_path).resolve()
    if base_dir not in target_path.parents:
        raise ValueError("Resolved upload archive path escapes storage root.")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(content)
    sha256 = hashlib.sha256(content).hexdigest().lower()
    return rel_path.as_posix(), sha256


class DatasetService:
    @staticmethod
    async def get_active_version(
        db: AsyncSession, tenant_id: str, dataset_id: str = "ONLINE_RETAIL"
    ) -> ActiveVersionResponse:
        """Retrieves current active version pointer routing Gold analytical views."""
        query = text(
            """
            SELECT tenant_id, dataset_id, active_upload_id, active_fencing_token,
                   activated_by_user, activated_at
            FROM tenant_dataset_active_version
            WHERE tenant_id = :tenant_id AND dataset_id = :dataset_id
            LIMIT 1;
            """
        )
        result = await db.execute(query, {"tenant_id": tenant_id, "dataset_id": dataset_id})
        row = result.mappings().first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No active dataset version found for tenant '{tenant_id}' / dataset '{dataset_id}'.",
            )
        return ActiveVersionResponse(
            tenant_id=row["tenant_id"],
            dataset_id=row["dataset_id"],
            active_upload_id=row["active_upload_id"],
            active_fencing_token=int(row["active_fencing_token"]),
            activated_by_user=row["activated_by_user"],
            activated_at=str(row["activated_at"]),
        )

    @staticmethod
    async def list_manifests(
        db: AsyncSession, tenant_id: str, dataset_id: str = "ONLINE_RETAIL"
    ) -> ManifestListResponse:
        """Lists historical dataset prepared manifests for the active tenant."""
        query = text(
            """
            SELECT tenant_id, dataset_id, upload_id, fencing_token, status,
                   staged_record_count, valid_work_record_count, quarantine_record_count,
                   prepared_at, activated_at
            FROM tenant_dataset_prepared_manifest
            WHERE tenant_id = :tenant_id AND dataset_id = :dataset_id
            ORDER BY prepared_at DESC;
            """
        )
        result = await db.execute(query, {"tenant_id": tenant_id, "dataset_id": dataset_id})
        rows = result.mappings().all()

        items = [
            ManifestItem(
                tenant_id=r["tenant_id"],
                dataset_id=r["dataset_id"],
                upload_id=r["upload_id"],
                fencing_token=int(r["fencing_token"]),
                status=r["status"],
                staged_record_count=int(r["staged_record_count"]),
                valid_work_record_count=int(r["valid_work_record_count"]),
                quarantine_record_count=int(r["quarantine_record_count"]),
                prepared_at=str(r["prepared_at"]) if r["prepared_at"] else None,
                activated_at=str(r["activated_at"]) if r["activated_at"] else None,
            )
            for r in rows
        ]
        return ManifestListResponse(items=items, total_count=len(items))

    @staticmethod
    async def list_upload_history(
        db: AsyncSession, tenant_id: str, dataset_id: Optional[str] = None
    ) -> DatasetHistoryResponse:
        """Lists full upload registry, manifest reconciliation, and archived file availability."""
        query = """
            SELECT
                r.tenant_id,
                r.dataset_id,
                r.upload_id,
                r.current_fencing_token AS fencing_token,
                r.upload_source_type,
                r.source_file_name,
                r.source_file_size_bytes,
                r.created_at,
                m.status,
                COALESCE(m.staged_record_count, 0) AS staged_record_count,
                COALESCE(m.valid_work_record_count, 0) AS valid_work_record_count,
                COALESCE(m.quarantine_record_count, 0) AS quarantine_record_count,
                m.activated_at,
                a.storage_relative_path,
                a.file_sha256,
                a.uploaded_by_user
            FROM tenant_dataset_upload_registry r
            LEFT JOIN tenant_dataset_prepared_manifest m
              ON m.tenant_id = r.tenant_id
             AND m.dataset_id = r.dataset_id
             AND m.upload_id = r.upload_id
             AND m.fencing_token = r.current_fencing_token
            LEFT JOIN tenant_dataset_file_archive a
              ON a.tenant_id = r.tenant_id
             AND a.dataset_id = r.dataset_id
             AND a.upload_id = r.upload_id
             AND a.fencing_token = r.current_fencing_token
            WHERE r.tenant_id = :tenant_id
        """
        params: dict = {"tenant_id": tenant_id}
        if dataset_id:
            query += " AND r.dataset_id = :dataset_id"
            params["dataset_id"] = dataset_id
        query += " ORDER BY r.created_at DESC;"

        res = await db.execute(text(query), params)
        rows = res.mappings().all()
        items = [
            DatasetHistoryItem(
                tenant_id=r["tenant_id"],
                dataset_id=r["dataset_id"],
                upload_id=r["upload_id"],
                fencing_token=int(r["fencing_token"]),
                upload_source_type=r["upload_source_type"],
                source_file_name=r["source_file_name"],
                source_file_size_bytes=int(r["source_file_size_bytes"]) if r["source_file_size_bytes"] is not None else None,
                status=r["status"],
                staged_record_count=int(r["staged_record_count"] or 0),
                valid_work_record_count=int(r["valid_work_record_count"] or 0),
                quarantine_record_count=int(r["quarantine_record_count"] or 0),
                archive_available=bool(r["storage_relative_path"]),
                file_sha256=r["file_sha256"],
                uploaded_by_user=r["uploaded_by_user"],
                created_at=str(r["created_at"]) if r["created_at"] else None,
                activated_at=str(r["activated_at"]) if r["activated_at"] else None,
            )
            for r in rows
        ]
        return DatasetHistoryResponse(items=items, total_count=len(items))

    @staticmethod
    async def resolve_archived_file(
        db: AsyncSession, tenant_id: str, upload_id: str
    ) -> tuple[Path, str]:
        """Resolves archived original dataset file path within storage/uploads/ for recovery."""
        res = await db.execute(
            text(
                """
                SELECT original_file_name, storage_relative_path
                FROM tenant_dataset_file_archive
                WHERE tenant_id = :tenant_id AND upload_id = :upload_id
                ORDER BY fencing_token DESC
                LIMIT 1;
                """
            ),
            {"tenant_id": tenant_id, "upload_id": upload_id},
        )
        row = res.mappings().first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No archived source file found for upload '{upload_id}'.",
            )
        base_dir = settings.UPLOAD_ARCHIVE_DIR.resolve()
        full_path = (base_dir / row["storage_relative_path"]).resolve()
        if base_dir not in full_path.parents or not full_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Archived source file is unavailable on local disk.",
            )
        return full_path, row["original_file_name"]

    @staticmethod
    async def upload_and_register_file(
        db: AsyncSession,
        file: UploadFile,
        tenant_id: str,
        user_id: str,
        dataset_id: str = "ONLINE_RETAIL",
        user_role: str = "ADMIN",
    ) -> DatasetUploadResponse:
        """
        Validates uploaded file, preserves original CSV/XLSX in storage/uploads/,
        acquires fencing token via sp_init_upload_attempt, records archive metadata,
        and streams raw lines into raw_dataset_uploads.
        """
        filename = file.filename or "unknown_upload.csv"
        ext = filename.split(".")[-1].lower() if "." in filename else ""
        if ext not in ("csv", "xlsx"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file format '{ext}'. Must be .csv or .xlsx.",
            )

        content = await file.read()
        file_size = len(content)
        if file_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty (0 bytes).",
            )

        if file_size > settings.MAX_UPLOAD_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File size exceeds maximum permitted limit of 50MB.",
            )

        source_type = "DYNAMIC_CSV" if ext == "csv" else "DYNAMIC_XLSX"
        upload_id = f"UPL_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8].upper()}"
        worker_id = f"fastapi_worker_{user_id[:24]}"

        # Step 1: Register Attempt via sp_init_upload_attempt
        try:
            init_stmt = text(
                """
                CALL sp_init_upload_attempt(
                    :tenant_id, :dataset_id, :upload_id, :worker_id,
                    :source_type, :file_name, :file_size, :lease_seconds,
                    @p_fencing_token
                );
                """
            )
            await db.execute(
                init_stmt,
                {
                    "tenant_id": tenant_id,
                    "dataset_id": dataset_id,
                    "upload_id": upload_id,
                    "worker_id": worker_id,
                    "source_type": source_type,
                    "file_name": filename,
                    "file_size": file_size,
                    "lease_seconds": 3600,
                },
            )
            token_res = await db.execute(text("SELECT @p_fencing_token;"))
            fencing_token = token_res.scalar()
            if fencing_token is None:
                raise RuntimeError("Failed to retrieve fencing token from sp_init_upload_attempt.")
        except Exception as err:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to initialize upload attempt: {str(err)}",
            )

        # Step 2: Preserve original file on disk outside Git & record SHA-256 metadata
        rel_path, file_sha256 = _archive_upload_to_disk(
            tenant_id=tenant_id,
            dataset_id=dataset_id,
            upload_id=upload_id,
            filename=filename,
            content=content,
        )
        await db.execute(
            text(
                """
                INSERT INTO tenant_dataset_file_archive (
                    tenant_id, dataset_id, upload_id, fencing_token,
                    original_file_name, storage_relative_path, file_sha256,
                    file_size_bytes, mime_type, uploaded_by_user
                ) VALUES (
                    :tenant_id, :dataset_id, :upload_id, :fencing_token,
                    :original_file_name, :storage_relative_path, :file_sha256,
                    :file_size_bytes, :mime_type, :uploaded_by_user
                );
                """
            ),
            {
                "tenant_id": tenant_id,
                "dataset_id": dataset_id,
                "upload_id": upload_id,
                "fencing_token": int(fencing_token),
                "original_file_name": _sanitize_filename(filename),
                "storage_relative_path": rel_path,
                "file_sha256": file_sha256,
                "file_size_bytes": file_size,
                "mime_type": file.content_type or ("text/csv" if ext == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                "uploaded_by_user": user_id,
            },
        )

        # Step 3: Parse raw rows preserving 1-based source line numbers
        rows_to_insert: List[dict] = []
        if ext == "csv":
            text_stream = io.StringIO(content.decode("utf-8", errors="replace"))
            reader = csv.reader(text_stream)
            _header = next(reader, None)
            for line_no, row in enumerate(reader, start=2):
                rows_to_insert.append({
                    "tenant_id": tenant_id,
                    "dataset_id": dataset_id,
                    "upload_id": upload_id,
                    "source_line_no": line_no,
                    "raw_invoice_no": row[0].strip() if len(row) > 0 and row[0] else None,
                    "raw_stock_code": row[1].strip() if len(row) > 1 and row[1] else None,
                    "raw_description": row[2].strip() if len(row) > 2 and row[2] else None,
                    "raw_quantity": row[3].strip() if len(row) > 3 and row[3] else None,
                    "raw_invoice_date": row[4].strip() if len(row) > 4 and row[4] else None,
                    "raw_unit_price": row[5].strip() if len(row) > 5 and row[5] else None,
                    "raw_customer_id": row[6].strip() if len(row) > 6 and row[6] else None,
                    "raw_country": row[7].strip() if len(row) > 7 and row[7] else None,
                })
        else:
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = wb.active
            rows_iter = sheet.iter_rows(values_only=True)
            _header = next(rows_iter, None)
            for line_no, row in enumerate(rows_iter, start=2):
                rows_to_insert.append({
                    "tenant_id": tenant_id,
                    "dataset_id": dataset_id,
                    "upload_id": upload_id,
                    "source_line_no": line_no,
                    "raw_invoice_no": str(row[0]).strip() if len(row) > 0 and row[0] is not None else None,
                    "raw_stock_code": str(row[1]).strip() if len(row) > 1 and row[1] is not None else None,
                    "raw_description": str(row[2]).strip() if len(row) > 2 and row[2] is not None else None,
                    "raw_quantity": str(row[3]).strip() if len(row) > 3 and row[3] is not None else None,
                    "raw_invoice_date": str(row[4]).strip() if len(row) > 4 and row[4] is not None else None,
                    "raw_unit_price": str(row[5]).strip() if len(row) > 5 and row[5] is not None else None,
                    "raw_customer_id": str(row[6]).strip() if len(row) > 6 and row[6] is not None else None,
                    "raw_country": str(row[7]).strip() if len(row) > 7 and row[7] is not None else None,
                })
            wb.close()

        # Step 4: Batched insert into raw_dataset_uploads
        raw_insert_sql = text(
            """
            INSERT INTO raw_dataset_uploads (
                tenant_id, dataset_id, upload_id, source_line_no,
                raw_invoice_no, raw_stock_code, raw_description,
                raw_quantity, raw_invoice_date, raw_unit_price,
                raw_customer_id, raw_country
            ) VALUES (
                :tenant_id, :dataset_id, :upload_id, :source_line_no,
                :raw_invoice_no, :raw_stock_code, :raw_description,
                :raw_quantity, :raw_invoice_date, :raw_unit_price,
                :raw_customer_id, :raw_country
            );
            """
        )

        for i in range(0, len(rows_to_insert), RAW_BATCH_SIZE):
            batch = rows_to_insert[i : i + RAW_BATCH_SIZE]
            await db.execute(raw_insert_sql, batch)

        await record_activity(
            db, tenant_id, user_id, user_role,
            action_type="DATASET_UPLOAD", resource_type="DATASET_UPLOAD", resource_id=upload_id,
            details={"file_name": filename, "rows": len(rows_to_insert), "sha256": file_sha256},
        )
        await db.commit()

        return DatasetUploadResponse(
            upload_id=upload_id,
            dataset_id=dataset_id,
            fencing_token=int(fencing_token),
            file_name=filename,
            file_size_bytes=file_size,
            rows_staged_raw=len(rows_to_insert),
            status="INITIALIZING",
            message=f"Successfully uploaded & archived {len(rows_to_insert):,} raw lines under fencing token {fencing_token}.",
        )

    @staticmethod
    async def process_dataset(
        db: AsyncSession,
        tenant_id: str,
        dataset_id: str,
        upload_id: str,
        fencing_token: int,
        user_id: Optional[str] = None,
        user_role: str = "ADMIN",
    ) -> DatasetProcessResponse:
        """Executes Medallion staging, work transformation, and 3-stage audit reconciliation."""
        params = {
            "tenant_id": tenant_id,
            "dataset_id": dataset_id,
            "upload_id": upload_id,
            "fencing_token": fencing_token,
        }

        try:
            await db.execute(text("SET SESSION max_execution_time = 600000;"))
            await db.execute(text("CALL sp_stage_raw_transactions(:tenant_id, :dataset_id, :upload_id, :fencing_token);"), params)
            await db.execute(text("CALL sp_transform_to_work(:tenant_id, :dataset_id, :upload_id, :fencing_token);"), params)
            await db.execute(text("CALL sp_validate_and_prepare_manifest(:tenant_id, :dataset_id, :upload_id, :fencing_token, FALSE);"), params)
            if user_id:
                await record_activity(
                    db, tenant_id, user_id, user_role,
                    action_type="DATASET_PROCESS", resource_type="DATASET_UPLOAD", resource_id=upload_id,
                    details={"fencing_token": fencing_token, "dataset_id": dataset_id},
                )
            await db.commit()
        except Exception as err:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Medallion pipeline processing failed: {str(err)}",
            )

        query = text(
            """
            SELECT tenant_id, dataset_id, upload_id, fencing_token, status,
                   staged_record_count, valid_work_record_count, quarantine_record_count,
                   stage1_reconciled, stage2_reconciled, stage3_reconciled, reconciliation_notes
            FROM tenant_dataset_prepared_manifest
            WHERE tenant_id = :tenant_id AND dataset_id = :dataset_id
              AND upload_id = :upload_id AND fencing_token = :fencing_token
            LIMIT 1;
            """
        )
        res = await db.execute(query, params)
        row = res.mappings().first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Manifest record not generated.",
            )

        return DatasetProcessResponse(
            tenant_id=row["tenant_id"],
            dataset_id=row["dataset_id"],
            upload_id=row["upload_id"],
            fencing_token=int(row["fencing_token"]),
            status=row["status"],
            staged_record_count=int(row["staged_record_count"]),
            valid_work_record_count=int(row["valid_work_record_count"]),
            quarantine_record_count=int(row["quarantine_record_count"]),
            stage1_reconciled=bool(row["stage1_reconciled"]),
            stage2_reconciled=bool(row["stage2_reconciled"]),
            stage3_reconciled=bool(row["stage3_reconciled"]),
            reconciliation_notes=row["reconciliation_notes"],
        )

    @staticmethod
    async def activate_dataset(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        dataset_id: str,
        upload_id: str,
        fencing_token: int,
        user_role: str = "ADMIN",
    ) -> DatasetActivateResponse:
        """Commits validated work transactions to Silver and swaps active pointer."""
        try:
            await db.execute(
                text("CALL sp_commit_work_to_silver(:tenant_id, :dataset_id, :upload_id, :fencing_token);"),
                {
                    "tenant_id": tenant_id,
                    "dataset_id": dataset_id,
                    "upload_id": upload_id,
                    "fencing_token": fencing_token,
                },
            )
            # Precompute versioned Gold summaries before atomic pointer swap (if Migration 010 is deployed)
            try:
                await db.execute(text("SET SESSION max_execution_time = 600000;"))
                await db.execute(
                    text("CALL sp_refresh_tenant_gold_summaries(:tenant_id, :dataset_id, :upload_id, :fencing_token);"),
                    {
                        "tenant_id": tenant_id,
                        "dataset_id": dataset_id,
                        "upload_id": upload_id,
                        "fencing_token": fencing_token,
                    },
                )
            except Exception as refresh_err:
                if "1305" not in str(refresh_err) and "does not exist" not in str(refresh_err).lower():
                    raise
                # If gold_agg_sales_overview already exists, Migration 010 is active and refresh failure MUST block activation.
                chk = await db.execute(
                    text(
                        "SELECT 1 FROM information_schema.TABLES "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'gold_agg_sales_overview' LIMIT 1"
                    )
                )
                if chk.scalar_one_or_none() is not None:
                    raise
            await db.execute(
                text("CALL sp_set_active_dataset_version(:tenant_id, :dataset_id, :upload_id, :fencing_token, :user_id);"),
                {
                    "tenant_id": tenant_id,
                    "dataset_id": dataset_id,
                    "upload_id": upload_id,
                    "fencing_token": fencing_token,
                    "user_id": user_id,
                },
            )
            await record_activity(
                db, tenant_id, user_id, user_role,
                action_type="DATASET_ACTIVATE", resource_type="DATASET_VERSION", resource_id=upload_id,
                details={"fencing_token": fencing_token, "dataset_id": dataset_id},
            )
            await db.commit()
        except Exception as err:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Dataset activation failed: {str(err)}",
            )

        active_version = await DatasetService.get_active_version(db, tenant_id, dataset_id)
        try:
            asyncio.create_task(
                DatasetService._run_background_affinity_job(tenant_id, dataset_id, upload_id, fencing_token)
            )
        except Exception:
            pass
        return DatasetActivateResponse(
            tenant_id=active_version.tenant_id,
            dataset_id=active_version.dataset_id,
            active_upload_id=active_version.active_upload_id,
            active_fencing_token=active_version.active_fencing_token,
            activated_by_user=active_version.activated_by_user,
            activated_at=active_version.activated_at,
        )

    @staticmethod
    async def _run_background_affinity_job(
        tenant_id: str,
        dataset_id: str,
        upload_id: str,
        fencing_token: int,
        batch_size: int = 500,
    ) -> None:
        """Resumable background affinity chunk worker executed post-activation."""
        from backend.app.core.database import async_session_factory

        logger = logging.getLogger(__name__)
        try:
            async with async_session_factory() as bg_db:
                await bg_db.execute(text("SET SESSION max_execution_time = 120000;"))
                await bg_db.execute(text("CALL sp_set_app_tenant_context(:tenant_id);"), {"tenant_id": tenant_id})
                try:
                    done = 0
                    while not done:
                        await bg_db.execute(text("SET @m17d_bg_done = 0;"))
                        await bg_db.execute(
                            text(
                                "CALL sp_refresh_tenant_affinity_chunk("
                                ":tenant_id, :dataset_id, :upload_id, :fencing_token, :batch_size, @m17d_bg_done);"
                            ),
                            {
                                "tenant_id": tenant_id,
                                "dataset_id": dataset_id,
                                "upload_id": upload_id,
                                "fencing_token": fencing_token,
                                "batch_size": batch_size,
                            },
                        )
                        res = await bg_db.execute(text("SELECT @m17d_bg_done;"))
                        done = int(res.scalar_one_or_none() or 0)
                        await bg_db.commit()
                finally:
                    try:
                        await bg_db.execute(text("CALL sp_clear_app_tenant_context();"))
                    except Exception:
                        pass
        except Exception as exc:
            logger.warning("Background affinity job stopped for %s/%s: %s", tenant_id, upload_id, exc)
