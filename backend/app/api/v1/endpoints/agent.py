"""FastAPI endpoints for Milestone 13 Agentic AI Intelligence Layer."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_active_user, get_tenant_db_session, require_roles
from backend.app.core.cache import analytics_cache, is_cacheable_db_session
from backend.app.core.security import TokenPayload
from backend.app.schemas.agent import (
    AgentAskRequest,
    AgentAskResponse,
    AgentHistoryResponse,
    AgentWorkflowRequest,
    AgentWorkflowRunResponse,
    AIProviderStatusResponse,
    AIRecommendationsResponse,
    AnomalyDetectionResponse,
    AnomalyInvestigationResponse,
    WorkflowDecisionRequest,
)
from backend.app.services.agent_service import AgentService
from backend.app.services.ai_provider_service import AIProviderService

router = APIRouter()


@router.get("/provider/status", response_model=AIProviderStatusResponse, summary="Inspect Configured AI Provider Status")
async def get_ai_provider_status(
    current_user: TokenPayload = Depends(get_current_active_user),
):
    """Returns safe non-secret configuration and active mode for the AI intelligence layer."""
    return AIProviderService.get_provider_status()


@router.post("/ask", response_model=AgentAskResponse, summary="AI Business Intelligence Assistant Query")
async def ask_bi_assistant(
    payload: AgentAskRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Answers natural-language BI questions strictly from tenant-scoped Gold views & active ML models."""
    from backend.app.services.admin_ops_service import enforce_workspace_quota, record_user_action

    await enforce_workspace_quota(db, current_user.sub, current_user.tenant_id, check_upload=False)
    res = await AgentService.answer_question(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        user_role=current_user.role,
        payload=payload,
    )
    try:
        await record_user_action(
            db,
            user_id=current_user.sub,
            tenant_id=current_user.tenant_id,
            action_type="AI_QUERY",
            target_ref=payload.question[:120],
        )
        await db.commit()
    except Exception:
        try:
            await db.rollback()
        except Exception:
            pass
    return res


@router.get("/anomalies", response_model=AnomalyDetectionResponse, summary="Detect Business & Data Anomalies")
async def get_business_anomalies(
    include_acknowledged: bool = Query(default=False, description="Include previously acknowledged anomalies"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Detects sales spikes/drops, abnormal SKU refunds, and customer behavior shifts with duplicate suppression."""
    if is_cacheable_db_session(db):
        return await analytics_cache.get_or_compute(
            current_user.tenant_id,
            "ai_anomalies",
            str(include_acknowledged),
            lambda: AgentService.detect_anomalies(
                db=db,
                tenant_id=current_user.tenant_id,
                user_id=current_user.sub,
                user_role=current_user.role,
                include_acknowledged=include_acknowledged,
            ),
        )
    return await AgentService.detect_anomalies(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        user_role=current_user.role,
        include_acknowledged=include_acknowledged,
    )


@router.post("/anomalies/{fingerprint}/acknowledge", summary="Acknowledge & Suppress Duplicate Anomaly")
async def acknowledge_anomaly(
    fingerprint: str,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Marks an anomaly fingerprint as acknowledged so repeated scans avoid duplicate alerts."""
    res = await AgentService.acknowledge_anomaly(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        user_role=current_user.role,
        fingerprint=fingerprint,
    )
    analytics_cache.invalidate_tenant(current_user.tenant_id)
    return res


@router.post(
    "/anomalies/{fingerprint}/investigate",
    response_model=AnomalyInvestigationResponse,
    summary="Root-Cause Investigation for Detected Anomaly",
)
async def investigate_anomaly(
    fingerprint: str,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Correlates an anomaly across Gold views and active ML models to explain probable root causes."""
    return await AgentService.investigate_anomaly(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        user_role=current_user.role,
        fingerprint=fingerprint,
    )


@router.get("/recommendations", response_model=AIRecommendationsResponse, summary="Generate Evidence-Backed Advisory Recommendations")
async def get_ai_recommendations(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Synthesizes advisory recommendations from active ML models, Gold views, and anomaly detections."""
    if is_cacheable_db_session(db):
        return await analytics_cache.get_or_compute(
            current_user.tenant_id,
            "ai_recommendations",
            "default",
            lambda: AgentService.generate_recommendations(
                db=db,
                tenant_id=current_user.tenant_id,
                user_id=current_user.sub,
                user_role=current_user.role,
            ),
        )
    return await AgentService.generate_recommendations(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        user_role=current_user.role,
    )


@router.post("/workflows/run", response_model=AgentWorkflowRunResponse, summary="Execute Controlled 8-Step Agentic Workflow")
async def run_agentic_workflow(
    payload: AgentWorkflowRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Runs the 8-step Agentic workflow and stages advisory output for explicit human approval."""
    return await AgentService.run_workflow(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        user_role=current_user.role,
        payload=payload,
    )


@router.post(
    "/workflows/{run_id}/decision",
    dependencies=[Depends(require_roles(["ADMIN", "TENANT_ADMIN", "ANALYST"]))],
    summary="Submit Human Approval Decision for Agent Workflow",
)
async def decide_workflow_run(
    run_id: str,
    payload: WorkflowDecisionRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Records explicit human approval or rejection for a staged advisory workflow run."""
    return await AgentService.record_workflow_decision(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        user_role=current_user.role,
        run_id=run_id,
        payload=payload,
    )


@router.get("/history", response_model=AgentHistoryResponse, summary="List Agentic AI Execution & Approval History")
async def list_agent_history(
    limit: int = Query(default=40, ge=1, le=200),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns tenant-scoped audit history of AI assistant queries, anomaly scans, workflows, and approvals."""
    return await AgentService.list_history(db=db, tenant_id=current_user.tenant_id, limit=limit)
