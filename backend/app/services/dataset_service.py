"""Dataset Service: Orchestrates Dynamic File Ingestion and Medallion Pipeline Execution.

Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §6 & §7
RDBMS: MySQL 8.4 LTS
Reuses: Governed Stored Procedures (005_create_medallion_stored_procedures.sql)
"""

import csv
import io
import uuid
from datetime import datetime
from typing import List, Tuple
from fastapi import HTTPException, UploadFile, status
import openpyxl
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.schemas.dataset import (
    ActiveVersionResponse,
    DatasetActivateResponse,
    DatasetProcessResponse,
    DatasetUploadResponse,
    ManifestItem,
    ManifestListResponse,
)

RAW_BATCH_SIZE = 2000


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
    async def upload_and_register_file(
        db: AsyncSession,
        file: UploadFile,
        tenant_id: str,
        user_id: str,
        dataset_id: str = "ONLINE_RETAIL",
    ) -> DatasetUploadResponse:
        """
        Validates uploaded file, calls sp_init_upload_attempt to acquire fencing token,
        and streams raw records into raw_dataset_uploads with physical line numbers.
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

        if file_size > 50 * 1024 * 1024:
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

        # Step 2: Parse raw rows preserving 1-based source line numbers
        rows_to_insert: List[dict] = []
        if ext == "csv":
            text_stream = io.StringIO(content.decode("utf-8", errors="replace"))
            reader = csv.reader(text_stream)
            header = next(reader, None)
            for line_no, row in enumerate(reader, start=2):  # line 1 is header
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
            # Excel XLSX parsing
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = wb.active
            rows_iter = sheet.iter_rows(values_only=True)
            header = next(rows_iter, None)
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

        # Step 3: Batched insert into raw_dataset_uploads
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

        await db.commit()

        return DatasetUploadResponse(
            upload_id=upload_id,
            dataset_id=dataset_id,
            fencing_token=int(fencing_token),
            file_name=filename,
            file_size_bytes=file_size,
            rows_staged_raw=len(rows_to_insert),
            status="INITIALIZING",
            message=f"Successfully uploaded {len(rows_to_insert):,} raw lines under fencing token {fencing_token}.",
        )

    @staticmethod
    async def process_dataset(
        db: AsyncSession,
        tenant_id: str,
        dataset_id: str,
        upload_id: str,
        fencing_token: int,
    ) -> DatasetProcessResponse:
        """
        Executes Medallion staging (sp_stage_raw_transactions), work transformation (sp_transform_to_work),
        and 3-stage audit reconciliation (sp_validate_and_prepare_manifest).
        """
        params = {
            "tenant_id": tenant_id,
            "dataset_id": dataset_id,
            "upload_id": upload_id,
            "fencing_token": fencing_token,
        }

        try:
            # 1. Staging
            await db.execute(text("CALL sp_stage_raw_transactions(:tenant_id, :dataset_id, :upload_id, :fencing_token);"), params)
            # 2. Work Transformation
            await db.execute(text("CALL sp_transform_to_work(:tenant_id, :dataset_id, :upload_id, :fencing_token);"), params)
            # 3. Validation and Manifest Preparation
            await db.execute(text("CALL sp_validate_and_prepare_manifest(:tenant_id, :dataset_id, :upload_id, :fencing_token);"), params)
            await db.commit()
        except Exception as err:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Medallion pipeline processing failed: {str(err)}",
            )

        # Retrieve prepared manifest results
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
    ) -> DatasetActivateResponse:
        """
        Commits validated work transactions to immutable Silver (sp_commit_work_to_silver)
        and executes atomic swap of Level 3 active version pointer (sp_set_active_dataset_version).
        """
        try:
            # 1. Commit to Silver
            await db.execute(
                text("CALL sp_commit_work_to_silver(:tenant_id, :dataset_id, :upload_id, :fencing_token);"),
                {
                    "tenant_id": tenant_id,
                    "dataset_id": dataset_id,
                    "upload_id": upload_id,
                    "fencing_token": fencing_token,
                },
            )

            # 2. Set Active Version Pointer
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
            await db.commit()
        except Exception as err:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Dataset activation failed: {str(err)}",
            )

        # Retrieve new active version pointer
        active_version = await DatasetService.get_active_version(db, tenant_id, dataset_id)
        return DatasetActivateResponse(
            tenant_id=active_version.tenant_id,
            dataset_id=active_version.dataset_id,
            active_upload_id=active_version.active_upload_id,
            active_fencing_token=active_version.active_fencing_token,
            activated_by_user=active_version.activated_by_user,
            activated_at=active_version.activated_at,
        )
