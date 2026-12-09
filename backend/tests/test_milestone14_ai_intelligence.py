"""Milestone 14 — Production-Grade AI Intelligence Tests."""

from types import SimpleNamespace
import pytest
from fastapi import HTTPException

from backend.app.core.config import settings
from backend.app.schemas.agent import AgentAskRequest, ConversationTurn
from backend.app.services.agent_service import AgentService, clear_agent_snapshot_cache
from backend.app.services.ai_provider_service import AIProviderService, redact_sensitive_text
from backend.tests.test_milestone11_persistence import MockPersistenceDB
from backend.tests.test_milestone13_agent import _mock_bi_responder


def test_provider_status_resolution_and_redaction(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "auto")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIzaSyTestSecretKeyValue1234567890")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-2.0-flash")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)

    st = AIProviderService.get_provider_status()
    assert st["active_provider_mode"] == "GEMINI_API"
    assert st["active_model_id"] == "gemini-2.0-flash"
    assert st["gemini_configured"] is True
    assert "AIzaSy" not in str(st)

    scrubbed = redact_sensitive_text("Failure with key AIzaSyTestSecretKeyValue1234567890 and Bearer sk-abc1234567890123")
    assert "AIzaSyTestSecretKeyValue" not in scrubbed
    assert "sk-abc" not in scrubbed
    assert "[REDACTED]" in scrubbed


@pytest.mark.asyncio
async def test_gemini_integration_uses_header_key_and_multi_turn_context(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIzaSyMockGeminiSecretKey9999999")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-2.0-flash")
    monkeypatch.setattr(settings, "AI_MAX_RETRIES", 0)

    captured = {}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["headers"] = headers or {}
            captured["json"] = json or {}
            return SimpleNamespace(
                status_code=200,
                text="",
                json=lambda: {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": "Gemini synthesis: Net sales reached £8,850,935.44 with a 9.20% return rate."
                                    }
                                ]
                            }
                        }
                    ]
                },
            )

    monkeypatch.setattr("backend.app.services.ai_provider_service.httpx.AsyncClient", FakeAsyncClient)

    res = await AIProviderService.synthesize_response(
        question="Break down net revenue",
        evidence_summary="Net sales £8,850,935.44 and return rate 9.20%.",
        conversation_history=[{"role": "user", "content": "Show overview"}],
    )
    assert res.provider_mode == "GEMINI:gemini-2.0-flash"
    assert res.fallback_triggered is False
    assert "key=" not in captured["url"]
    assert captured["headers"].get("x-goog-api-key") == "AIzaSyMockGeminiSecretKey9999999"
    assert len(captured["json"]["contents"]) == 2
    assert captured["json"]["contents"][0]["role"] == "user"

    eval_res = AIProviderService.evaluate_grounding(
        res.text, ["£8,850,935.44", "9.20%"], res.provider_mode, res.fallback_triggered
    )
    assert eval_res["eval_status"] == "GROUNDED"
    assert eval_res["grounding_score"] == 1.0


@pytest.mark.asyncio
async def test_gemini_rate_limit_triggers_clean_redacted_fallback(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIzaSyRateLimitedKey1234567890")
    monkeypatch.setattr(settings, "AI_MAX_RETRIES", 1)

    calls = {"count": 0}

    class FailingAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, headers=None, json=None):
            calls["count"] += 1
            return SimpleNamespace(
                status_code=429,
                text="Rate limit for key AIzaSyRateLimitedKey1234567890",
                json=lambda: {},
            )

    monkeypatch.setattr("backend.app.services.ai_provider_service.httpx.AsyncClient", FailingAsyncClient)

    res = await AIProviderService.synthesize_response(
        question="Top sales?",
        evidence_summary="Deterministic evidence: £8,850,935.44.",
    )
    assert calls["count"] == 2
    assert res.provider_mode == "DETERMINISTIC_ANALYTICAL_ENGINE"
    assert res.fallback_triggered is True
    assert "AIzaSy" not in (res.fallback_reason or "")
    assert "Deterministic evidence" in res.text


@pytest.mark.asyncio
async def test_multi_turn_conversational_context_and_explainable_ml(monkeypatch):
    clear_agent_snapshot_cache()
    monkeypatch.setattr(settings, "AI_PROVIDER", "deterministic")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)

    saved_queries = []

    def responder(sql, params):
        if "INSERT INTO app_user_activity_logs" in sql:
            if params.get("action_type") == "AGENT_QUERY":
                saved_queries.append(params)
            return []
        if "FROM app_user_activity_logs" in sql and "AGENT_QUERY" in sql:
            return [
                {"details_json": q["details_json"]}
                for q in reversed(saved_queries)
                if q["tenant_id"] == params.get("tenant_id") and q["user_id"] == params.get("user_id")
            ]
        return _mock_bi_responder(sql, params)

    db = MockPersistenceDB(responder)

    first = await AgentService.answer_question(
        db,
        "DEFAULT",
        "usr_analyst",
        "ANALYST",
        AgentAskRequest(question="Which top selling products drive revenue?", conversation_id="CONV_TEST_01"),
    )
    assert first.detected_intent == "PRODUCTS"
    assert first.conversation_id == "CONV_TEST_01"
    assert len(first.reasoning_steps) >= 3
    assert first.evaluation is not None
    assert first.evaluation.eval_status == "GROUNDED"
    assert len(first.suggested_actions) >= 1

    # Follow-up relies cleanly on prior turn context in the same conversation
    follow = await AgentService.answer_question(
        db,
        "DEFAULT",
        "usr_analyst",
        "ANALYST",
        AgentAskRequest(
            question="Can you explain more details on those?",
            conversation_id="CONV_TEST_01",
            conversation_history=[ConversationTurn(role="user", content="Which top selling products drive revenue?")],
        ),
    )
    assert follow.detected_intent == "PRODUCTS"
    assert any("context-resolved" in step for step in follow.reasoning_steps)


@pytest.mark.asyncio
async def test_anomaly_root_cause_investigation_and_not_found(monkeypatch):
    clear_agent_snapshot_cache()
    monkeypatch.setattr(settings, "AI_PROVIDER", "deterministic")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)

    inv_logs = []

    def responder(sql, params):
        if "INSERT INTO app_user_activity_logs" in sql:
            if params.get("action_type") == "AGENT_ANOMALY_INVESTIGATION":
                inv_logs.append(params)
            return []
        if "FROM app_user_activity_logs" in sql and "AGENT_ANOMALY_ACK" in sql:
            return []
        return _mock_bi_responder(sql, params)

    db = MockPersistenceDB(responder)

    inv = await AgentService.investigate_anomaly(
        db, "DEFAULT", "usr_analyst", "ANALYST", "PRODUCT_REFUND:BADSKU"
    )
    assert inv.fingerprint == "PRODUCT_REFUND:BADSKU"
    assert len(inv.hypotheses) >= 2
    assert len(inv.correlated_evidence) >= 2
    assert len(inv.recommended_actions) >= 1
    assert inv.recommended_actions[0].requires_human_approval is True
    assert inv.evaluation is not None
    assert len(inv_logs) == 1

    with pytest.raises(HTTPException) as exc:
        await AgentService.investigate_anomaly(
            db, "DEFAULT", "usr_analyst", "ANALYST", "NON_EXISTENT:9999"
        )
    assert exc.value.status_code == 404
