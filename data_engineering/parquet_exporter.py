"""Milestone 24A — Hive-partitioned Parquet lakehouse exporter with DuckDB summary query."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LAKEHOUSE_ROOT = PROJECT_ROOT / "storage" / "lakehouse" / "retail_transactions"


def build_hive_partition_path(
    lakehouse_root: Path,
    tenant_id: str,
    year: int,
    month: int,
    filename: str = "part-000.parquet",
) -> Path:
    """Returns Hive-partitioned path: <root>/tenant_id=<id>/year=<YYYY>/month=<MM>/<filename>."""
    safe_tenant = str(tenant_id).replace("/", "_").replace("..", "_")
    return Path(lakehouse_root) / f"tenant_id={safe_tenant}" / f"year={int(year):04d}" / f"month={int(month):02d}" / filename


def _extract_year_month(invoice_date: Any) -> Tuple[int, int]:
    if isinstance(invoice_date, datetime):
        return invoice_date.year, invoice_date.month
    s = str(invoice_date or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(s[:19], fmt)
            return dt.year, dt.month
        except ValueError:
            continue
    return 1970, 1


def export_transactions_to_lakehouse(
    rows: List[Dict[str, Any]],
    tenant_id: str,
    lakehouse_root: Path = DEFAULT_LAKEHOUSE_ROOT,
) -> Dict[str, Any]:
    """
    Exports validated transaction rows into Hive-partitioned Parquet files using pyarrow,
    falling back safely to JSONL if pyarrow is not installed in the current environment.
    """
    grouped: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
    for row in rows:
        ym = _extract_year_month(row.get("invoice_date"))
        grouped.setdefault(ym, []).append(row)

    try:
        import pyarrow as pa  # type: ignore
        import pyarrow.parquet as pq  # type: ignore

        has_pyarrow = True
    except ImportError:
        pa = None
        pq = None
        has_pyarrow = False

    written_files: List[str] = []
    for (yr, mo), bucket in sorted(grouped.items()):
        if has_pyarrow and pa is not None and pq is not None:
            out_path = build_hive_partition_path(lakehouse_root, tenant_id, yr, mo, "part-000.parquet")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            table = pa.Table.from_pylist(bucket)
            pq.write_table(table, out_path, compression="snappy")
        else:
            out_path = build_hive_partition_path(lakehouse_root, tenant_id, yr, mo, "part-000.jsonl")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text("\n".join(json.dumps(r, default=str) for r in bucket) + "\n", encoding="utf-8")
        written_files.append(str(out_path))

    return {
        "format": "parquet" if has_pyarrow else "jsonl_fallback",
        "partitions_written": len(written_files),
        "rows_exported": len(rows),
        "files": written_files,
    }


def query_lakehouse_summary(lakehouse_root: Path = DEFAULT_LAKEHOUSE_ROOT) -> Dict[str, Any]:
    """Queries Hive-partitioned Parquet files via DuckDB (or JSONL fallback if duckdb/pyarrow unavailable)."""
    root = Path(lakehouse_root)
    parquet_files = list(root.rglob("*.parquet"))
    if parquet_files:
        try:
            import duckdb  # type: ignore

            glob_pattern = str(root / "**" / "*.parquet")
            con = duckdb.connect(database=":memory:")
            row = con.execute(
                """
                SELECT COUNT(*) AS total_rows,
                       ROUND(COALESCE(SUM(CAST(quantity AS DOUBLE) * CAST(unit_price AS DOUBLE)), 0.0), 2) AS net_revenue
                FROM read_parquet(?, hive_partitioning=true);
                """,
                [glob_pattern],
            ).fetchone()
            con.close()
            return {
                "engine": "duckdb",
                "total_rows": int(row[0] or 0),
                "net_revenue": float(row[1] or 0.0),
                "partition_count": len(parquet_files),
            }
        except ImportError:
            pass

    jsonl_files = list(root.rglob("*.jsonl"))
    total_rows = 0
    net_rev = 0.0
    for jf in jsonl_files:
        for line in jf.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            total_rows += 1
            net_rev += float(obj.get("quantity", 0)) * float(obj.get("unit_price", 0.0))

    return {
        "engine": "python_fallback",
        "total_rows": total_rows,
        "net_revenue": round(net_rev, 2),
        "partition_count": len(parquet_files) + len(jsonl_files),
    }
