# Phase 4, slice 4b: evidence

Written for Nick, 2026-12-04. Design: `docs/design/epl-config.md`. Calls to review: D40 in `docs/DECISIONS.md`. Slice 4a: `slice-4a.md`.

Slice 4b adds three catalog operations to the engine from 4a: `workflow-create`, `permit-type-create` and `custom-field-layout-create`. The permit type needed a procedure step in the engine and a variable row count. The layout needed typed DDL. Slice 4c (setup API operations, the library fees and pick lists the 4b operations cannot create, and `docs/review/catalog-v0.md` for Development) is not started.

## What was built

| Piece | Where | Proven by |
| --- | --- | --- |
| `workflow-create` (template, steps, actions from existing library steps and actions) | `catalog/sql/workflow-create.*.sql`, `builders._workflow` | `tests/config/test_builders.py`, live: apply 6 rows expected and changed, void restores counts, 4 guards, an ambiguous library name refused |
| `permit-type-create` (type, work classes reused or created, links, contact types, role security) | `catalog/sql/permit-type-create.*.sql`, `builders._permit_type` | live: apply 1 + 1 + 2 + 4 + 14 rows changed where the same were expected, void restores counts, 6 guards and a duplicate name refused |
| Procedure step and variable row count in the engine and loader | `config/engine.py` (`_compare_variable`), `catalog/loader.py` (`min`, `procedure`, `procedure_calls`) | `tests/config/test_engine_procedures.py` (12 cases, 2 added after the mutation check) |
| `custom-field-layout-create` (layout, fields, controls, pick lists copied from an existing combo box template, storage columns) | `catalog/sql/custom-field-layout-create.*.sql`, `builders._custom_field_layout` | live: apply 1 + 2 + 2 + 1 + the template's values + 2 columns, void restores counts and drops the columns, 4 guards, and the same through the real server from an approved spec item |
| Typed DDL (`add_column`, `drop_column`, over a list of columns) | `catalog/loader.py` (`DdlStep`, `ddl_steps`), `config/engine.py` (`_run_ddl`, `_verify_ddl`) | `tests/catalog/test_loader.py`, `tests/config/test_engine_ddl.py` (11 cases) |
| Lock timeout | `config/engine.py` (`SET LOCK_TIMEOUT 8000`) | `tests/config/test_engine_ddl.py`, and live (see finding 1) |
| `tyl_epl_db_object_get` for `workflow`, `permit_type`, `custom_field_layout` | `db/object_state.py`, `queries/state-*.sql` (pinned in `queries/manifest.json`) | `tests/db/test_object_state.py`, live: found after apply, not found after the void |
| Mock tool list for evals now names `tyl_epl_db_object_get` | `evals/mocks/epl-read/_tools.json` | 4a cleanup item |

Checks: the full offline suite and `scripts/check.sh` pass. The 28 live tests in `tests/live/test_epl_config_live.py` pass against the sandbox (three consecutive full runs), and no `ZZ P4` row, column or work class remains.

## Mutation check

I broke the new loader, engine and builder code on purpose (18 changes, such as skipping the post-DDL verification, the held-value check, the already-exists check, the column count, the column name and type checks, the lock timeout, and each variable-count comparison, and the builder's refusal of unproven field settings, online layouts and duplicate columns). Two survived at first (the rollback count check and the "key rows already there before an apply" check); I added a test for each and all 18 are now caught.

## Findings

1. **The running application blocks writes to workflow templates.** Its own session reads `WFTEMPLATE` continuously, and a delete of a workflow waited on it (and it on us) until the driver's connection died after about 30 seconds. That left 8 throwaway `ZZ P4` workflows in the sandbox, which I removed through the catalog's own rollback. The engine now sets an 8 second lock timeout, rolls back, and tells the agent "the application held a lock on these rows for more than 8 seconds; nothing was changed, try again". It can happen on a real run. Details: `docs/epl-schema-notes.md`, "The application takes locks on setup tables".
2. **`PMPERMITTYPE.TABLENAME` does not choose the custom value table.** It is empty on all 44 permit types. Each field column is in exactly one of the seven numbered tables, and table 7 has only 42 columns, so the application does not fill them in order either. How it chooses is still unproven. `custom-field-layout-create` adds to the first table, as the fence proof of concept did (the application stored and read values there on a real permit). This needs Development's answer or a UI snapshot comparison before the operation is `reviewed`.
3. Library names are not unique (2 workflow steps, 10 action name and type pairs), and 39 layout names repeat. A spec that names one of the duplicated library rows is refused until someone says which row is meant.
4. The proof of concept's workflow rollback guard (`NOT IN (NULL)`) never fired. The catalog's rollback tests the id directly.

## Spec gaps for you to decide

The builders refuse what the operation cannot build and say why, instead of guessing. Each refusal is a spec field with no proven column or an operation that is not built:

- **Permit type:** `clone_from_existing` is required (the type copies about forty settings from an existing type that the spec does not hold, so someone must name the source). Refused: `role_security_like_existing`, `online_apply_type`, `required_licenses`, `required_documents`; on a work class `allow_review_online`, `default_assigned_to`, `renewal_fee_template`. The spec has no required flag or default-online flag for a contact type, so every contact type is optional and not the default online type. `description` maps to `FRIENDLYNAME` (150 characters). At least one contact type is required.
- **Workflow:** a Create Sub Permit action is refused (it points at a work class that does not exist yet).
- **Custom field layout:** only internal layouts, and two field kinds: a Text Box with field type Whole Number (an `int` column) and a Combo Box over an existing combo box template (an `nvarchar(36)` column). Refused: online layouts, `tab`, `required`, `show_online`, `feeds_fee`, `default_value`, `field_tip`, a new pick list item (`pick_list`), and every other control and field type. The spec has no field order, so fields are laid out in item id order, 70 pixels apart.

## Done-when lines for Phase 4, as of slice 4b

| Line | State |
| --- | --- |
| Every proof of concept write is a catalog operation or retired with a reason | Fee template, workflow, permit type and custom fields are catalog operations. Not yet: the five setup API calls (library fees and others) and the retired `RESTORE DATABASE` (4c) |
| Each write tool has a sandbox integration test (apply, confirm through `get_object_state`, roll back, confirm the prior state) | Done for all four operations |
| A forced row-count mismatch rolls back and leaves no change log entry | Done offline, as in 4a |
| A script naming an out-of-bounds table, procedure, DDL statement or endpoint fails to load; a changed file fails its `sha256`; a `draft` fails where drafts are not allowed | Done, with new loader cases for DDL over a list |
| The audit log shows every EPL write came from an `epl-config` tool | Shown for the live server runs (fee template and layout). The cross-check against the database's history rows is for the slice 4 checkpoint |
| The review packet lists every script | Not yet (4c) |

## Assumptions and TBDs

- Every catalog operation is a `draft`. Nothing is `reviewed` until Development reviews the packet and you confirm.
- I did not edit `config/in_bounds_objects.yaml` (version 1, which you approved). Its note that the saver table choice is unproven still stands and is now stronger (finding 2). No object was added to it in 4b.
- Layout positions (left 10, 220 wide, top 10 and 70 apart, heights 60 and 57), the 900 pixel width and 500 pixel minimum height are copied from the fence proof of concept. A combo box copies the template's active values at the time of the apply.
- A layout created here has not been opened in the Admin UI designer, and no permit was created from it. The fence proof of concept did both for its layout; this operation's rows were compared with it only through the live row checks.
- The compared row counts are table-wide, so a background write to the same tables at the same moment gives a false mismatch and a rollback. The agent tries again.
- A drop that is refused because a permit holds a value is proven offline only; no live permit holds a value in a throwaway column.
- Not built: the `fee_template` state of existing templates beyond what `get_object_state` returns, setup API operations, `docs/review/catalog-v0.md`, `scripts/evidence/phase3_live_denials.py` rewritten for the real server, packaging `in_bounds_objects.yaml` (Phase 12).
- Nothing is committed. The Phase 3 commits are not pushed.
