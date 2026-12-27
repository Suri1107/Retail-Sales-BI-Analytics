"""Milestone 24A — Declarative Data Quality & Schema Drift Contract Validator."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

DEFAULT_CONTRACT_PATH = Path(__file__).resolve().parent / "contracts" / "retail_transactions_v1.json"


@dataclass
class ContractReport:
    contract_name: str
    passed: bool
    row_count: int
    pass_rate_pct: float
    schema_drift_missing: List[str] = field(default_factory=list)
    schema_drift_extra: List[str] = field(default_factory=list)
    null_rate_violations: Dict[str, float] = field(default_factory=dict)
    range_violations: List[str] = field(default_factory=list)


def _to_rows(rows_or_df: Any) -> List[Dict[str, Any]]:
    if hasattr(rows_or_df, "to_dict"):
        return list(rows_or_df.to_dict(orient="records"))
    if isinstance(rows_or_df, Iterable):
        return [dict(r) for r in rows_or_df]
    return []


def _is_valid_date(val: Any) -> bool:
    if isinstance(val, datetime):
        return True
    s = str(val or "").strip()
    if not s:
        return False
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            datetime.strptime(s[:19], fmt)
            return True
        except ValueError:
            continue
    return False


def validate_dataframe_or_rows(
    rows_or_df: Any,
    contract_path: Path = DEFAULT_CONTRACT_PATH,
) -> ContractReport:
    contract = json.loads(Path(contract_path).read_text(encoding="utf-8"))
    rows = _to_rows(rows_or_df)
    row_count = len(rows)

    required_cols: Sequence[str] = contract.get("required_columns", [])
    max_null_rates: Dict[str, float] = contract.get("max_null_rates", {})
    numeric_bounds: Dict[str, Dict[str, float]] = contract.get("numeric_bounds", {})
    allowed_types = set(contract.get("allowed_transaction_types", []))
    min_row_count = int(contract.get("min_row_count", 1))

    present_cols = set(rows[0].keys()) if rows else set()
    missing_cols = [c for c in required_cols if c not in present_cols]
    extra_cols = sorted(present_cols - set(required_cols)) if rows else []

    null_violations: Dict[str, float] = {}
    range_violations: List[str] = []
    failing_row_indices = set()

    if row_count < min_row_count:
        range_violations.append(f"Volume drop: row_count={row_count} < min_row_count={min_row_count}")

    if row_count > 0 and not missing_cols:
        for col, threshold in max_null_rates.items():
            nulls = sum(1 for r in rows if r.get(col) is None or str(r.get(col)).strip() == "")
            rate = nulls / row_count
            if rate > float(threshold):
                null_violations[col] = round(rate, 4)

        for idx, r in enumerate(rows):
            if not _is_valid_date(r.get("invoice_date")):
                failing_row_indices.add(idx)
                if len(range_violations) < 25:
                    range_violations.append(f"Row {idx}: invalid invoice_date={r.get('invoice_date')!r}")

            if allowed_types and r.get("transaction_type") not in allowed_types:
                failing_row_indices.add(idx)
                if len(range_violations) < 25:
                    range_violations.append(
                        f"Row {idx}: disallowed transaction_type={r.get('transaction_type')!r}"
                    )

            for col, bounds in numeric_bounds.items():
                raw_v = r.get(col)
                try:
                    num = float(raw_v)
                except (TypeError, ValueError):
                    failing_row_indices.add(idx)
                    if len(range_violations) < 25:
                        range_violations.append(f"Row {idx}: non-numeric {col}={raw_v!r}")
                    continue
                if "min" in bounds and num < float(bounds["min"]):
                    failing_row_indices.add(idx)
                    if len(range_violations) < 25:
                        range_violations.append(f"Row {idx}: {col}={num} < min {bounds['min']}")
                if "max" in bounds and num > float(bounds["max"]):
                    failing_row_indices.add(idx)
                    if len(range_violations) < 25:
                        range_violations.append(f"Row {idx}: {col}={num} > max {bounds['max']}")

    clean_rows = max(row_count - len(failing_row_indices), 0)
    pass_rate_pct = round((clean_rows / row_count) * 100.0, 2) if row_count > 0 else 0.0
    passed = (
        row_count >= min_row_count
        and not missing_cols
        and not null_violations
        and not range_violations
    )

    return ContractReport(
        contract_name=str(contract.get("contract_name", "unknown")),
        passed=passed,
        row_count=row_count,
        pass_rate_pct=pass_rate_pct,
        schema_drift_missing=missing_cols,
        schema_drift_extra=extra_cols,
        null_rate_violations=null_violations,
        range_violations=range_violations,
    )


async def validate_and_alert(
    rows_or_df: Any,
    db: Any = None,
    tenant_id: Optional[str] = None,
    user_id: Optional[str] = None,
    contract_path: Path = DEFAULT_CONTRACT_PATH,
) -> ContractReport:
    """Validates rows against the contract and optionally emits a non-blocking DATA_QUALITY alert."""
    report = validate_dataframe_or_rows(rows_or_df, contract_path=contract_path)
    if not report.passed and db is not None:
        try:
            from backend.app.services.admin_ops_service import create_alert

            await create_alert(
                db=db,
                severity="WARNING",
                category="DATA_QUALITY",
                title=f"Data Contract Failed: {report.contract_name}",
                message=(
                    f"pass_rate={report.pass_rate_pct}% missing={report.schema_drift_missing} "
                    f"null_violations={report.null_rate_violations} range_errors={len(report.range_violations)}"
                ),
                user_id=user_id,
                tenant_id=tenant_id,
            )
        except Exception:
            pass
    return report
