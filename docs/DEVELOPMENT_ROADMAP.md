# Development Roadmap

## Completed Foundation (Milestones 1–10)
- [x] **M1–M4:** Multi-tenant MySQL 8.4 Medallion schema, L1–L3 concurrency registries, stored procedures, least-privilege principals, and 10 Gold views.
- [x] **M5–M7:** FastAPI analytics & auth backend, React + TypeScript dashboard, and governed initial Bronze ingestion (`541,909` staged -> `541,877` Silver / `32` quarantined).
- [x] **M8:** Gold optimization benchmarking & controlled restoration to verified Migration 006 baseline.
- [x] **M9–M10:** Dataset management APIs & UI, preliminary heuristic ML APIs & dashboard, Phase 3 analytics integration, and end-to-end verification (`105` tests + production build).

## Upcoming Milestones (Requires Explicit Approval Where Database/Schema Changes Apply)
- **M11 — Persistence & Audit Trail Enhancements:**
  - Update `app_users.last_login_at` upon successful authentication.
  - Add MySQL persistence tables for user activity/HTTP audit logs, saved dashboard preferences, generated report manifests, and ML prediction history.
  - Optional encrypted/hash-verified archival storage strategy for uploaded CSV/XLSX source files.
- **M12 — Approved Gold View Query Optimization:**
  - Execute controlled deployment of candidate view optimizations (`sql/candidate/006_optimized_gold_views.sql`) with parity & latency verification (especially resolving `v_gold_product_affinity` latency).
- **M13 — Trained ML Model Pipeline & Artifact Registry:**
  - Offline training/evaluation pipelines (leakage-checked time-series split, clustering, propensity, market-basket association rules).
  - Model version registry table in `retail_sales_db` and local/object artifact storage (`.joblib`/`.onnx` excluded from Git, metadata tracked).
- **M14 — Production Deployment Hardening:**
  - Containerization / process supervision, structured JSON file logging, and CI test automation.
