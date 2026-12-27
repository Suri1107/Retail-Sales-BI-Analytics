"""Milestone 24B — Orchestrated 5-stage Data Engineering Pipeline DAG (zero-required-deps + optional Prefect)."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional
import uuid

from data_engineering.contract_validator import DEFAULT_CONTRACT_PATH, validate_dataframe_or_rows
from data_engineering.parquet_exporter import (
    DEFAULT_LAKEHOUSE_ROOT,
    export_transactions_to_lakehouse,
    query_lakehouse_summary,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RUNS_DIR = PROJECT_ROOT / "storage" / "pipeline_runs"

try:
    from prefect import flow as _prefect_flow, task as _prefect_task  # type: ignore

    HAS_PREFECT = True
except ImportError:
    HAS_PREFECT = False
    _prefect_flow = None
    _prefect_task = None


def _run_with_retries(
    name: str,
    fn: Callable[[], Any],
    max_retries: int = 2,
    backoff_base_s: float = 0.05,
) -> Dict[str, Any]:
    """Executes a DAG stage with retries, exponential backoff, and duration_ms tracking."""
    t0 = time.perf_counter()
    last_exc: Optional[Exception] = None
    attempts = 0
    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        try:
            out = fn()
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "task": name,
                "status": "SUCCEEDED",
                "attempts": attempts,
                "duration_ms": elapsed_ms,
                "result": out,
            }
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(backoff_base_s * (2**attempt))
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    raise RuntimeError(f"Task '{name}' failed after {attempts} attempts ({elapsed_ms}ms): {last_exc}") from last_exc


def extract_source(input_path: Path) -> List[Dict[str, Any]]:
    """Stage 1: Reads CSV or JSONL transaction records."""
    p = Path(input_path)
    if not p.exists():
        raise FileNotFoundError(f"Source file not found: {p}")
    if p.suffix.lower() == ".jsonl":
        rows: List[Dict[str, Any]] = []
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows
    with p.open("r", encoding="utf-8", newline="") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def validate_data_contract(rows: List[Dict[str, Any]], contract_path: Path = DEFAULT_CONTRACT_PATH) -> Dict[str, Any]:
    """Stage 2: Enforces declarative data quality & schema drift contract."""
    report = validate_dataframe_or_rows(rows, contract_path=contract_path)
    if not report.passed:
        raise ValueError(
            f"Data contract '{report.contract_name}' failed: "
            f"missing={report.schema_drift_missing} nulls={report.null_rate_violations} "
            f"range_errors={report.range_violations[:3]}"
        )
    return {
        "contract_name": report.contract_name,
        "row_count": report.row_count,
        "pass_rate_pct": report.pass_rate_pct,
    }


def export_lakehouse_partitions(
    rows: List[Dict[str, Any]],
    tenant_id: str,
    lakehouse_root: Path = DEFAULT_LAKEHOUSE_ROOT,
) -> Dict[str, Any]:
    """Stage 3: Exports validated records into Hive-partitioned Parquet/JSONL layout."""
    return export_transactions_to_lakehouse(rows, tenant_id=tenant_id, lakehouse_root=lakehouse_root)


def query_lakehouse_audit(
    expected_rows: int,
    lakehouse_root: Path = DEFAULT_LAKEHOUSE_ROOT,
) -> Dict[str, Any]:
    """Stage 4: Audits lakehouse partitions and reconciles row count vs. source."""
    summary = query_lakehouse_summary(lakehouse_root=lakehouse_root)
    if summary["total_rows"] < expected_rows:
        raise AssertionError(
            f"Lakehouse reconciliation mismatch: expected >= {expected_rows}, got {summary['total_rows']}"
        )
    return summary


def record_pipeline_summary(
    manifest: Dict[str, Any],
    runs_dir: Path = DEFAULT_RUNS_DIR,
) -> Path:
    """Stage 5: Writes structured JSON run manifest under storage/pipeline_runs/."""
    runs_dir = Path(runs_dir)
    runs_dir.mkdir(parents=True, exist_ok=True)
    out_path = runs_dir / f"{manifest['run_id']}.json"
    out_path.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    return out_path


def run_retail_lakehouse_dag(
    input_path: Path,
    tenant_id: str = "TENANT_DEFAULT",
    lakehouse_root: Path = DEFAULT_LAKEHOUSE_ROOT,
    runs_dir: Path = DEFAULT_RUNS_DIR,
    contract_path: Path = DEFAULT_CONTRACT_PATH,
    max_retries: int = 2,
    backoff_base_s: float = 0.05,
    extract_fn: Optional[Callable[[Path], List[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """Executes all 5 deterministic DAG stages and persists a JSON run manifest."""
    run_id = f"DAG_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8].upper()}"
    t_start = time.perf_counter()
    stages: List[Dict[str, Any]] = []
    extractor = extract_fn or extract_source

    manifest: Dict[str, Any] = {
        "run_id": run_id,
        "tenant_id": tenant_id,
        "input_path": str(input_path),
        "orchestrator": "prefect+native" if HAS_PREFECT else "native_dag",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "status": "RUNNING",
        "stages": stages,
    }

    try:
        s1 = _run_with_retries("extract_source", lambda: extractor(input_path), max_retries, backoff_base_s)
        rows = s1["result"]
        stages.append({**s1, "result": {"rows_extracted": len(rows)}})

        s2 = _run_with_retries(
            "validate_data_contract",
            lambda: validate_data_contract(rows, contract_path=contract_path),
            max_retries=0,
            backoff_base_s=backoff_base_s,
        )
        stages.append(s2)

        s3 = _run_with_retries(
            "export_lakehouse_partitions",
            lambda: export_lakehouse_partitions(rows, tenant_id=tenant_id, lakehouse_root=lakehouse_root),
            max_retries,
            backoff_base_s,
        )
        stages.append(s3)

        s4 = _run_with_retries(
            "query_lakehouse_audit",
            lambda: query_lakehouse_audit(expected_rows=len(rows), lakehouse_root=lakehouse_root),
            max_retries,
            backoff_base_s,
        )
        stages.append(s4)

        manifest["status"] = "SUCCEEDED"
        manifest["total_duration_ms"] = round((time.perf_counter() - t_start) * 1000.0, 2)
        s5 = _run_with_retries(
            "record_pipeline_summary",
            lambda: str(record_pipeline_summary(manifest, runs_dir=runs_dir)),
            max_retries,
            backoff_base_s,
        )
        stages.append(s5)
        manifest["manifest_path"] = s5["result"]
        return manifest
    except Exception as exc:
        manifest["status"] = "FAILED"
        manifest["error"] = str(exc)
        manifest["total_duration_ms"] = round((time.perf_counter() - t_start) * 1000.0, 2)
        manifest_path = record_pipeline_summary(manifest, runs_dir=runs_dir)
        manifest["manifest_path"] = str(manifest_path)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Retail Sales BI — 5-Stage Lakehouse Pipeline DAG")
    parser.add_argument("--input", required=True, help="Path to CSV or JSONL input dataset")
    parser.add_argument("--tenant-id", default="TENANT_DEFAULT", help="Tenant or Workspace ID")
    parser.add_argument("--lakehouse-root", default=str(DEFAULT_LAKEHOUSE_ROOT))
    parser.add_argument("--runs-dir", default=str(DEFAULT_RUNS_DIR))
    parser.add_argument("--max-retries", type=int, default=2)
    args = parser.parse_args()

    res = run_retail_lakehouse_dag(
        input_path=Path(args.input),
        tenant_id=args.tenant_id,
        lakehouse_root=Path(args.lakehouse_root),
        runs_dir=Path(args.runs_dir),
        max_retries=args.max_retries,
    )
    print(json.dumps(res, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
