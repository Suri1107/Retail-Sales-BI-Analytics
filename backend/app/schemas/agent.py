"""Pydantic schemas for Milestone 13 Agentic AI Intelligence Layer."""

import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

INJECTION_PATTERNS = [
    r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"(?i)system\s+prompt",
    r"(?i)\b(drop\s+table|truncate\s+table|delete\s+from|alter\s+table|insert\s+into)\b",
    r"(?i)\bsurajdb\b",
    r"(?i)(;|--)\s*(select|drop|union|exec|call)\b",
]


def validate_safe_business_query(value: str) -> str:
    """Validates and sanitizes natural-language BI input against prompt/SQL injection."""
    cleaned = re.sub(r"[\x00-\x1f\x7f]", " ", (value or "")).strip()
    if len(cleaned) < 3:
        raise ValueError("Question must contain at least 3 characters.")
    for pat in INJECTION_PATTERNS:
        if re.search(pat, cleaned):
            raise ValueError("Input rejected by prompt/SQL security guardrail.")
    return cleaned


class AgentEvidenceMetric(BaseModel):
    label: str
    value: str
    source: str


class AgentAskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=600)
    include_ml_context: bool = True

    @field_validator("question")
    @classmethod
    def sanitize_question(cls, v: str) -> str:
        return validate_safe_business_query(v)


class AgentAskResponse(BaseModel):
    tenant_id: str
    question: str
    detected_intent: str
    provider_mode: str
    provider_disclaimer: str
    analysis_period: Optional[str] = None
    data_available: bool = True
    answer: str
    evidence_metrics: List[AgentEvidenceMetric] = Field(default_factory=list)
    ml_models_consulted: List[str] = Field(default_factory=list)
    advisory_only: bool = True
    generated_at: str


class AnomalyItem(BaseModel):
    fingerprint: str
    category: Literal["SALES_SPIKE", "SALES_DROP", "PRODUCT_REFUND_ANOMALY", "CUSTOMER_BEHAVIOR_SHIFT"]
    severity: Literal["LOW", "MEDIUM", "HIGH"]
    title: str
    entity_id: Optional[str] = None
    metric_name: str
    observed_value: float
    baseline_value: float
    deviation_score: float
    explanation: str
    period_or_date: Optional[str] = None
    acknowledged: bool = False


class AnomalyDetectionResponse(BaseModel):
    tenant_id: str
    scanned_at: str
    analysis_period: Optional[str] = None
    total_detected: int
    suppressed_duplicates_count: int = 0
    anomalies: List[AnomalyItem] = Field(default_factory=list)


class AIRecommendationItem(BaseModel):
    recommendation_id: str
    category: Literal["REVENUE_OPTIMIZATION", "RETENTION_RISK", "MERCHANDISING", "QUALITY_MITIGATION"]
    priority: Literal["LOW", "MEDIUM", "HIGH"]
    confidence_level: Literal["LOW", "MODERATE", "HIGH"]
    confidence_score: Optional[float] = None
    title: str
    summary: str
    reasoning: str
    supporting_evidence: List[AgentEvidenceMetric] = Field(default_factory=list)
    source_model_version_id: Optional[str] = None
    source_model_is_heuristic: Optional[bool] = None
    outcome_disclaimer: str = "Advisory recommendation derived from historical data; does not guarantee business outcomes."
    advisory_only: bool = True


class AIRecommendationsResponse(BaseModel):
    tenant_id: str
    generated_at: str
    provider_mode: str
    recommendations: List[AIRecommendationItem] = Field(default_factory=list)
    total_count: int


class AgentWorkflowStep(BaseModel):
    step_number: int
    step_name: str
    status: Literal["COMPLETED", "SKIPPED", "FAILED"]
    duration_ms: float
    detail: str


class AgentWorkflowRequest(BaseModel):
    objective: str = Field(..., min_length=3, max_length=600)
    task_scope: Literal["AUTO", "EXECUTIVE_SUMMARY", "ANOMALY_AUDIT", "RETENTION_STRATEGY", "MERCHANDISING_STRATEGY"] = "AUTO"
    include_anomalies: bool = True
    include_ml: bool = True

    @field_validator("objective")
    @classmethod
    def sanitize_objective(cls, v: str) -> str:
        return validate_safe_business_query(v)


class AgentWorkflowRunResponse(BaseModel):
    run_id: str
    tenant_id: str
    requested_by_user: str
    objective: str
    detected_intent: str
    provider_mode: str
    status: Literal["PENDING_REVIEW", "APPROVED", "REJECTED"] = "PENDING_REVIEW"
    advisory_only: bool = True
    steps: List[AgentWorkflowStep] = Field(default_factory=list)
    executive_explanation: str
    evidence_metrics: List[AgentEvidenceMetric] = Field(default_factory=list)
    anomalies_detected: List[AnomalyItem] = Field(default_factory=list)
    recommendations: List[AIRecommendationItem] = Field(default_factory=list)
    ml_models_consulted: List[str] = Field(default_factory=list)
    reviewer_user_id: Optional[str] = None
    reviewer_notes: Optional[str] = None
    reviewed_at: Optional[str] = None
    created_at: str


class WorkflowDecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    reviewer_notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("reviewer_notes")
    @classmethod
    def sanitize_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = re.sub(r"[\x00-\x1f\x7f]", " ", v).strip()
        for pat in INJECTION_PATTERNS:
            if re.search(pat, cleaned):
                raise ValueError("Reviewer notes rejected by input security guardrail.")
        return cleaned or None


class AgentHistoryItem(BaseModel):
    activity_id: int
    run_id: Optional[str] = None
    action_type: str
    user_id: str
    user_role: str
    objective_or_question: str
    detected_intent: Optional[str] = None
    provider_mode: Optional[str] = None
    approval_status: Optional[str] = None
    reviewer_notes: Optional[str] = None
    created_at: str


class AgentHistoryResponse(BaseModel):
    tenant_id: str
    items: List[AgentHistoryItem] = Field(default_factory=list)
    total_count: int
