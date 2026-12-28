# Architecture Decision Records (ADRs)

This directory documents key data engineering, database security, and analytical performance decisions for the **Retail Sales BI Analytics Platform**.

| ADR | Title | Status | Scope |
|---|---|---|---|
| [ADR-001](file:///d:/Antigravity%20Projects/Retail-Sales-BI-Analytics/docs/adr/ADR-001-gold-preaggregation-tables.md) | Indexed Gold Pre-Aggregation Tables (`gold_agg_*` + `010b` View Switch) | Accepted | Analytical Query Latency (`66–70s -> 11.8–638.7 ms`) |
| [ADR-002](file:///d:/Antigravity%20Projects/Retail-Sales-BI-Analytics/docs/adr/ADR-002-fail-closed-db-rls.md) | Fail-Closed Database Row-Level Security & Least-Privilege `fastapi_app` | Accepted | Multi-Tenant Isolation (`fn_get_effective_tenant()`) |
| [ADR-003](file:///d:/Antigravity%20Projects/Retail-Sales-BI-Analytics/docs/adr/ADR-003-sha256-quarantine-isolation.md) | 11-Field SHA-256 Fingerprinting & Quarantine Isolation | Accepted | Medallion Data Quality (`541,877` Silver / `32` Quarantined) |
| [ADR-004](file:///d:/Antigravity%20Projects/Retail-Sales-BI-Analytics/docs/adr/ADR-004-chunked-resumable-affinity.md) | Decoupled Resumable Chunked SKU Co-Purchase Affinity | Accepted | Activation Stability (`sp_refresh_tenant_affinity_chunk`) |
| [ADR-005](file:///d:/Antigravity%20Projects/Retail-Sales-BI-Analytics/docs/adr/ADR-005-hive-parquet-duckdb-lakehouse.md) | Hive-Partitioned Parquet + DuckDB Lakehouse & Data Contracts | Accepted | Lakehouse Exports (`data_engineering/`) |
