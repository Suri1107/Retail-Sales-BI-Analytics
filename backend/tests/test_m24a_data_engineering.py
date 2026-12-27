"""Milestone 24A — Unit tests for migration runner, data quality contracts, and Parquet lakehouse."""

from pathlib import Path

from data_engineering.contract_validator import validate_dataframe_or_rows
from data_engineering.migrate import classify_migrations, scan_migrations
from data_engineering.parquet_exporter import (
    build_hive_partition_path,
    export_transactions_to_lakehouse,
    query_lakehouse_summary,
)


def test_migration_scanner_deterministic_order_and_checksums():
    migs = scan_migrations()
    versions = [m.version for m in migs]
    assert "001" in versions
    assert "010" in versions
    assert "010b" in versions
    assert "014" in versions
    assert versions.index("001") < versions.index("010") < versions.index("010b") < versions.index("014")
    assert all(len(m.sha256) == 64 for m in migs)
    assert all("rollback" not in m.filename.lower() for m in migs)

    # Dry-run classification detects applied vs pending vs drifted without touching DB
    applied_map = {migs[0].version: migs[0].sha256, migs[1].version: "0" * 64}
    classified = classify_migrations(migs, applied_map)
    assert [m.version for m in classified["applied"]] == [migs[0].version]
    assert [m.version for m in classified["drifted"]] == [migs[1].version]
    assert len(classified["pending"]) == len(migs) - 2


def test_data_contract_passes_clean_and_catches_drift_nulls_and_negative_price():
    clean_rows = [
        {
            "invoice_no": "536365",
            "stock_code": "85123A",
            "description": "WHITE HANGING HEART",
            "quantity": 6,
            "invoice_date": "2010-12-01 08:26:00",
            "unit_price": 2.55,
            "customer_id": 17850,
            "country": "United Kingdom",
            "transaction_type": "COMMERCIAL_SALE",
        }
    ]
    ok_report = validate_dataframe_or_rows(clean_rows)
    assert ok_report.passed is True
    assert ok_report.pass_rate_pct == 100.0
    assert ok_report.schema_drift_missing == []

    # Missing column (schema drift)
    drift_rows = [{k: v for k, v in clean_rows[0].items() if k != "stock_code"}]
    drift_report = validate_dataframe_or_rows(drift_rows)
    assert drift_report.passed is False
    assert "stock_code" in drift_report.schema_drift_missing

    # High null rate + negative unit_price
    bad_rows = [
        {**clean_rows[0], "country": None, "unit_price": -4.50},
        {**clean_rows[0], "country": None, "unit_price": 3.00},
    ]
    bad_report = validate_dataframe_or_rows(bad_rows)
    assert bad_report.passed is False
    assert "country" in bad_report.null_rate_violations
    assert any("unit_price=-4.5" in err for err in bad_report.range_violations)


def test_hive_partition_path_and_lakehouse_export_roundtrip(tmp_path: Path):
    p = build_hive_partition_path(tmp_path, "TENANT_DEFAULT", 2026, 3)
    norm = p.as_posix()
    assert norm.endswith("tenant_id=TENANT_DEFAULT/year=2026/month=03/part-000.parquet")

    rows = [
        {
            "invoice_no": "536365",
            "stock_code": "85123A",
            "quantity": 4,
            "unit_price": 2.5,
            "invoice_date": "2026-03-15 10:00:00",
        }
    ]
    exp = export_transactions_to_lakehouse(rows, "WS_TEST", lakehouse_root=tmp_path)
    assert exp["partitions_written"] == 1
    assert exp["rows_exported"] == 1

    summary = query_lakehouse_summary(lakehouse_root=tmp_path)
    assert summary["total_rows"] == 1
    assert summary["net_revenue"] == 10.0
    assert summary["partition_count"] == 1
