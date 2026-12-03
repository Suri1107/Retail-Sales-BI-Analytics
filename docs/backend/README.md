# Backend FastAPI Reference

Source root: `backend/app/`.

- **Core:** `core/config.py` (Pydantic Settings, `surajdb` validator), `core/database.py` (async SQLAlchemy pool), `core/security.py` (Argon2id + HS256 JWT + SHA-256 fingerprint helpers)
- **Dependencies:** `api/deps.py` (`get_current_active_user`, `require_roles`, `get_tenant_db_session`)
- **Endpoints (`api/v1/endpoints/`):**
  - `health.py`: `GET /api/v1/health`
  - `auth.py`: `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
  - `analytics.py`: `/overview`, `/daily`, `/monthly`, `/products`, `/customers`, `/countries`, `/cancellations`, `/data-quality`, `/affinity`, `/exceptions`
  - `datasets.py`: `/active`, `/manifests`, `/upload`, `/process`, `/activate`
  - `ml.py`: `/segmentation`, `/forecast`, `/purchase-prediction`, `/recommendations`
- **Services (`services/`):** `dataset_service.py`, `ml_service.py`
- **Tests (`backend/tests/`):** 105 pytest unit & integration tests.
