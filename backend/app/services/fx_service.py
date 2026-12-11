"""Live Foreign Exchange (FX) Rate Service with TTL Cache & Safe Fallback.

Base currency is fixed to GBP because all Gold BI views and ML model outputs
store and compute transaction metrics from the underlying GBP dataset.
Presentation-layer currency conversion prevents database mutation and double conversion.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
import time
from typing import Any, Dict, Optional

import httpx

logger = logging.getLogger(__name__)

BASE_CURRENCY = "GBP"
FX_CACHE_TTL_SECONDS = 900  # 15 minutes

# Realistic reference rates quoted against 1 GBP as offline/network fallback.
FALLBACK_GBP_RATES: Dict[str, float] = {
    "GBP": 1.0,
    "INR": 107.45,
    "USD": 1.27,
    "EUR": 1.18,
    "JPY": 195.80,
    "AUD": 1.94,
    "SGD": 1.70,
    "CNY": 9.18,
    "KRW": 1765.0,
    "IDR": 20150.0,
    "THB": 43.80,
    "MYR": 5.65,
    "NZD": 2.13,
    "PHP": 74.20,
    "VND": 32250.0,
    "CHF": 1.12,
    "SEK": 13.55,
    "NOK": 13.95,
    "DKK": 8.80,
    "PLN": 5.12,
    "CAD": 1.77,
    "MXN": 25.40,
    "BRL": 7.35,
    "ARS": 1275.0,
    "CLP": 1225.0,
    "COP": 5520.0,
    "PEN": 4.78,
    "AED": 4.66,
    "SAR": 4.76,
    "ZAR": 22.85,
    "EGP": 62.50,
    "NGN": 2090.0,
    "ILS": 4.74,
    "QAR": 4.62,
    "KES": 164.0,
}

SUPPORTED_CURRENCIES = tuple(FALLBACK_GBP_RATES.keys())


class FXRateService:
    """Thread/async-safe cached exchange rate provider anchored on GBP."""

    _lock = asyncio.Lock()
    _cached_payload: Optional[Dict[str, Any]] = None
    _cached_monotonic_ts: float = 0.0
    _last_live_payload: Optional[Dict[str, Any]] = None

    @classmethod
    def reset_cache(cls) -> None:
        """Clear in-memory cache (primarily for deterministic automated tests)."""
        cls._cached_payload = None
        cls._cached_monotonic_ts = 0.0
        cls._last_live_payload = None

    @staticmethod
    def _merge_rates(raw_rates: Dict[str, Any]) -> Dict[str, float]:
        """Merge live rates with reference fallback so all supported codes always exist."""
        merged = dict(FALLBACK_GBP_RATES)
        for code in SUPPORTED_CURRENCIES:
            if code == BASE_CURRENCY:
                merged[code] = 1.0
                continue
            val = raw_rates.get(code)
            if isinstance(val, (int, float)) and val > 0:
                merged[code] = float(val)
        return merged

    @classmethod
    async def _fetch_from_providers(cls) -> Optional[Dict[str, Any]]:
        """Attempt live GBP FX retrieval from primary then secondary public feeds."""
        providers = (
            ("open_er_api", "https://open.er-api.com/v6/latest/GBP"),
            ("frankfurter", "https://api.frankfurter.app/latest?from=GBP"),
        )
        timeout = httpx.Timeout(4.0, connect=2.5)
        async with httpx.AsyncClient(timeout=timeout) as client:
            for source_name, url in providers:
                try:
                    resp = await client.get(url, headers={"Accept": "application/json"})
                    resp.raise_for_status()
                    data = resp.json()
                    raw_rates = data.get("rates")
                    if isinstance(raw_rates, dict) and raw_rates:
                        now_iso = datetime.now(timezone.utc).isoformat()
                        provider_ts = (
                            data.get("time_last_update_utc")
                            or data.get("date")
                            or now_iso
                        )
                        return {
                            "base_currency": BASE_CURRENCY,
                            "rates": cls._merge_rates(raw_rates),
                            "is_live": True,
                            "source": source_name,
                            "fetched_at": now_iso,
                            "provider_updated_at": str(provider_ts),
                            "cache_ttl_seconds": FX_CACHE_TTL_SECONDS,
                        }
                except Exception as exc:
                    logger.warning("FX provider %s failed: %s", source_name, exc)
        return None

    @classmethod
    async def get_rates(cls, force_refresh: bool = False) -> Dict[str, Any]:
        """Return cached live GBP FX rates, refreshing when expired or requested."""
        now_mono = time.monotonic()
        if (
            not force_refresh
            and cls._cached_payload is not None
            and (now_mono - cls._cached_monotonic_ts) < FX_CACHE_TTL_SECONDS
        ):
            return cls._cached_payload

        async with cls._lock:
            now_mono = time.monotonic()
            if (
                not force_refresh
                and cls._cached_payload is not None
                and (now_mono - cls._cached_monotonic_ts) < FX_CACHE_TTL_SECONDS
            ):
                return cls._cached_payload

            live_payload = await cls._fetch_from_providers()
            if live_payload is not None:
                cls._cached_payload = live_payload
                cls._last_live_payload = live_payload
                cls._cached_monotonic_ts = time.monotonic()
                return live_payload

            now_iso = datetime.now(timezone.utc).isoformat()
            if cls._last_live_payload is not None:
                stale_fallback = {
                    **cls._last_live_payload,
                    "is_live": False,
                    "source": f"cached_{cls._last_live_payload['source']}",
                    "fetched_at": now_iso,
                }
                cls._cached_payload = stale_fallback
                cls._cached_monotonic_ts = time.monotonic()
                return stale_fallback

            reference_fallback = {
                "base_currency": BASE_CURRENCY,
                "rates": dict(FALLBACK_GBP_RATES),
                "is_live": False,
                "source": "cached_reference_fallback",
                "fetched_at": now_iso,
                "provider_updated_at": now_iso,
                "cache_ttl_seconds": FX_CACHE_TTL_SECONDS,
            }
            cls._cached_payload = reference_fallback
            cls._cached_monotonic_ts = time.monotonic()
            return reference_fallback

    @staticmethod
    def convert_from_gbp(amount_gbp: float, target_currency: str, rates: Dict[str, float]) -> float:
        """Convert once directly from canonical GBP base to target currency without double rounding."""
        code = target_currency.upper()
        if code == BASE_CURRENCY:
            return float(amount_gbp)
        rate = rates.get(code) or FALLBACK_GBP_RATES.get(code, 1.0)
        return float(amount_gbp) * float(rate)
