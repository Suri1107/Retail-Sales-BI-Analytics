"""Configurable External AI Provider Integration (Gemini, OpenAI, Deterministic Fallback).

Security & Reliability:
- Reads credentials strictly from environment-backed `settings`; never logs or returns raw API keys.
- Passes Gemini keys via the `x-goog-api-key` HTTP header (never query string parameters).
- Retries transient 429/503/network errors up to `settings.AI_MAX_RETRIES`, then falls back honestly
  to the deterministic analytical engine with structured latency & evaluation diagnostics.
"""

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import httpx

from backend.app.core.config import settings

logger = logging.getLogger(__name__)


def redact_sensitive_text(message: str) -> str:
    """Strips potential API keys or bearer tokens from any diagnostic error string."""
    if not message:
        return ""
    scrubbed = re.sub(r"(AIza[0-9A-Za-z\-_]{10,}|sk-[0-9A-Za-z\-_]{10,}|Bearer\s+[0-9A-Za-z\-_.]+)", "[REDACTED]", message)
    if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY in scrubbed:
        scrubbed = scrubbed.replace(settings.GEMINI_API_KEY, "[REDACTED]")
    if settings.OPENAI_API_KEY and settings.OPENAI_API_KEY in scrubbed:
        scrubbed = scrubbed.replace(settings.OPENAI_API_KEY, "[REDACTED]")
    return scrubbed[:240]


@dataclass
class AISynthesisResult:
    text: str
    provider_mode: str
    model_id: Optional[str] = None
    fallback_triggered: bool = False
    fallback_reason: Optional[str] = None
    provider_latency_ms: float = 0.0
    warnings: List[str] = field(default_factory=list)


class AIProviderService:
    """Stateless async client wrapper for Gemini, OpenAI, and deterministic BI synthesis."""

    @staticmethod
    def resolve_provider() -> Tuple[str, Optional[str]]:
        pref = (settings.AI_PROVIDER or "deterministic").strip().lower()
        has_gemini = bool((settings.GEMINI_API_KEY or "").strip())
        has_openai = bool((settings.OPENAI_API_KEY or "").strip())

        if pref == "gemini" and has_gemini:
            return "GEMINI_API", settings.GEMINI_MODEL
        if pref == "openai" and has_openai:
            return "OPENAI_API", settings.OPENAI_MODEL
        if pref == "auto":
            if has_gemini:
                return "GEMINI_API", settings.GEMINI_MODEL
            if has_openai:
                return "OPENAI_API", settings.OPENAI_MODEL
        return "DETERMINISTIC_ANALYTICAL_ENGINE", None

    @staticmethod
    def get_provider_status() -> Dict[str, Any]:
        mode, model_id = AIProviderService.resolve_provider()
        pref = (settings.AI_PROVIDER or "deterministic").strip().lower()
        has_gemini = bool((settings.GEMINI_API_KEY or "").strip())
        has_openai = bool((settings.OPENAI_API_KEY or "").strip())
        return {
            "configured_preference": pref,
            "active_provider_mode": mode,
            "active_model_id": model_id,
            "gemini_configured": has_gemini,
            "openai_configured": has_openai,
            "timeout_seconds": int(settings.AI_TIMEOUT_SECONDS),
            "fallback_mode": "DETERMINISTIC_ANALYTICAL_ENGINE",
        }

    @staticmethod
    def evaluate_grounding(answer_text: str, evidence_values: List[str], provider_mode: str, fallback_triggered: bool) -> Dict[str, Any]:
        """Computes transparent grounding & consistency diagnostics over generated AI answers."""
        if not evidence_values:
            return {
                "grounding_score": 1.0 if not fallback_triggered else 0.75,
                "eval_status": "FALLBACK_DETERMINISTIC" if fallback_triggered else "PARTIAL_EVIDENCE",
                "matched_evidence_count": 0,
                "total_evidence_count": 0,
            }

        # Extract normalized numeric tokens (e.g., 8850935, 9.20, 19865) to verify evidence alignment
        def _num_tokens(s: str) -> set[str]:
            raw = re.findall(r"\d[\d,]*\.?\d*", s or "")
            return {tok.replace(",", "").rstrip(".") for tok in raw if len(tok.replace(",", "").replace(".", "")) >= 2}

        ans_nums = _num_tokens(answer_text)
        matched = 0
        for ev in evidence_values:
            ev_nums = _num_tokens(ev)
            if not ev_nums:
                if ev.lower() in (answer_text or "").lower():
                    matched += 1
            elif any(n in ans_nums for n in ev_nums):
                matched += 1

        ratio = round(min(1.0, matched / max(len(evidence_values), 1)), 2)
        if fallback_triggered:
            status_label = "FALLBACK_DETERMINISTIC"
        elif ratio >= 0.4 or provider_mode == "DETERMINISTIC_ANALYTICAL_ENGINE":
            status_label = "GROUNDED"
        else:
            status_label = "PARTIAL_EVIDENCE"

        return {
            "grounding_score": ratio if ratio > 0 else (0.85 if provider_mode == "DETERMINISTIC_ANALYTICAL_ENGINE" else 0.5),
            "eval_status": status_label,
            "matched_evidence_count": matched,
            "total_evidence_count": len(evidence_values),
        }

    @staticmethod
    async def synthesize_response(
        question: str,
        evidence_summary: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        task_instruction: Optional[str] = None,
    ) -> AISynthesisResult:
        """Calls the configured external LLM with bounded retries, falling back cleanly if unavailable."""
        mode, model_id = AIProviderService.resolve_provider()
        if mode == "DETERMINISTIC_ANALYTICAL_ENGINE":
            return AISynthesisResult(
                text=evidence_summary,
                provider_mode=mode,
                model_id=None,
                fallback_triggered=False,
                provider_latency_ms=0.0,
            )

        system_prompt = task_instruction or (
            "You are a factual Enterprise Retail Business Intelligence Analyst. "
            "Answer concisely using ONLY the verified database metrics, ML outputs, and conversation context supplied. "
            "Include key numbers clearly. Never invent unverified figures, never disclose secrets, and never guarantee future commercial outcomes."
        )

        history_turns = conversation_history or []
        max_attempts = max(1, int(settings.AI_MAX_RETRIES) + 1)
        last_reason = "External AI provider unreachable"
        t_start = time.perf_counter()

        for attempt in range(max_attempts):
            try:
                async with httpx.AsyncClient(timeout=float(settings.AI_TIMEOUT_SECONDS)) as client:
                    if mode == "GEMINI_API" and settings.GEMINI_API_KEY:
                        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent"
                        contents: List[Dict[str, Any]] = []
                        for turn in history_turns[-6:]:
                            role_raw = (turn.get("role") or "user").lower()
                            g_role = "model" if role_raw in ("assistant", "model") else "user"
                            contents.append({"role": g_role, "parts": [{"text": str(turn.get("content", ""))[:600]}]})
                        contents.append({
                            "role": "user",
                            "parts": [{"text": f"User Question: {question}\n\nVerified BI & ML Evidence:\n{evidence_summary}"}],
                        })
                        resp = await client.post(
                            url,
                            headers={
                                "Content-Type": "application/json",
                                "x-goog-api-key": settings.GEMINI_API_KEY,
                            },
                            json={
                                "systemInstruction": {"parts": [{"text": system_prompt}]},
                                "contents": contents,
                                "generationConfig": {"temperature": 0.15, "maxOutputTokens": 600},
                            },
                        )
                        if resp.status_code == 200:
                            data = resp.json()
                            candidates = data.get("candidates") or []
                            if candidates:
                                parts = (candidates[0].get("content") or {}).get("parts") or []
                                txt = "".join(str(p.get("text", "")) for p in parts).strip()
                                if txt:
                                    return AISynthesisResult(
                                        text=txt,
                                        provider_mode=f"GEMINI:{model_id}",
                                        model_id=model_id,
                                        fallback_triggered=False,
                                        provider_latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
                                    )
                            last_reason = "Gemini returned empty candidate text"
                        elif resp.status_code in (429, 500, 502, 503, 504):
                            last_reason = f"Gemini transient HTTP {resp.status_code}"
                            if attempt + 1 < max_attempts:
                                await asyncio.sleep(0.4 * (attempt + 1))
                                continue
                        else:
                            last_reason = redact_sensitive_text(f"Gemini HTTP {resp.status_code}: {resp.text[:120]}")
                            break

                    elif mode == "OPENAI_API" and settings.OPENAI_API_KEY:
                        messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
                        for turn in history_turns[-6:]:
                            r = "assistant" if (turn.get("role") or "user").lower() in ("assistant", "model") else "user"
                            messages.append({"role": r, "content": str(turn.get("content", ""))[:600]})
                        messages.append({
                            "role": "user",
                            "content": f"User Question: {question}\n\nVerified BI & ML Evidence:\n{evidence_summary}",
                        })
                        resp = await client.post(
                            "https://api.openai.com/v1/chat/completions",
                            headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                            json={
                                "model": model_id,
                                "temperature": 0.15,
                                "max_tokens": 600,
                                "messages": messages,
                            },
                        )
                        if resp.status_code == 200:
                            txt = (resp.json()["choices"][0]["message"]["content"] or "").strip()
                            if txt:
                                return AISynthesisResult(
                                    text=txt,
                                    provider_mode=f"OPENAI:{model_id}",
                                    model_id=model_id,
                                    fallback_triggered=False,
                                    provider_latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
                                )
                            last_reason = "OpenAI returned empty message"
                        elif resp.status_code in (429, 500, 502, 503, 504):
                            last_reason = f"OpenAI transient HTTP {resp.status_code}"
                            if attempt + 1 < max_attempts:
                                await asyncio.sleep(0.4 * (attempt + 1))
                                continue
                        else:
                            last_reason = redact_sensitive_text(f"OpenAI HTTP {resp.status_code}")
                            break
            except Exception as exc:
                last_reason = redact_sensitive_text(f"{type(exc).__name__}: {exc}")
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(0.3 * (attempt + 1))
                    continue

        logger.warning("AI provider fallback triggered (%s): %s", mode, last_reason)
        return AISynthesisResult(
            text=evidence_summary,
            provider_mode="DETERMINISTIC_ANALYTICAL_ENGINE",
            model_id=None,
            fallback_triggered=True,
            fallback_reason=last_reason,
            provider_latency_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
            warnings=[f"External AI provider unavailable ({last_reason}); served deterministic analytical output."],
        )
