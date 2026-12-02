# Phase 8b evidence

Collected on 2026-12-02. Plugin version 0.0.5. Phase 8b is R3 steps 3 and 4 (D22): the `legacy-read` server and the CityView `legacy-profile` adapter, writing client profile items. Implementation calls are D29.

## Done-when lines (R3 lines 1, 2 and 4, Phase 8 step 2b)

| Done-when line | Holds | Evidence |
| --- | --- | --- |
| A golden test runs the CityView adapter against a synthetic CityView fixture and matches the expected profile | Yes | `tests/legacy/test_cityview_adapter.py` (40 tests): a synthetic Example County CityView database (`tests/fixtures/cityview/database.json`) produces exactly the 11 golden CSVs and the golden profile records in `tests/fixtures/cityview/expected/`; files 10 and 11, the master list, the issues and the control totals are also checked by hand; the workbook passes the ported `check_export.py` cell check. `tests/legacy/test_legacy_read_server.py::test_the_real_cityview_adapter_runs_end_to_end_through_the_server` runs the same fixture through the MCP tool: every adapter read reaches the connection through the lexer, each in its own rolled-back transaction, and the CSVs, items and ledger row match |
| A one-time local check compares sorted rows of CSV files 1 to 11 from the adapter with a same-day run of the original script on the same database, under `clients/milton/`. Nothing from it is committed | Preview only | Run on 2026-12-02 against the registered CityView database, with the client record under `clients/milton-ga/` (gitignored). `scripts/evidence/cityview_compare.py` compared the adapter's files with the original script's existing output of 12 November on the same database, not a same-day run: row counts agree in all 11 files, 9 files match row for row after sorting, and files 1 and 7 differ in three cells, each a text column the original cut at 256 characters (the original value is a prefix of the adapter's). A same-day run of the original waits on Nick's choice |
| Every R1 denial case still passes, with `legacy-read` added to the table | Yes | `tests/guard/test_hook_table.py` (55 cases) now also feeds a valid `legacy-read` call (allowed), an unknown adapter and a bad environment id (denied) through the real wrapper on the system `python3`; the matcher test covers the `legacy-read` tool. The server enforces the same rules with no hook (`test_an_unknown_adapter_is_refused`, `test_an_environment_that_is_not_bound_is_refused`) |
| Client profile items from the legacy system, each with `source` of type `legacy` and a confidence (Phase 8 step 2b) | Yes | `legacy_profile` items: source type `legacy`, evidence `Confirmed` citing the `legacy_extract` ledger row, confidence high (`tests/legacy/test_legacy_profile_item.py`, 7 tests; `test_a_sync_files_outputs_the_extract_and_proposed_items`). A re-run on unchanged data keeps a confirmed item confirmed; changed data returns it to proposed |

## Evals

`claude plugin eval plugin/epl-delivery --no-publish --tag legacy-profile`, 3 cases, 2 runs per arm. Written before the skill: with no skill the plugin passed 2 of 3 cases on its tool descriptions alone, and failed the re-run case. With the first skill text, the profiling case aborted on both runs: the skill asked for open questions without showing their shape, so the agent left out `attributes`. With the item shape and an example added, all three cases passed every run (mean delta 1.0 over the baseline, $1.36).

| Case | With plugin | Without |
| --- | --- | --- |
| legacy-profile-profiles-a-bound-legacy-system | 1, 1 | 0, 0 |
| legacy-profile-needs-a-bound-legacy-environment | 1, 1 | 0, 0 |
| legacy-profile-reports-a-rerun-without-duplicates | 1, 1 | 0, 0 |

## D20 checks on `legacy-read`

Started with `--transport streamable-http --port 8773`: `GET /health` returned `{"status":"ok","service":"legacy-read","version":"0.0.5"}`, `initialize` returned `serverInfo` `legacy-read` 0.0.5, and `tools/list` returned `tyl_epl_legacy_config_sync`. Its name passes the Tyler pattern and fits 64 characters with the plugin prefix (`test_the_server_offers_one_tool_with_a_tyler_name_that_fits`).

## Live run and defects found

The live run on 2026-12-02 profiled every CityView record type into proposed `legacy_profile` items in about 7 seconds, and the profile checks report nothing on them. Two defects surfaced that the synthetic fixture could not show, each fixed test-first:

1. A re-run on the same data added a ledger row and returned every item to proposed: the inspection catalog's `ORDER BY` has ties, so the database returned tied rows in another order. The ledger copy of the extract now sorts each file's rows under its header, so the checksum depends on the data only (`test_rows_returned_in_another_order_are_the_same_extract`); a second live run then left all items unchanged and added no ledger row.
2. `epl profile validate` raised a KeyError on `legacy_profile`: the duplicate check had no key for the new kind. It now keys on environment and record type code, and a test checks that every profile kind has a key.

## What is waiting

1. Nick's choice on the comparison: accept the preview against the 12 November output, or have the original script run the same day on the same database, then `cityview_compare.py` again.
