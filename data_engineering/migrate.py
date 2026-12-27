"""Milestone 24A — Idempotent SQL migration runner with schema_migrations tracking & SHA-256 drift detection."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import getpass
import hashlib
from pathlib import Path
import re
import time
from typing import Dict, List, Optional, Tuple

import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MIGRATIONS_DIR = PROJECT_ROOT / "sql" / "migrations"

SCHEMA_MIGRATIONS_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version          VARCHAR(64)  NOT NULL COLLATE utf8mb4_bin,
    filename         VARCHAR(255) NOT NULL,
    sha256_checksum  CHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    execution_ms     INT UNSIGNED NOT NULL DEFAULT 0,
    applied_at       DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (version)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
""".strip()

_VERSION_RE = re.compile(r"^(\d+[a-zA-Z]?)_")


@dataclass(frozen=True)
class MigrationFile:
    version: str
    filename: str
    path: Path
    sha256: str


def _version_sort_key(version: str) -> Tuple[int, str]:
    m = re.match(r"^(\d+)(.*)$", version)
    if not m:
        return (999999, version)
    return (int(m.group(1)), m.group(2))


def scan_migrations(migrations_dir: Path = DEFAULT_MIGRATIONS_DIR) -> List[MigrationFile]:
    """Deterministically scans sql/migrations/*.sql (excluding rollback scripts) in version order."""
    if not migrations_dir.exists():
        return []
    found: List[MigrationFile] = []
    for p in migrations_dir.glob("*.sql"):
        if "rollback" in p.name.lower():
            continue
        m = _VERSION_RE.match(p.name)
        version = m.group(1) if m else p.stem
        checksum = hashlib.sha256(p.read_bytes()).hexdigest()
        found.append(MigrationFile(version=version, filename=p.name, path=p, sha256=checksum))
    found.sort(key=lambda item: (_version_sort_key(item.version), item.filename))
    return found


def classify_migrations(
    migrations: List[MigrationFile],
    applied_map: Dict[str, str],
) -> Dict[str, List[MigrationFile]]:
    """Classifies migrations into 'applied', 'drifted', and 'pending'."""
    applied: List[MigrationFile] = []
    drifted: List[MigrationFile] = []
    pending: List[MigrationFile] = []

    for mig in migrations:
        existing_sha = applied_map.get(mig.version)
        if existing_sha is None:
            pending.append(mig)
        elif existing_sha.lower() != mig.sha256.lower():
            drifted.append(mig)
        else:
            applied.append(mig)

    return {"applied": applied, "drifted": drifted, "pending": pending}


def _split_sql_statements(sql_text: str) -> List[str]:
    stmts: List[str] = []
    for chunk in sql_text.split(";"):
        lines = [ln for ln in chunk.splitlines() if ln.strip() and not ln.strip().startswith("--")]
        body = "\n".join(lines).strip()
        if body:
            stmts.append(body)
    return stmts


def run_migrations(
    mode: str,
    migrations_dir: Path = DEFAULT_MIGRATIONS_DIR,
    host: str = "localhost",
    port: int = 3306,
    user: str = "root",
    password: Optional[str] = None,
    database: str = "retail_sales_db",
) -> Dict[str, List[str]]:
    migrations = scan_migrations(migrations_dir)
    if mode == "dry-run" and password is None:
        status_map = classify_migrations(migrations, {})
        print(f"[DRY-RUN] Scanned {len(migrations)} migrations (offline preview, no DB connection):")
        for m in status_map["pending"]:
            print(f"  PENDING  {m.version:5s} | {m.filename} | {m.sha256[:12]}...")
        return {k: [x.version for x in v] for k, v in status_map.items()}

    pw = password if password is not None else getpass.getpass(f"MySQL password for {user}@{host}: ")
    conn = pymysql.connect(host=host, port=port, user=user, password=pw, database=database, autocommit=False)
    try:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_MIGRATIONS_DDL)
            conn.commit()
            cur.execute("SELECT version, sha256_checksum FROM schema_migrations;")
            applied_map = {str(r[0]): str(r[1]) for r in cur.fetchall()}

        status_map = classify_migrations(migrations, applied_map)

        if mode == "dry-run":
            print(
                f"[DRY-RUN] applied={len(status_map['applied'])} "
                f"drifted={len(status_map['drifted'])} pending={len(status_map['pending'])}"
            )
            for tag, items in status_map.items():
                for m in items:
                    print(f"  {tag.upper():8s} {m.version:5s} | {m.filename} | {m.sha256[:12]}...")
            return {k: [x.version for x in v] for k, v in status_map.items()}

        if status_map["drifted"]:
            drifted_names = ", ".join(m.filename for m in status_map["drifted"])
            raise RuntimeError(f"Checksum drift detected on already-applied migrations: {drifted_names}")

        if mode == "mark-existing":
            with conn.cursor() as cur:
                for m in status_map["pending"]:
                    cur.execute(
                        """
                        INSERT INTO schema_migrations (version, filename, sha256_checksum, execution_ms)
                        VALUES (%s, %s, %s, 0);
                        """,
                        (m.version, m.filename, m.sha256),
                    )
            conn.commit()
            print(f"[MARK-EXISTING] Recorded {len(status_map['pending'])} migrations.")
            return {k: [x.version for x in v] for k, v in status_map.items()}

        if mode == "apply":
            for m in status_map["pending"]:
                t0 = time.perf_counter()
                stmts = _split_sql_statements(m.path.read_text(encoding="utf-8"))
                with conn.cursor() as cur:
                    for stmt in stmts:
                        cur.execute(stmt)
                    elapsed_ms = max(int((time.perf_counter() - t0) * 1000), 0)
                    cur.execute(
                        """
                        INSERT INTO schema_migrations (version, filename, sha256_checksum, execution_ms)
                        VALUES (%s, %s, %s, %s);
                        """,
                        (m.version, m.filename, m.sha256, elapsed_ms),
                    )
                conn.commit()
                print(f"[APPLIED] {m.version} ({m.filename}) in {elapsed_ms}ms")
            return {k: [x.version for x in v] for k, v in status_map.items()}

        raise ValueError(f"Unsupported mode: {mode}")
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Retail Sales BI — Idempotent SQL Migration Runner")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Show applied/drifted/pending migrations without executing")
    group.add_argument("--mark-existing", action="store_true", help="Record pending migrations without executing DDL")
    group.add_argument("--apply", action="store_true", help="Execute pending migrations and record checksums")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--database", default="retail_sales_db")
    parser.add_argument("--offline", action="store_true", help="Dry-run scan without connecting to MySQL")
    args = parser.parse_args()

    mode = "dry-run" if args.dry_run else ("mark-existing" if args.mark_existing else "apply")
    pw: Optional[str] = None
    if args.offline and mode == "dry-run":
        pw = None
    elif mode != "dry-run" or not args.offline:
        pw = getpass.getpass(f"MySQL password for {args.user}@{args.host}: ")

    run_migrations(
        mode=mode,
        host=args.host,
        port=args.port,
        user=args.user,
        password=pw,
        database=args.database,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
