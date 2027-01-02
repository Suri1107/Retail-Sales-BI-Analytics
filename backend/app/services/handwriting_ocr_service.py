"""Local 2-tier OCR & editable template extraction for handwritten ledger/receipt scans.

Zero external APIs, zero internet calls, zero database migrations.
"""

from __future__ import annotations

import io
import re
from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, UploadFile, status

ALLOWED_IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB

RETAIL_COLUMNS = (
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
)


def _starter_template_rows() -> List[Dict[str, Any]]:
    today = date.today().isoformat()
    return [
        {
            "InvoiceNo": "",
            "StockCode": "",
            "Description": "",
            "Quantity": 1,
            "InvoiceDate": today,
            "UnitPrice": 0.0,
            "CustomerID": "",
            "Country": "United Kingdom",
            "confidence": "LOW",
        },
        {
            "InvoiceNo": "",
            "StockCode": "",
            "Description": "",
            "Quantity": 1,
            "InvoiceDate": today,
            "UnitPrice": 0.0,
            "CustomerID": "",
            "Country": "United Kingdom",
            "confidence": "LOW",
        },
    ]


def _parse_ocr_lines_to_rows(raw_text: str) -> List[Dict[str, Any]]:
    """Parses raw OCR text lines into candidate 8-column retail ledger rows."""
    rows: List[Dict[str, Any]] = []
    today = date.today().isoformat()

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or len(line) < 6:
            continue
        lower = line.lower()
        if "invoiceno" in lower and "stockcode" in lower:
            continue

        # Try delimited format first (comma, pipe, or tab)
        if any(sep in line for sep in ("|", "\t", ",")):
            parts = [p.strip() for p in re.split(r"[|\t,]+", line) if p.strip()]
            if len(parts) >= 4:
                inv = parts[0]
                sku = parts[1] if len(parts) > 1 else "LEDGER-SKU"
                desc = parts[2] if len(parts) > 2 else "Handwritten Item"
                qty_val = _safe_int(parts[3], default=1)
                inv_date = parts[4] if len(parts) > 4 and _looks_like_date(parts[4]) else today
                price_val = _safe_float(parts[5] if len(parts) > 5 else "", default=0.0)
                cust_id = parts[6] if len(parts) > 6 else ""
                country = parts[7] if len(parts) > 7 else "United Kingdom"
                conf = "HIGH" if len(parts) >= 6 and qty_val > 0 and price_val > 0 else "MEDIUM"
                rows.append(
                    {
                        "InvoiceNo": inv,
                        "StockCode": sku,
                        "Description": desc,
                        "Quantity": qty_val,
                        "InvoiceDate": inv_date,
                        "UnitPrice": price_val,
                        "CustomerID": cust_id,
                        "Country": country,
                        "confidence": conf,
                    }
                )
                continue

        # Fallback: whitespace-tokenized ledger line (e.g. "INV101 SKU01 Item Name 4 12.50")
        m = re.match(
            r"^([A-Za-z0-9_-]{3,20})\s+([A-Za-z0-9_-]{2,20})\s+(.+?)\s+(\d+)\s+(?:(\d{4}-\d{2}-\d{2})\s+)?(\d+(?:\.\d{1,2})?)$",
            line,
        )
        if m:
            inv, sku, desc, qty_s, dt_s, price_s = m.groups()
            rows.append(
                {
                    "InvoiceNo": inv,
                    "StockCode": sku,
                    "Description": desc.strip(),
                    "Quantity": _safe_int(qty_s, default=1),
                    "InvoiceDate": dt_s or today,
                    "UnitPrice": _safe_float(price_s, default=0.0),
                    "CustomerID": "",
                    "Country": "United Kingdom",
                    "confidence": "MEDIUM",
                }
            )

    return rows


def _safe_int(val: str, default: int = 1) -> int:
    try:
        cleaned = re.sub(r"[^\d-]", "", str(val))
        return int(cleaned) if cleaned else default
    except Exception:
        return default


def _safe_float(val: str, default: float = 0.0) -> float:
    try:
        cleaned = re.sub(r"[^\d.-]", "", str(val))
        return round(float(cleaned), 2) if cleaned else default
    except Exception:
        return default


def _looks_like_date(val: str) -> bool:
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}$", val.strip()))


def _run_local_ocr_on_bytes(image_bytes: bytes) -> Dict[str, Any]:
    """Runs Tier 1 local OCR via pytesseract + PIL; never raises on missing binary."""
    try:
        import pytesseract
        from PIL import Image, ImageEnhance, ImageOps
    except ImportError:
        return {
            "ocr_available": False,
            "raw_text": "",
            "rows": [],
            "warning": "Local pytesseract/PIL OCR is not installed; switched to editable manual/template mode.",
        }

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            gray = ImageOps.grayscale(img)
            contrasted = ImageOps.autocontrast(gray)
            enhanced = ImageEnhance.Contrast(contrasted).enhance(1.6)
            thresholded = enhanced.point(lambda p: 255 if p > 140 else 0)
            raw_text = pytesseract.image_to_string(thresholded) or ""
    except Exception as exc:
        return {
            "ocr_available": False,
            "raw_text": "",
            "rows": [],
            "warning": f"Local OCR engine unavailable ({type(exc).__name__}); switched to editable manual/template mode.",
        }

    parsed_rows = _parse_ocr_lines_to_rows(raw_text)
    if not parsed_rows:
        return {
            "ocr_available": True,
            "raw_text": raw_text.strip(),
            "rows": [],
            "warning": "OCR completed but no structured 8-column rows were detected; review raw text or fill the editable template.",
        }

    return {
        "ocr_available": True,
        "raw_text": raw_text.strip(),
        "rows": parsed_rows,
        "warning": None,
    }


async def extract_handwritten_dataset(file: UploadFile) -> Dict[str, Any]:
    """Validates image upload and runs 2-tier local OCR + manual template fallback."""
    filename = (file.filename or "").strip()
    lower_name = filename.lower()
    content_type = (file.content_type or "").lower().split(";")[0].strip()

    ext_ok = any(lower_name.endswith(ext) for ext in ALLOWED_IMAGE_EXTENSIONS)
    mime_ok = content_type in ALLOWED_IMAGE_MIME_TYPES or (
        content_type in ("", "application/octet-stream") and ext_ok
    )

    if not mime_ok or (not ext_ok and content_type not in ALLOWED_IMAGE_MIME_TYPES):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Please upload a PNG, JPEG, or WEBP scan.",
        )

    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image size exceeds the 10 MB limit for handwritten scan extraction.",
        )

    ocr_result = _run_local_ocr_on_bytes(image_bytes)
    rows: List[Dict[str, Any]] = ocr_result["rows"]

    if rows:
        return {
            "engine": "LOCAL_OCR",
            "ocr_available": True,
            "warning_message": ocr_result.get("warning"),
            "raw_text": ocr_result.get("raw_text", ""),
            "row_count": len(rows),
            "rows": rows,
        }

    template_rows = _starter_template_rows()
    return {
        "engine": "MANUAL_TEMPLATE",
        "ocr_available": bool(ocr_result.get("ocr_available", False)),
        "warning_message": ocr_result.get("warning")
        or "Switched to editable manual/template review mode.",
        "raw_text": ocr_result.get("raw_text", ""),
        "row_count": len(template_rows),
        "rows": template_rows,
    }
