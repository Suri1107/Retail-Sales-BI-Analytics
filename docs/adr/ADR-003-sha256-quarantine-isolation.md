# ADR-003: 11-Field SHA-256 Fingerprinting & Quarantine Isolation

- **Status:** Accepted
- **Milestone:** 2 / 11 / 24
- **Related Artifacts:** `retail_transactions`, `silver_retail_transactions`, `quarantine_retail_transactions`

## Context
Retail transactional uploads contain duplicate lines, missing customer/product identifiers, and invalid pricing or quantities. Dropping bad rows silently breaks auditability, while loading them into Silver corrupts revenue and customer KPIs.

## Decision
Compute an **11-field SHA-256 fingerprint** for deterministic deduplication and route every incoming Bronze record (`541,909` baseline rows) through validation rules: valid records promote to `silver_retail_transactions` (`541,877` rows), while invalid records are isolated into `quarantine_retail_transactions` (`32` rows) with explicit anomaly reasons.

## Consequences
- **Positive:** Full Bronze-to-Silver + Quarantine reconciliation (`541,877 + 32 = 541,909`), zero silent data loss, and transparent Data Quality Audit metrics.
- **Trade-off:** Requires maintaining quarantine inspection views and per-dataset snapshot counts.
