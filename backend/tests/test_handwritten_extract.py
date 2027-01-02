from __future__ import annotations

from io import BytesIO
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.api.deps import get_current_active_user
from backend.app.core.security import TokenPayload
from backend.app.main import app


def _override_operator() -> TokenPayload:
    return TokenPayload(
        sub="USR_OP_01",
        email="operator@example.com",
        role="OPERATOR",
        tenant_id="WS_TEST_01",
        iat=1700000000,
        exp=9999999999,
    )


def _minimal_png_bytes() -> bytes:
    # Valid 1x1 transparent PNG signature + chunks
    return (
        b"\x89PNG\r\n\x1a\n"
        b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
        b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4"
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )


def test_unauthenticated_extract_returns_401():
    app.dependency_overrides.clear()
    client = TestClient(app)
    resp = client.post(
        "/api/v1/datasets/extract-handwritten",
        files={"file": ("scan.png", BytesIO(_minimal_png_bytes()), "image/png")},
    )
    assert resp.status_code == 401


def test_valid_image_upload_returns_200_normalized_json():
    app.dependency_overrides[get_current_active_user] = _override_operator
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/datasets/extract-handwritten",
            files={"file": ("ledger.png", BytesIO(_minimal_png_bytes()), "image/png")},
        )
        assert resp.status_code == 200
        assert "no-store" in resp.headers.get("cache-control", "")
        body = resp.json()
        assert body["engine"] in ("LOCAL_OCR", "MANUAL_TEMPLATE")
        assert isinstance(body["ocr_available"], bool)
        assert isinstance(body["row_count"], int) and body["row_count"] >= 1
        assert isinstance(body["rows"], list) and len(body["rows"]) == body["row_count"]
        first = body["rows"][0]
        for col in ("InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID", "Country"):
            assert col in first
    finally:
        app.dependency_overrides.clear()


def test_invalid_file_type_returns_400():
    app.dependency_overrides[get_current_active_user] = _override_operator
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/datasets/extract-handwritten",
            files={"file": ("payload.exe", BytesIO(b"MZ_NOT_AN_IMAGE"), "application/octet-stream")},
        )
        assert resp.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_oversized_image_returns_400():
    app.dependency_overrides[get_current_active_user] = _override_operator
    try:
        client = TestClient(app)
        oversized = b"\x89PNG\r\n\x1a\n" + (b"0" * (10 * 1024 * 1024 + 128))
        resp = client.post(
            "/api/v1/datasets/extract-handwritten",
            files={"file": ("huge.png", BytesIO(oversized), "image/png")},
        )
        assert resp.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_simulated_ocr_crash_falls_back_gracefully_to_manual_template():
    app.dependency_overrides[get_current_active_user] = _override_operator
    try:
        with patch(
            "backend.app.services.handwriting_ocr_service._run_local_ocr_on_bytes",
            return_value={
                "ocr_available": False,
                "raw_text": "",
                "rows": [],
                "warning": "Simulated TesseractNotFoundError fallback.",
            },
        ):
            client = TestClient(app)
            resp = client.post(
                "/api/v1/datasets/extract-handwritten",
                files={"file": ("receipt.jpg", BytesIO(_minimal_png_bytes()), "image/jpeg")},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["engine"] == "MANUAL_TEMPLATE"
            assert body["ocr_available"] is False
            assert "Simulated" in (body["warning_message"] or "")
            assert body["row_count"] >= 1
    finally:
        app.dependency_overrides.clear()
