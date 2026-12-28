# ADR-005: Hive-Partitioned Parquet + DuckDB Lakehouse & Declarative Contracts

- **Status:** Accepted
- **Milestone:** 24A / 24B
- **Related Artifacts:** `data_engineering/contract_validator.py`, `data_engineering/parquet_exporter.py`, `data_engineering/pipeline_dag.py`

## Context
While MySQL 8.4 serves operational OLTP and indexed Gold BI views, analytical lakehouse workflows require portable columnar storage, schema-drift enforcement before ingestion, and reproducible DAG orchestration without adding heavy cluster dependencies.

## Decision
Add a pure-Python `data_engineering/` layer alongside MySQL 8.4:
1. Declarative JSON data contracts (`retail_transactions_v1.json`) validating required columns, null rates, and numeric bounds.
2. Hive-partitioned Parquet exports (`tenant_id=.../year=.../month=.../`) queryable via DuckDB, with automatic CSV/JSONL fallback when optional `pyarrow`/`duckdb` wheels are absent.
3. A 5-stage deterministic DAG (`pipeline_dag.py`) with retries, exponential backoff, and JSON run manifests.

## Consequences
- **Positive:** Zero-copy analytical querying via DuckDB, early schema-drift detection, and portable lakehouse artifacts with zero mandatory runtime overhead on FastAPI.
- **Trade-off:** Lakehouse exports are triggered via CLI/DAG runs and remain decoupled from live MySQL transactional writes.
