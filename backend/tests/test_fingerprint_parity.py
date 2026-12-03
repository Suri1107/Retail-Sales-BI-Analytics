"""Acceptance and unit tests for 11-field SHA-256 fingerprint serialization and canonical vectors.

Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §1.4, §5.2, §5.3, §11 (TC-07, TC-08, TC-09).
"""

from decimal import Decimal
import hashlib
import pytest

from backend.app.core.security import (
    NULL_SENTINEL,
    UNIT_SEPARATOR,
    compute_quarantine_fingerprint,
    compute_record_fingerprint,
    serialize_field,
)

# Common lineage context for frozen test vectors
TENANT_ID = "TENANT_DEFAULT"
DATASET_ID = "ONLINE_RETAIL"
UPLOAD_ID = "UPL_TEST_001"


def test_vector_1_standard_commercial_item():
    """
    Vector 1: Standard Commercial Line Item
    Inputs: 536365, 85123A, WHITE HANGING HEART T-LIGHT HOLDER, 6, 2010-12-01 08:26:00, 2.55, 17850, United Kingdom
    Expected SHA-256: 753553f3197f02ea80038dd5c35206a33d5e59d4b2c55fa87d36000e885e3dfe
    """
    h, quarantined, reason = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="536365",
        stock_code="85123A",
        description="WHITE HANGING HEART T-LIGHT HOLDER",
        quantity=6,
        invoice_date="2010-12-01 08:26:00",
        unit_price=2.55,
        customer_id=17850,
        country="United Kingdom",
    )
    assert quarantined is False
    assert reason is None
    assert h == "753553f3197f02ea80038dd5c35206a33d5e59d4b2c55fa87d36000e885e3dfe"


def test_vector_2_guest_checkout_null_customer_id():
    """
    Vector 2: Guest Checkout (NULL Customer ID -> 0x00 sentinel)
    Inputs: 536367, 84879, ASSORTED COLOUR BIRD ORNAMENT, 32, 2010-12-01 08:34:00, 1.69, NULL, United Kingdom
    Expected SHA-256: cba6c56a6b55cff62586263f1196f55813a69b4d7081e8d56b8cb05958c21d38
    """
    h, quarantined, reason = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="536367",
        stock_code="84879",
        description="ASSORTED COLOUR BIRD ORNAMENT",
        quantity=32,
        invoice_date="2010-12-01 08:34:00",
        unit_price=1.69,
        customer_id=None,
        country="United Kingdom",
    )
    assert quarantined is False
    assert reason is None
    assert h == "cba6c56a6b55cff62586263f1196f55813a69b4d7081e8d56b8cb05958c21d38"


def test_vector_3_credit_note_cancellation():
    """
    Vector 3: Credit Note Cancellation (Negative Quantity)
    Inputs: C536379, D, Discount, -1, 2010-12-01 09:41:00, 27.50, 14527, United Kingdom
    Expected SHA-256: ec110d08a7a02d20f6dc3a55d06881218c7641f1e9136aa33b4374b67016942a
    """
    h, quarantined, reason = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="C536379",
        stock_code="D",
        description="Discount",
        quantity=-1,
        invoice_date="2010-12-01 09:41:00",
        unit_price=27.50,
        customer_id=14527,
        country="United Kingdom",
    )
    assert quarantined is False
    assert reason is None
    assert h == "ec110d08a7a02d20f6dc3a55d06881218c7641f1e9136aa33b4374b67016942a"


def test_vector_4_zero_price_promotion():
    """
    Vector 4: Zero Price Promotion
    Inputs: 536380, 22838, VINTAGE TIN EMBOSSED, 1, 2010-12-01 09:53:00, 0.00, 15311, United Kingdom
    Expected SHA-256: bcc57458104a9dfc404a3437642fc61f4e7b15b205ba01b2525f330fbbd60175
    """
    h, quarantined, reason = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="536380",
        stock_code="22838",
        description="VINTAGE TIN EMBOSSED",
        quantity=1,
        invoice_date="2010-12-01 09:53:00",
        unit_price=0.00,
        customer_id=15311,
        country="United Kingdom",
    )
    assert quarantined is False
    assert reason is None
    assert h == "bcc57458104a9dfc404a3437642fc61f4e7b15b205ba01b2525f330fbbd60175"


def test_vector_5_empty_description_vs_null():
    """
    Vector 5: Empty Description String vs NULL
    Inputs: 536381, 21730, '' (Empty String), 10, 2010-12-01 09:55:00, 3.75, 15311, United Kingdom
    Expected SHA-256: b6d072891d82e30fef112f45b66abb0a40542bc3bc8a0f0609a533f41db3461c
    """
    h, quarantined, reason = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="536381",
        stock_code="21730",
        description="",
        quantity=10,
        invoice_date="2010-12-01 09:55:00",
        unit_price=3.75,
        customer_id=15311,
        country="United Kingdom",
    )
    assert quarantined is False
    assert reason is None
    assert h == "b6d072891d82e30fef112f45b66abb0a40542bc3bc8a0f0609a533f41db3461c"


def test_vector_6_multibyte_utf8_currency_symbol():
    """
    Vector 6: Multi-Byte UTF-8 Characters (£ Symbol)
    Inputs: 536382, 22960, JAM MAKING SET WITH JARS £5, 6, 2010-12-01 10:02:00, 4.25, 16098, United Kingdom
    Expected SHA-256: 7d68cd92cd3da4effdb8aeb1bf99caab697a2ce55f5dc849255bf6f6d9879794
    """
    h, quarantined, reason = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="536382",
        stock_code="22960",
        description="JAM MAKING SET WITH JARS £5",
        quantity=6,
        invoice_date="2010-12-01 10:02:00",
        unit_price=4.25,
        customer_id=16098,
        country="United Kingdom",
    )
    assert quarantined is False
    assert reason is None
    assert h == "7d68cd92cd3da4effdb8aeb1bf99caab697a2ce55f5dc849255bf6f6d9879794"


def test_decimal_formatting_parity_tc_08():
    """
    TC-08: Verifies decimal formatting parity:
    Zero grouping commas, exact 2 decimal places, negative signs, zero, and NULL handling.
    """
    cases = [
        (2.55, b"2.55"),
        ("2.55", b"2.55"),
        (0.00, b"0.00"),
        ("0.00", b"0.00"),
        (-11062.06, b"-11062.06"),
        ("-11062.06", b"-11062.06"),
        (1234567.89, b"1234567.89"),  # Must NOT be '1,234,567.89'
        ("1234567.89", b"1234567.89"),
        (None, b"\x00"),
    ]
    for val, expected_bytes in cases:
        serialized = serialize_field(Decimal(str(val)) if val is not None else None)
        assert serialized == expected_bytes, f"Failed for {val}: got {serialized}, expected {expected_bytes}"


def test_null_vs_empty_string_distinction_tc_09():
    """
    TC-09: Verifies that NULL (0x00) and Empty String (0 bytes) produce distinct SHA-256 hashes.
    """
    h_null, _, _ = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="536381",
        stock_code="21730",
        description=None,  # NULL description -> b'\x00'
        quantity=10,
        invoice_date="2010-12-01 09:55:00",
        unit_price=3.75,
        customer_id=15311,
        country="United Kingdom",
    )

    h_empty, _, _ = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="536381",
        stock_code="21730",
        description="",  # Empty string description -> b''
        quantity=10,
        invoice_date="2010-12-01 09:55:00",
        unit_price=3.75,
        customer_id=15311,
        country="United Kingdom",
    )

    # Hashes must be completely distinct
    assert h_null != h_empty
    # And h_empty must match Vector 5
    assert h_empty == "b6d072891d82e30fef112f45b66abb0a40542bc3bc8a0f0609a533f41db3461c"


def test_reserved_control_characters_quarantined():
    """
    Verifies that fields containing reserved delimiter (0x1F) or sentinel (0x00)
    are strictly quarantined without silent replacement or corruption.
    """
    # 1. Delimiter byte 0x1F injection in description
    corrupt_desc = "CORRUPT\x1fDESCRIPTION"
    h, quarantined, reason = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no="599999",
        stock_code="99999",
        description=corrupt_desc,
        quantity=1,
        invoice_date="2011-01-01 12:00:00",
        unit_price=10.00,
        customer_id=12345,
        country="United Kingdom",
        source_row_index=42,
    )
    assert quarantined is True
    assert reason == "RESERVED_CONTROL_CHARACTER_0x1F_OR_0x00"

    # Deterministic quarantine hash matches formula
    expected_q_hash = compute_quarantine_fingerprint(TENANT_ID, DATASET_ID, UPLOAD_ID, 42)
    assert h == expected_q_hash

    # 2. Sentinel byte 0x00 injection in invoice_no
    corrupt_inv = "599\x0099"
    h2, quarantined2, reason2 = compute_record_fingerprint(
        tenant_id=TENANT_ID,
        dataset_id=DATASET_ID,
        upload_id=UPLOAD_ID,
        invoice_no=corrupt_inv,
        stock_code="99999",
        description="Normal Description",
        quantity=1,
        invoice_date="2011-01-01 12:00:00",
        unit_price=10.00,
        customer_id=12345,
        country="United Kingdom",
        source_row_index=43,
    )
    assert quarantined2 is True
    assert reason2 == "RESERVED_CONTROL_CHARACTER_0x1F_OR_0x00"
    expected_q_hash2 = compute_quarantine_fingerprint(TENANT_ID, DATASET_ID, UPLOAD_ID, 43)
    assert h2 == expected_q_hash2
