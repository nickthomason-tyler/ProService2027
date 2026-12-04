# Phase 4 checkpoint: Done-when report (2026-12-04)

Written for Nick. Earlier evidence: `slice-4a.md`, `slice-4b.md`, `slice-4c.md`, `setup-api-swagger.md`. Design: `docs/design/epl-config.md`.

## Done-when, line by line

| Line | State | Evidence |
| --- | --- | --- |
| Every proof of concept write is a catalog operation or retired with a reason | **Not met as worded.** Fee template, workflow, permit type and custom field layout are catalog operations. `RESTORE DATABASE` is retired (`docs/source-inventory.md`). The five fence-1 setup API calls (workflow step, workflow action, combo box template, inspection type, fee) are neither built nor retired. You tabled them on 2026-12-04, so they are **deferred**, not retired | `setup-api-swagger.md`: the Web API publishes no create endpoint for any of the five, and the SSO account cannot use the application login |
| Each write tool has a sandbox integration test: apply, confirm through `get_object_state`, roll back, confirm the prior state | Met for all four operations | 28 live tests in `tests/live/test_epl_config_live.py`, passed again on 2026-12-04 |
| A forced row-count mismatch rolls back and leaves no change log entry | Met offline. A mismatch cannot be forced live without editing a hash-pinned script | `tests/config/test_config_server.py` (`test_a_forced_row_mismatch_rolls_back_and_leaves_no_change_log_entry`), plus the engine tests for a wrong count and for right-count-wrong-keys in `tests/config/test_engine.py` |
| Out-of-bounds table, procedure, DDL or endpoint fails to load; a changed file fails its `sha256`; a `draft` fails without `allow_draft_scripts` | Met | `tests/catalog/test_loader.py`, `tests/config/test_config_server.py` |
| The audit log shows every EPL write came from an `epl-config` tool | Met for the server runs, see the cross-check below. Limit: the cross-check ran two of the four operations through the server | below |
| The review packet lists every script | Met for the four SQL operations. The five setup API operations are listed as not built | `docs/review/catalog-v0.md`, `tests/catalog/test_review_packet.py` |

Offline suite on 2026-12-04: `scripts/check.sh` passed (1,911 passed, 51 skipped, hygiene 0 findings, plugin validation passed). No `ZZ P4` row remains in the sandbox (fee template, workflow, permit type, work class, layout: 0 each).

## Audit log against the database's own history

The question: does every setup change in the database trace to a line in the `epl-config` audit log, and the reverse?

Method. Two live tests drive the real `epl-config` server from an approved spec item (`fee-template-create`, then `custom-field-layout-create`), each applying and voiding. I ran only those two on 2026-12-04 and read the audit file they wrote. Then I read every row of `HISTORYSYSTEMSETUP` (the application's own setup history, written by triggers) in a window around the runs, for all users. `CHANGEDON` is in UTC, the same clock as the audit line times.

| Audit line (UTC start) | Tool | Rows changed | History rows that followed |
| --- | --- | --- | --- |
| 22:25:04.5 | create, fee template | 7 | 4 added at 22:25:06.2 |
| 22:25:05.8 | void, fee template | 7 | 4 deleted at 22:25:07.6 |
| 22:25:07.8 | create, layout | 9 | 6 added at 22:25:09.96 |
| 22:25:09.9 | void, layout | 9 | 6 deleted at 22:25:11.9 |

Result:
- 20 history rows in the 40 second window. All 20 belong to those four changes, all attributed to the registry's `changed_by_login`, and they appear in the same order as the audit lines.
- No row from any other user in the window, including the application's own service account.
- Every audit line has history rows, and every history row has an audit line.
- Each group lands about 1.7 to 2.2 seconds after its audit line's start time, so the layout's added rows (22:25:09.96) land just after the layout void's audit start (22:25:09.9). I matched by order and by the record names, not by time alone. I read the lag as the machine clock difference plus the connection and fingerprint check before the write, and did not separate the two.
- Condition groups (3 of the 7 fee template rows) and the column DDL have no history rows, so row counts differ from the engine's rows changed. The match is by change, not by count.

What this does not show:
- Permit type and workflow were exercised through the engine in the live tests but not through the server in this cross-check. They use the same wrapper.
- It shows this window only. It does not prove nothing else wrote to the sandbox at other times. The earlier live-test and fence proof of concept runs predate the tool.
- Tables with no history trigger would not appear here.

## Open items carried out of Phase 4

- **Development review** of `docs/review/catalog-v0.md` is not done, so every operation stays `draft`. Open: the custom value saver table thresholds and order, and which `PMPERMITTYPE` columns must not be copied (`docs/review/permit-type-columns.md`).
- **Setup API operations:** blocked on a Swagger group that carries setup endpoints and a local (non-SSO) application user, or confirmation that the token alone works.
- `scripts/evidence/phase3_live_denials.py` still drives the removed stub and needs rewriting for the real server.
- `in_bounds_objects.yaml` packaging for an installed plugin is Phase 12.
- `get_object_state` does not report the work class description.
- The registry entry for `echo-sandbox` carries `changed_by_login`, so the server no longer needs `EPL_LIVE_CHANGED_BY_LOGIN` outside the live tests that use their own registry.

## Assumptions and TBDs

- Assumption: deferring the five setup API calls is accepted (you said "table the API portion for now").
- Assumption: `HISTORYSYSTEMSETUP` is a fair independent record of setup changes for these tables.
- TBD: Development's answers on the saver table and the permit type columns.
- TBD: the setup API Swagger group and a local application user.
- TBD: your confirmation that Phase 4 can close with the deferral and the open Development review.
