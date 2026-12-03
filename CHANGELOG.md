# Changelog

All notable milestones and verified changes for the **Retail Sales BI Analytics Platform** are documented below.

## [Milestone 10] — Frontend & Backend Integration
- Connected Dataset Management lifecycle (`GET /datasets/active`, `GET /datasets/manifests`, `POST /datasets/upload`, `POST /datasets/process`, `POST /datasets/activate`) in `dashboard/src/components/views/DataManagementViews.tsx`.
- Integrated Preliminary Heuristic Machine Learning Dashboard (`dashboard/src/components/views/MachineLearningViews.tsx`) across 5 views with explicit preliminary heuristic banners.
- Integrated Phase 3 Analytics: Quarantined Exceptions audit table in `dashboard/src/components/tabs/DataQualityTab.tsx` and Market Basket Co-Purchase Affinity UI in `dashboard/src/components/tabs/ProductsTab.tsx`.
- Added `MAX_EXECUTION_TIME(15000)` safety guardrail and clean tenant-context rollback on `/api/v1/analytics/affinity` in `backend/app/api/v1/endpoints/analytics.py`, plus `MAX_EXECUTION_TIME(2000)` + velocity fallback in `backend/app/services/ml_service.py`.
- Verified `105` pytest tests passing, TypeScript `--noEmit` clean, and Vite production build (`2,431` modules).

## [Milestone 9] — FastAPI Backend Completion & ML Readiness
- Implemented Dataset Management endpoints and service (`backend/app/api/v1/endpoints/datasets.py`, `backend/app/services/dataset_service.py`).
- Implemented Preliminary Heuristic ML endpoints and service (`backend/app/api/v1/endpoints/ml.py`, `backend/app/services/ml_service.py`).
- Added `/api/v1/analytics/affinity` and `/api/v1/analytics/exceptions` endpoints and schemas.

## [Milestone 8] — Controlled Gold View Baseline Restoration
- Restored all 10 baseline `v_gold_*` views from Migration 006 (`DEFINER='gold_view_definer'@'localhost'`, `SQL SECURITY DEFINER`).
- Added optimization research & regression test suite (`backend/tests/test_milestone8_optimization.py`, `sql/candidate/`).

## [Milestones 1–7] — Database Foundation, Security, Medallion Pipeline, APIs & Core UI
- Provisioned MySQL 8.4 schema (`app_tenants`, `app_users`, `tenant_user_mapping`, L1–L3 concurrency registries, Raw/Staging/Work/Silver tables, and 10 Gold views).
- Executed initial governed Bronze ingestion (`UPL_LEGACY_BRONZE_001`: 541,909 staged, 541,877 valid Silver, 32 quarantined).
- Built FastAPI authentication/analytics core and React + TypeScript dashboard shell.
