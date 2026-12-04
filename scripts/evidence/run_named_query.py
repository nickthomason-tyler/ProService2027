"""Run one reviewed named query against a registered environment through the read path, and print a summary.

    .tools/bin/uv run python -m scripts.evidence.run_named_query --env echo-sandbox --query audit-fees \
        [--param Name=value] [--rows N]

The run goes through `ReadSession.run_named` (read-only lexer, rolled-back transaction, row budget), the same code
`epl-read` uses. It prints column names, row counts and, with --rows N, the first N rows of each result set, so run
it only on a sandbox or an environment you may read.
"""

from __future__ import annotations

import argparse
import json
import sys

from epl_delivery.db import allowlist, connection, library, registry
from epl_delivery.db.reads import ReadSession


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env", required=True)
    parser.add_argument("--query", required=True)
    parser.add_argument("--param", action="append", default=[], help="Name=value")
    parser.add_argument("--rows", type=int, default=0)
    parser.add_argument("--max-rows", type=int, default=1000)
    args = parser.parse_args()
    reg = registry.load()
    env = reg.get(args.env)
    conn = connection.open_connection(env, connection.credentials(env, reg.env_file(env.id)))
    try:
        cursor = conn.cursor()
        connection.check_fingerprint(env, cursor)
        cursor.close()
        session = ReadSession(conn, env.id, allowlist.load(), row_budget=100000)
        sql, values = library.load().get(args.query).bind(dict(p.split("=", 1) for p in args.param))
        result = session.run_named(sql, values, args.max_rows)
    finally:
        conn.close()
    for i, s in enumerate(result["result_sets"], 1):
        print(f"result set {i}: {len(s['rows'])} rows, truncated={s['truncated']}, columns={s['columns']}")
        for row in s["rows"][: args.rows]:
            print("  ", json.dumps(row, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
