"""API v1 master router."""

from fastapi import APIRouter
from backend.app.api.v1.endpoints import admin_access, admin_ops, admin_user360, agent, analytics, appsmith_admin, auth, datasets, health, ml, telemetry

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

# Mount Telemetry endpoints (Milestone 20B)
api_router.include_router(telemetry.router, prefix="/telemetry", tags=["Telemetry"])

# Mount Read-Only Admin User 360° Telemetry endpoints (Milestone 20C)
api_router.include_router(admin_user360.router, prefix="/admin/user360", tags=["Admin User 360"])

# Mount Root & Delegated Admin Access Grants endpoints (Milestone 20D)
api_router.include_router(admin_access.router, prefix="/admin/access", tags=["Admin Access Grants"])

# Mount Enterprise Admin Operations endpoints (Milestone 21A)
api_router.include_router(admin_ops.router, prefix="/admin/ops", tags=["Admin Operations"])

# Mount Public Active Announcements endpoint (Milestone 21A)
api_router.include_router(admin_ops.announcements_public_router, prefix="/announcements", tags=["Announcements"])
