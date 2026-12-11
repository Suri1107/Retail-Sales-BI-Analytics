"""Unit tests for presentation-layer Foreign Exchange (FX) service and endpoint."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.main import app
from backend.app.services.fx_service import FALLBACK_GBP_RATES, FXRateService


@pytest.fixture(autouse=True)
def reset_fx_cache():
    FXRateService.reset_cache()
    yield
    FXRateService.reset_cache()


@pytest.mark.asyncio
async def test_fx_service_live_fetch_and_ttl_cache():
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(
        return_value={
            "result": "success",
            "time_last_update_utc": "Fri, 11 Dec 2026 00:00:01 +0000",
            "rates": {"INR": 108.25, "USD": 1.29, "EUR": 1.19, "JPY": 197.4, "AED": 4.74, "BRL": 7.42},
        }
    )

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("backend.app.services.fx_service.httpx.AsyncClient", return_value=mock_client):
        first = await FXRateService.get_rates()
        second = await FXRateService.get_rates()

    assert first["base_currency"] == "GBP"
    assert first["is_live"] is True
    assert first["source"] == "open_er_api"
    assert first["rates"]["INR"] == pytest.approx(108.25)
    assert first["rates"]["GBP"] == 1.0
    assert first["rates"]["EUR"] == pytest.approx(1.19)
    assert second["fetched_at"] == first["fetched_at"]
    assert mock_client.get.await_count == 1


@pytest.mark.asyncio
async def test_fx_service_fallback_when_providers_fail():
    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(side_effect=RuntimeError("Network blocked"))

    with patch("backend.app.services.fx_service.httpx.AsyncClient", return_value=mock_client):
        payload = await FXRateService.get_rates()

    assert payload["base_currency"] == "GBP"
    assert payload["is_live"] is False
    assert payload["source"] == "cached_reference_fallback"
    assert payload["rates"]["INR"] == FALLBACK_GBP_RATES["INR"]
    assert payload["rates"]["GBP"] == 1.0
    assert payload["fetched_at"]


@pytest.mark.asyncio
async def test_fx_service_prefers_stale_live_cache_over_static_fallback():
    live_resp = MagicMock()
    live_resp.raise_for_status = MagicMock()
    live_resp.json = MagicMock(
        return_value={"rates": {"INR": 109.1, "USD": 1.31, "EUR": 1.21}, "date": "2026-12-11"}
    )

    live_client = AsyncMock()
    live_client.__aenter__ = AsyncMock(return_value=live_client)
    live_client.__aexit__ = AsyncMock(return_value=None)
    live_client.get = AsyncMock(return_value=live_resp)

    with patch("backend.app.services.fx_service.httpx.AsyncClient", return_value=live_client):
        await FXRateService.get_rates()

    failing_client = AsyncMock()
    failing_client.__aenter__ = AsyncMock(return_value=failing_client)
    failing_client.__aexit__ = AsyncMock(return_value=None)
    failing_client.get = AsyncMock(side_effect=RuntimeError("Timeout"))

    with patch("backend.app.services.fx_service.httpx.AsyncClient", return_value=failing_client):
        refreshed = await FXRateService.get_rates(force_refresh=True)

    assert refreshed["is_live"] is False
    assert refreshed["source"] == "cached_open_er_api"
    assert refreshed["rates"]["INR"] == pytest.approx(109.1)


def test_fx_single_hop_conversion_prevents_double_conversion_and_preserves_eur_parity():
    rates = {"GBP": 1.0, "INR": 107.5, "EUR": 1.18, "USD": 1.27}
    gbp_amount = 1000.0

    # Shared currency (Germany & France both map to EUR) uses the exact same rate
    germany_eur = FXRateService.convert_from_gbp(gbp_amount, "EUR", rates)
    france_eur = FXRateService.convert_from_gbp(gbp_amount, "EUR", rates)
    assert germany_eur == france_eur == pytest.approx(1180.0)

    # Converting from canonical base GBP to INR then back via GBP keeps exact base
    india_inr = FXRateService.convert_from_gbp(gbp_amount, "INR", rates)
    assert india_inr == pytest.approx(107500.0)
    assert FXRateService.convert_from_gbp(gbp_amount, "GBP", rates) == 1000.0


@pytest.mark.asyncio
async def test_analytics_fx_rates_endpoint():
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(
        return_value={"rates": {"INR": 107.9, "USD": 1.28, "EUR": 1.185}, "date": "2026-12-11"}
    )

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(return_value=mock_response)

    transport = ASGITransport(app=app)
    with patch("backend.app.services.fx_service.httpx.AsyncClient", return_value=mock_client):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.get("/api/v1/analytics/fx-rates")

    assert resp.status_code == 200
    body = resp.json()
    assert body["base_currency"] == "GBP"
    assert body["is_live"] is True
    assert "INR" in body["rates"]
    assert "EUR" in body["rates"]
    assert "USD" in body["rates"]
    assert body["fetched_at"]
