"""Run docs/evidence/phase-9/proving-queries/10-setup-rules.sql against a registered environment and print the
counts as Markdown (Phase 9 step 4). Read-only: each SELECT goes through ReadSession.query, which refuses
anything but allowlisted configuration tables, runs inside a rolled-back transaction and masks LASTCHANGEDBY.

    uv run python -m scripts.evidence.setup_rule_proofs --env epl-baseline > docs/evidence/phase-9/setup-rules-proof.md
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from epl_delivery.db import allowlist, connection, registry
from epl_delivery.db.reads import ReadSession

SQL_FILE = Path(__file__).resolve().parents[2] / "docs/evidence/phase-9/proving-queries/10-setup-rules.sql"


def queries(text: str) -> list[tuple[str, str, str]]:
    out = []
    for block in re.split(r"(?m)^-- (?=SR-\d+:)", text)[1:]:
        head, _, body = block.partition("\n")
        qid, _, description = head.partition(": ")
        sql = "\n".join(line for line in body.splitlines() if not line.startswith("--")).strip()
        out.append((qid.strip(), description.strip(), sql))
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", default="epl-baseline")
    args = parser.parse_args()
    reg = registry.load()
    env = reg.get(args.env)
    conn = connection.open_connection(env, connection.credentials(env, reg.env_file(env.id)))
    try:
        cursor = conn.cursor()
        connection.check_fingerprint(env, cursor)
        cursor.close()
        session = ReadSession(conn, env.id, allowlist.load(), row_budget=200)
        print(f"# Setup-guide rules against `{env.id}` ({env.kind}, purpose {env.purpose})\n")
        print("Counts only, from `10-setup-rules.sql` through the read-only path.\n")
        for qid, description, sql in queries(SQL_FILE.read_text(encoding="utf-8")):
            result = session.query(sql, max_rows=5)
            row = dict(zip(result["columns"], result["rows"][0], strict=True))
            print(f"- **{qid}** {description}: " + ", ".join(f"{k} {v}" for k, v in row.items()))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
