"""Milestone 24B — Unit tests for the 5-stage orchestrated lakehouse pipeline DAG."""

import csv
import json
from pathlib import Path

import pytest

from data_engineering.pipeline_dag import run_retail_lakehouse_dag


def _write_sample_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def test_pipeline_dag_end_to_end_reconciles_and_writes_manifest(tmp_path: Path):
    csv_path = tmp_path / "sample.csv"
    lh_root = tmp_path / "lakehouse"
    runs_dir = tmp_path / "runs"

    sample_rows = [
        {
            "invoice_no": "536365",
            "stock_code": "85123A",
            "description": "WHITE HANGING HEART",
            "quantity": 6,
            "invoice_date": "2026-04-10 09:00:00",
            "unit_price": 2.50,
            "customer_id": 17850,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
        },
        {
            "invoice_no": "536366",
            "stock_code": "22423",
            "description": "REGENCY CAKESTAND",
            "quantity": 2,
            "invoice_date": "2026-04-11 11:30:00",
            "unit_price": 12.75,
            "customer_id": 17850,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
        },
    ]
    _write_sample_csv(csv_path, sample_rows)

    res = run_retail_lakehouse_dag(
        input_path=csv_path,
        tenant_id="WS_DAG_TEST",
        lakehouse_root=lh_root,
        runs_dir=runs_dir,
    )

    assert res["status"] == "SUCCEEDED"
    assert len(res["stages"]) == 5
    audit_stage = next(s for s in res["stages"] if s["task"] == "query_lakehouse_audit")
    assert audit_stage["result"]["total_rows"] == 2
    assert audit_stage["result"]["net_revenue"] == 40.5

    manifest_file = Path(res["manifest_path"])
    assert manifest_file.exists()
    loaded = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert loaded["status"] == "SUCCEEDED"


def test_pipeline_dag_retries_transient_error_and_fails_on_bad_contract(tmp_path: Path):
    csv_path = tmp_path / "bad.csv"
    lh_root = tmp_path / "lakehouse"
    runs_dir = tmp_path / "runs"
    _write_sample_csv(
        csv_path,
        [
            {
                "invoice_no": "536365",
                "stock_code": "85123A",
                "description": "ITEM",
                "quantity": 1,
                "invoice_date": "2026-04-10 09:00:00",
                "unit_price": -9.99,  # violates contract numeric_bounds.unit_price.min=0.0
                "customer_id": 17850,
                "country": "United Kingdom",
                "transaction_type": "COMMERCIAL_SALE",
            }
        ],
    )

    # 1. Transient extract failure retries max_retries times (3 attempts total)
    attempts = {"count": 0}

    def _flaky_extract(_p: Path):
        attempts["count"] += 1
        raise IOError("transient storage glitch")

    with pytest.raises(RuntimeError, match="failed after 3 attempts"):
        run_retail_lakehouse_dag(
            input_path=csv_path,
            tenant_id="WS_FLAKY",
            lakehouse_root=lh_root,
            runs_dir=runs_dir,
            max_retries=2,
            backoff_base_s=0.001,
            extract_fn=_flaky_extract,
        )
    assert attempts["count"] == 3

    # 2. Bad contract fails cleanly and writes FAILED manifest
    with pytest.raises(RuntimeError, match="Data contract"):
        run_retail_lakehouse_dag(
            input_path=csv_path,
            tenant_id="WS_BAD",
            lakehouse_root=lh_root,
            runs_dir=runs_dir,
            max_retries=0,
        )
    manifests = list(runs_dir.glob("DAG_*.json"))
    assert any(json.loads(m.read_text(encoding="utf-8"))["status"] == "FAILED" for m in manifests)
