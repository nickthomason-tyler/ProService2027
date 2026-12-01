# Phase 0 query log

Every Phase 0 query against EPL, in order. Phase 0 is read-only, and every query goes through the read-only query path: the `query` or `check` command of CSProServices' `connections/epl_sql.py`, run in place with `--env <ProServices2027 .env>`. Server names, login names and passwords are never written here.

| # | Date | Command | Purpose | Result |
| --- | --- | --- | --- | --- |
| 1 | 2026-11-30 | `epl_sql.py --env <ProServices2027 .env> check` (one SELECT of server name, database name, login name and version, inside a rolled-back transaction) | Connectivity check | Failed: TCP connection to the sandbox timed out. A second test showed that no outbound TCP connection works from the build session's network sandbox, including to a public host. No data was read |
| 2 | 2026-11-30 | The same `check`, requested outside the network sandbox | Connectivity check | Not run: the request was denied by the session's permission classifier. Waiting for Nick to decide how to grant access |

No write was attempted. No other command of `epl_sql.py` was run.
