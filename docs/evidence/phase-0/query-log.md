# Phase 0 query log

Every Phase 0 query against EPL, in order. Phase 0 is read-only, and every query goes through the read-only query path: the `query` or `check` command of CSProServices' `connections/epl_sql.py`, run in place with `--env <ProServices2027 .env>`. Server names, login names and passwords are never written here.

| # | Date | Command | Purpose | Result |
| --- | --- | --- | --- | --- |
| 1 | 2026-11-30 | `epl_sql.py --env <ProServices2027 .env> check` (one SELECT of server name, database name, login name and version, inside a rolled-back transaction) | Connectivity check | Failed: TCP connection to the sandbox timed out. A second test showed that no outbound TCP connection works from the build session's network sandbox, including to a public host. No data was read |
| 2 | 2026-11-30 | The same `check`, requested outside the network sandbox | Connectivity check | Not run: the request was denied by the session's permission classifier. Waiting for Nick to decide how to grant access |
| 3 | 2026-12-01 | `epl_sql.py --env <ProServices2027 .env> check`, allowed outside the network sandbox by Nick's rule in `.claude/settings.local.json` (only `check` and `query --file` on this folder) | Connectivity check | Connected. SQL Server 2019 |
| 4 | 2026-12-01 | `query --file proving-queries/00-environment.sql` | ENV-1 to ENV-3 | Succeeded |
| 5 | 2026-12-01 | `query --file proving-queries/01-permit-type.sql` | PT-1 to PT-4 | Succeeded |
| 6 | 2026-12-01 | `query --file proving-queries/02-custom-field.sql` | CF-1 to CF-5 | Succeeded |
| 7 | 2026-12-01 | `query --file proving-queries/03-workflow.sql` | WF-1 to WF-5 | Succeeded |
| 8 | 2026-12-01 | `query --file proving-queries/04-fee.sql` | FE-1 to FE-4 | Succeeded |
| 9 | 2026-12-01 | `query --file proving-queries/05-inspection-type.sql` | IN-1 to IN-4 | Succeeded |
| 10 | 2026-12-01 | `query --file proving-queries/06-review-type.sql` | RV-1 to RV-4 | Succeeded |
| 11 | 2026-12-01 | `query --file proving-queries/07-procedures.sql` | PR-1 to PR-3 | Succeeded |
| 12 | 2026-12-01 | `query --file proving-queries/08-follow-ups.sql` | FU-1 to FU-7 | Failed with SQL Server error 130 (an aggregate over a subquery in FU-6). The batch stopped and returned no rows. FU-6 was rewritten as a join |
| 13 | 2026-12-01 | `query --file proving-queries/08-follow-ups.sql` (corrected) | FU-1 to FU-7 | Succeeded. FU-3 selects setting names and value lengths only |
| 14 | 2026-12-01 | `query --file proving-queries/09-release.sql` | REL-1, REL-2 | Succeeded. REL-2 reads one setting value, the server build number |

No write was attempted. No other command of `epl_sql.py` was run. Every query ran through `query` or `check`, which reject anything but reads and run inside a rolled-back transaction.

UI evidence: on 2026-12-01 Nick signed in to the sandbox UI in the Playwright browser. The build session never read or typed the credentials. `sandbox-login.png` captures the page header only.
