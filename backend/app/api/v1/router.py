"""API v1 master router."""

from fastapi import APIRouter
from backend.app.api.v1.endpoints import agent, analytics, appsmith_admin, auth, datasets, health, ml

api_router = APIRouter()

# Mount health checks
api_router.include_router(health.router, tags=["Health"])

# Mount authentication endpoints
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])

# Mount Gold BI Analytics endpoints
api_router.include_router(analytics.router, prefix="/analytics", tags=["Gold Analytics"])

# Mount Dataset Ingestion & Lifecycle endpoints
api_router.include_router(datasets.router, prefix="/datasets", tags=["Dataset Management"])

# Mount Machine Learning prediction endpoints
api_router.include_router(ml.router, prefix="/ml", tags=["Machine Learning"])

# Mount Agentic AI Intelligence Layer endpoints
api_router.include_router(agent.router, prefix="/agent", tags=["Agentic AI"])

# Mount Private Platform Owner Appsmith Administration endpoints (Read-Only)
api_router.include_router(appsmith_admin.router, prefix="/admin/appsmith", tags=["Appsmith Admin"])
