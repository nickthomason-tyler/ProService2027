# Phase 4, slice 4a: evidence

Written for Nick, 2026-12-04. Design: `docs/design/epl-config.md`. Calls to review: D39 in `docs/DECISIONS.md`.

Slice 4a is the engine and one operation, `fee-template-create`, applied and voided end to end in the sandbox. Workflow, permit type and custom fields (4b) and setup API operations and the review packet (4c) are not started.

## What was built

| Piece | Where | Proven by |
| --- | --- | --- |
| Write-side SQL checker | `guard/sqlwrite.py` | `tests/guard/test_sqlwrite.py`, written first: about 40 refused statements, comment and string cases, CTE writes, `OUTPUT`, `SELECT INTO`, aliases, sqlcmd lines, a prefix and fragment property check |
| Catalog manifest and loader | `catalog/`, `epl_delivery/catalog/loader.py` | `tests/catalog/` (67 cases), including the shipped catalog loading against the approved in-bounds list |
| Run sequence | `config/engine.py` | `tests/config/test_engine.py` against an in-memory database, then the live tests |
| Values from the spec item | `config/builders.py` | `tests/config/test_builders.py` |
| The real `epl-config` server | `config/server.py` | `tests/config/test_config_server.py` offline, `tests/live/test_epl_config_live.py` against the sandbox |
| `get_object_state` | `tyl_epl_db_object_get` on `epl-read`, `db/object_state.py`, `queries/state-fee-template.sql` | `tests/db/test_object_state.py`, `tests/db/test_epl_read_server.py`, the live test |
| Registry `changed_by_login` | `db/registry.py`, `epl env register --changed-by-login` | `tests/db/test_registry.py`, `tests/db/test_env_cli.py` |

The loader and engine were checked by breaking them on purpose (14 loader changes and 14 engine changes, such as skipping the hash check, the key-row comparison or the rollback). Every one is caught by a test.

## Done-when lines for Phase 4, as of slice 4a

| Line | State |
| --- | --- |
| Every proof of concept write is a catalog operation or retired with a reason | Not yet. The fee template (fence-3) is done. Workflow, permit type, custom fields, the five setup API calls and the retired `RESTORE DATABASE` are for 4b and 4c |
| Each write tool has a sandbox integration test: apply, confirm through `get_object_state`, roll back, confirm the prior state | Done for the fee template: `test_apply_then_void_leaves_the_tables_as_they_were`, `test_get_object_state_reports_the_applied_template_and_then_nothing_after_the_void`, `test_the_server_creates_and_voids_a_fee_template_from_an_approved_spec_item` |
| A forced row-count mismatch rolls back and leaves no change log entry | Done offline: `test_a_forced_row_mismatch_rolls_back_and_leaves_no_change_log_entry` and the engine tests for a wrong count and for right-count-wrong-keys. A mismatch cannot be forced against the real database without editing a script, which the hash pin forbids, so the live evidence is the guard test below |
| A script naming an out-of-bounds table, procedure, DDL statement or endpoint fails to load; a changed file fails its `sha256`; a `draft` fails where drafts are not allowed | Done: `tests/catalog/test_loader.py`, and the draft case through the server in `test_a_draft_script_is_refused_where_the_environment_does_not_allow_drafts` |
| The audit log shows every EPL write came from an `epl-config` tool | Shown for the live server test (two `ok` lines for the apply and the void). The cross-check against the database's own history rows is for the slice 4 checkpoint |
| The review packet lists every script | Not yet (4c) |

## Live results in the sandbox

Run on 2026-12-04 with `EPL_LIVE=1`, through `epl-config`'s engine and through the real server with an approved spec item:

- Apply: 1 template, 3 condition groups and 3 template fees committed, 7 rows changed where 7 were expected, change log entry written after the commit with both snapshots.
- `get_object_state`: found the template with its fees in order, library fee names, hidden and online flags, matching the spec item. After the void: not found.
- Void: all rows removed, counts equal to the counts before the apply.
- A guard that throws (an unknown library fee, or a second template with the same name) rolled back with the guard's own message and changed nothing.
- No throwaway rows remain (`CAFEETEMPLATE` has no name starting `ZZ P4`, no open transaction).

## What the live runs found, and fixed

1. **The history triggers need the acting user.** The first void failed with error 515: the DELETE triggers on the three fee template tables write `HISTORYSYSTEMSETUP.CHANGEDBY` from the session's `CONTEXT_INFO`, which only the application sets. The engine now sets it to the author inside the transaction and clears it on every exit. The first attempt cast an `nvarchar` value and failed with error 547 (foreign key to `USERS`); the value must come from a `char(36)` variable. Both are recorded in `docs/epl-schema-notes.md`. This is the same defect the proof of concept hit in `augusta-4b`, now handled once for every operation.
2. **My first two test runs left two throwaway templates in the sandbox** (the void failed, so the `finally` could not remove them). I removed them with the fixed void and confirmed none remain. They, and every apply and void since, left rows in the application's own `HISTORYSYSTEMSETUP` history table, attributed to the `changed_by_login` user. Those history rows are not removed by a void.

## Assumptions and TBDs

- The author is the sandbox login you gave. The registry entry for `echo-sandbox` does not yet carry `changed_by_login`, so the server refuses until a person adds it (the live tests supplied it through `EPL_LIVE_CHANGED_BY_LOGIN`). Add `changed_by_login: <login>` to that entry in `~/.config/epl-delivery/environments.yaml`.
- `fee-template-create` builds fees that always fire and have no inputs. Items with `charge_when` or `input` are refused, and so are fees without `library_fee_existing`. `FEEDESCRIPTION` and the template description are left empty. Whether the application shows an empty description well is not checked.
- `CAFEE.NAME` is assumed unique per library fee; the script refuses a missing or ambiguous name.
- The compared row counts are table-wide, so a background job writing to the same tables at the same moment would cause a false mismatch and a rollback. The agent retries.
- The Phase 3 live denial script (`scripts/evidence/phase3_live_denials.py`) drove the stub server through `EPL_CONFIG_STUB_ROWS_CHANGED`, which no longer exists. It needs rewriting against the real server (the design's "live hook session" item). The offline hook tests do not depend on it.
- `evals/mocks/epl-read/_tools.json` does not list `tyl_epl_db_object_get` yet.
- Not built: `drop_column`, `add_column` and procedure steps in the engine (4b), setup API operations (4c), `docs/review/catalog-v0.md` (4c). The unproven items from the design still stand: which `CUSTOMSAVERPERMITMANAGEMENT` table the application picks, delete endpoints for setup API objects, the proven custom field column types, and packaging `in_bounds_objects.yaml` for an installed plugin (Phase 12).
- Nothing is committed. The Phase 3 commits are not pushed.
