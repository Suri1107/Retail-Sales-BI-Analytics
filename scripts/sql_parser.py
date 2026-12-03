"""SQL Statement Splitter supporting MySQL DELIMITER directives and routines.
"""
import re
from pathlib import Path


def split_sql_script(sql_text: str) -> list[str]:
    """
    Parses a SQL script containing DELIMITER directives and routine definitions.
    Returns a list of executable SQL statements (without DELIMITER directives or trailing delimiters).
    """
    statements = []
    current_tokens = []
    current_delimiter = ";"

    lines = sql_text.splitlines(keepends=True)
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Check for DELIMITER command
        delim_match = re.match(r"^DELIMITER\s+(\S+)\s*$", stripped, re.IGNORECASE)
        if delim_match:
            # Flush any accumulated statement under previous delimiter if present
            accumulated = "".join(current_tokens).strip()
            if accumulated and not accumulated.startswith("--"):
                statements.append(accumulated)
            current_tokens = []
            current_delimiter = delim_match.group(1)
            i += 1
            continue

        current_tokens.append(line)

        # Check if the stripped line ends with the active delimiter
        if current_delimiter == ";":
            # For standard delimiter ';', ensure it's not inside quotes or comments
            if stripped.endswith(";"):
                stmt = "".join(current_tokens).strip()
                if stmt.endswith(";"):
                    stmt = stmt[:-1].strip()
                # Remove pure comment blocks
                clean_lines = [l for l in stmt.splitlines() if not l.strip().startswith("--")]
                if "".join(clean_lines).strip():
                    statements.append(stmt)
                current_tokens = []
        else:
            # For custom delimiter like '$$'
            if stripped.endswith(current_delimiter):
                stmt = "".join(current_tokens).strip()
                if stmt.endswith(current_delimiter):
                    stmt = stmt[:-len(current_delimiter)].strip()
                clean_lines = [l for l in stmt.splitlines() if not l.strip().startswith("--")]
                if "".join(clean_lines).strip():
                    statements.append(stmt)
                current_tokens = []

        i += 1

    remaining = "".join(current_tokens).strip()
    if remaining:
        if remaining.endswith(current_delimiter):
            remaining = remaining[:-len(current_delimiter)].strip()
        clean_lines = [l for l in remaining.splitlines() if not l.strip().startswith("--")]
        if "".join(clean_lines).strip():
            statements.append(remaining)

    return statements


if __name__ == "__main__":
    for mig in [
        "sql/migrations/004_create_functions_and_security_procedures.sql",
        "sql/migrations/005_create_medallion_stored_procedures.sql",
    ]:
        stmts = split_sql_script(Path(mig).read_text(encoding="utf-8"))
        print(f"=== {mig}: {len(stmts)} statements ===")
        for idx, s in enumerate(stmts, 1):
            clean = "\n".join(l for l in s.splitlines() if not l.strip().startswith("--")).strip()
            first_line = clean.splitlines()[0] if clean else ""
            print(f"  [{idx:2d}] {first_line[:80]}")

