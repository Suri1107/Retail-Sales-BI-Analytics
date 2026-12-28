# ADR-002: Fail-Closed Database Row-Level Security & Least-Privilege `fastapi_app`

- **Status:** Accepted
- **Milestone:** 10 / 16 / 17D
- **Related Artifacts:** `fn_get_effective_tenant()`, `sp_set_app_tenant_context`, `sql/provisioning/`

## Context
Relying solely on application-level `WHERE tenant_id = ...` filters creates a single point of failure: any missed filter or pooled connection reuse could expose cross-tenant customer data.

## Decision
Enforce tenant isolation inside MySQL 8.4 using `SQL SECURITY DEFINER` views gated by `fn_get_effective_tenant()`, initialized per request/session via `sp_set_app_tenant_context`. If the tenant context is unset on a pooled connection, queries fail closed (`Security Violation: Application tenant context unset on pooled connection`). Furthermore, the runtime account `fastapi_app@localhost` holds least-privilege `SELECT`, `INSERT`, `UPDATE`, and `EXECUTE` grants—never `DDL` or `GRANT ALL`.

## Consequences
- **Positive:** Zero cross-tenant leakage even across private customer workspaces (`WS_*`) in the same region, and strong blast-radius containment for runtime credentials.
- **Trade-off:** Database migrations and admin grants must be executed out-of-band by a privileged MySQL account rather than at FastAPI startup.
