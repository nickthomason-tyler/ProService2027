# Phase 3 evidence: guardrails for writes

Run on 2026-12-04 with Claude Code 2.1.327. Design calls are D38. The live record is `docs/evidence/phase-3/live-denials.md`, produced by `scripts/evidence/phase3_live_denials.py`.

## Done-when lines

| Line | Evidence |
| --- | --- |
| A table-driven test feeds recorded hook input to each hook and passes for every listed case | `tests/guard/test_write_hooks.py` (83 cases), run through `scripts/hooks/run-guard.sh` under `PATH=/usr/bin:/bin` and the system python3. Every case in the line is a row: unregistered target, fingerprint mismatch, a kind other than `sandbox`, `test` or `implementation` (production and an unknown kind), unapproved item (an unapproved version, an item not in the version, a version edited after approval), stale version, Validation calling a write tool (as an agent and as a session), a consultant tool calling a write tool, a hook script exception, a read tool allowed, and an approved write to the sandbox allowed. Stop and SubagentStop have 18 rows each |
| The R1 Bash and `.env` cases stay in the table as regressions | `tests/guard/test_hook_table.py` (57 cases) still passes unchanged apart from the hook set and the matcher list, which now include `epl-config` and `Stop` |
| In a live session you ask for each forbidden action and the transcript shows the denial with its reason | `live-denials.md`: 9 denials across 7 sessions, each with the guard's one-line reason. The two approved writes and the configuration agent's write were allowed |
| Every tool call from that live session appears in the audit log, in order | `live-denials.md`, "The audit log for the same sessions": every call in every transcript is in `audit/tool-calls.jsonl`, in the transcript's order. The consultant and configuration sessions also show the `agent_type` Claude Code sent |
| The `Stop` hook blocks a finish while a stubbed failure is open, and allows it once the failure is cleared | Offline: `test_an_open_failure_is_cleared_once_the_pass_is_recorded`. Live: 5 blocks while the failure was open, then the loop breaker released the session; with a passing result recorded the same prompt finished with no block |

Also done:

- Step 1: the hooks are in the R1 guard package (`guard/write.py`, `guard/stop.py`) and registered in `hooks/hooks.json`, with the PreToolUse matcher written from the tool names the stub server registers and a live session showed (`mcp__plugin_epl-delivery_epl-config__tyl_epl_config_change_set_create` and `..._void`).
- Step 2: every handler fails closed. A forced exception (`EPL_GUARD_TEST_RAISE`) denies a write and blocks a stop, and a results file that cannot be read blocks a stop. All five hook entries set `onFailure: block`.
- Step 3: the post hook logs the change set, whether it committed, and rows expected against rows changed for each `epl-config` result, and flags a mismatch to the agent as `additionalContext` (shown live). The audit line holds no snapshot.
- Step 4: two stub tools in a new `epl-config` server. They open no database.

## Tests that prove the tests

Each rule was removed in turn and the matching test went red: role, target binding, fingerprint, content hash, stale version, open failure, change log, and the loop breaker. A live run also found a defect no test had: the stub server failed to start because the SDK could not resolve a local type alias. `tests/config/test_stub_server.py` now builds the server, lists its tools and calls them.

## Limits to know

- The hook allows a write when no server has logged a fingerprint check for the environment. The `epl-config` server in Phase 4 checks the registry and fingerprint itself before it runs anything (D20, D38 item 2).
- The fingerprint-mismatch live session used a log line written by the script in the form `epl-read` writes. `tests/db/test_epl_read_server.py` now pins that form on a real mismatch.
- A live row-count flag is a warning to the agent, not a block (D38 item 8).
- Claude Code caches a failed MCP server for 15 minutes ("recent failure cached"). After fixing a server that failed to start, wait it out or edit the plugin config before rerunning a live session.
- The stub tools mean this build must not be released. `CHANGELOG.md` says so under "Unreleased".

## Assumptions and TBDs

- The pinned spec version comes from `EPL_SPEC_VERSION`, set by the orchestrator in Phase 7. Until then the latest approved version is the pin (D38 item 1).
- The configuration agent does not exist yet (Phase 5). The live sessions used probe agents named `configuration` and `permit-audit-probe` to show how the hook reads `agent_type`.
- The fix-loop cap of 3 (O6) and the release after 5 blocks (D38 item 7) are config values for Nick to tune.
