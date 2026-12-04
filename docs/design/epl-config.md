# Design: the `epl-config` write path and the script catalog (Phase 4)

Status: draft for Nick's review, 2026-12-04. Nothing is built. Phase 4 is the first phase that writes to EPL, so this is written before any code. It replaces the Phase 3 stub server. Section 10 lists the decisions only Nick can make.

## 1. Purpose

Give the Configuration agent exactly one way to change an EPL environment: a catalog tool that applies one reviewed script for one approved spec item, proves what it changed, logs it, and can undo it. No tool accepts SQL text, a table name or a URL from an agent (D5).

What Phase 4 must deliver, from `PLAN.md`: `get_object_state` on `epl-read`; the catalog manifest and loader; the `epl-config` server running the fixed sequence; every proof of concept write turned into a catalog operation or retired with a reason; a sandbox integration test per write tool (apply, confirm, roll back, confirm the prior state); a forced row mismatch that rolls back and logs nothing; and a review packet for Development.

## 2. What the proof of concept wrote, and what each becomes

| POC changeset | Writes | Becomes |
| --- | --- | --- |
| `fence-3` fee template | `CAFEETEMPLATE`, `CACONDITIONGROUP`, `CAFEETEMPLATEFEE`, cache | `fee_template` operation. The simplest, so it is built first |
| `fence-4` workflow | `WFTEMPLATE`, `WFTEMPLATESTEP`, `WFTEMPLATESTEPACTION`, cache | `workflow` operation |
| `fence-5` case type | `PMPERMITTYPE`, `PMPERMITWORKCLASS`, `PMPERMITTYPEWORKCLASS`, `PMCONTACTTYPEREF`, role security by procedure, cache | `permit_type` operation (with its work classes) |
| `fence-2` custom fields | `CUSTOMFIELDLAYOUT`, `CUSTOMFIELD`, `CUSTOMFIELDOBJECT`, pick lists, two `ALTER TABLE ... ADD` columns, cache | `custom_field_layout` operation. Carries the DDL, so it is built last of the SQL operations |
| `fence-1` prerequisites | Five setup API endpoints (workflow step, workflow action, combo box template, inspection type, fee) | Setup API operations, blocked on decision 10.1 |
| `restore-epl-research` | `RESTORE DATABASE` | Retired. Never a catalog operation (in-bounds list, `not_proposed`) |

Each of the POC's `apply.sql`, `rollback.sql` and `verify.sql` carries GUID and user id literals, its own `BEGIN TRAN` and `COMMIT`, an `EXEC` of the cache procedure, and in one case dynamic SQL. None of that survives as written (sections 4 and 5).

## 3. The catalog

One folder in the plugin, loaded the way the query library is (`plugin/epl-delivery/queries/`, D28):

```
plugin/epl-delivery/catalog/
  manifest.json          one entry per operation
  sql/<id>.apply.sql     the reviewed script
  sql/<id>.rollback.sql  its reviewed undo
  payloads/<id>.json     for a setup API operation: the request template
```

A manifest entry holds what `docs/ARCHITECTURE.md` "Script catalog" already lists, made concrete:

| Field | Meaning |
| --- | --- |
| `id`, `version`, `description` | Stable id (`fee-template-create`), a version that moves with any change, one sentence |
| `kind` | The spec item kind it builds (`fee_template`, `workflow`, `permit_type`, ...) |
| `parameters` | Typed: name, type (`guid`, `text` with a length, `int`, `bool`, list of these), and whether the spec item supplies it. Bound by the driver as `DECLARE @Name type = %s;` exactly as the read library does, never spliced into SQL |
| `writes` | Per table: the operations used (`insert`, `delete`, `update`), the key column, which parameter holds the keys, and the expected change in row count as a formula over the parameters (`+1`, `+len(fee_ids)`) |
| `ddl` | Typed steps, not SQL text: `add_column {table, column, type}` and `drop_column`. The tool builds the statement itself from validated parts |
| `procedures` | Typed calls: name, arguments from parameters. The tool executes them after the script |
| `cache_classes` | The cache class names to queue. The tool calls `USP_OBJECTCACHESTAGING_INSERT_BULK` itself |
| `endpoints` | For a setup API operation: method, path and the payload template |
| `rollback` | The rollback script id, and what makes it refuse (a dependent exists) |
| `status`, `reviewer`, `reviewed_at` | `draft` or `reviewed`. `draft` runs only where the environment sets `allow_draft_scripts` (the sandbox). Only Nick changes it to `reviewed` (O4) |
| `sha256` | Of the apply script, the rollback script and the payload. A mismatch fails the load |

The loader refuses an entry when: a file does not match its `sha256`; a table, procedure, DDL step or endpoint is not in `config/in_bounds_objects.yaml`; the script touches an object the entry does not declare (section 4); a parameter is used but not declared; or a `reviewed` entry has no reviewer. These are the Done-when lines for the loader, each a unit test with a bad fixture.

`config/in_bounds_objects.yaml` is version 1 (D21). It names the tables for fence-2 to 5 and the cache and role procedures. The custom field DDL names `CUSTOMSAVERPERMITMANAGEMENT` only, and the file says the table choice is unproven. Section 7 deals with that.

## 4. What a script may contain

The script is a plain `.sql` file, but a much smaller language than the POC's:

- Allowed: `DECLARE` is added by the driver, not the file. The file may hold `IF EXISTS (...) THROW ...` guards, `INSERT`, `UPDATE`, `DELETE`, and `SELECT` inside guards or `INSERT ... SELECT`.
- Not allowed in a file: `BEGIN TRAN`, `COMMIT`, `ROLLBACK`, `SET XACT_ABORT` (the tool owns the transaction), `EXEC` (the tool runs procedures from the manifest), `ALTER` and any other DDL (typed steps), dynamic SQL, `USE`, three- and four-part names, `OPENROWSET` and friends, `xp_` procedures, and every other rule `guard/sqllex.py` already enforces.
- Every `INSERT`, `UPDATE` and `DELETE` target must be a table the entry declares for that operation. A `SELECT` may read any table, as the read path can.

This needs a write-side checker next to `sqllex.py`: it uses the same tokenizer, classifies each statement, extracts the target table of every write, and compares the set with the manifest. It is the new piece of security code in this phase, so it gets the same treatment as the read lexer: a bypass suite built before the implementation (comments, string literals, `;` tricks, CTE writes, `OUTPUT INTO`, `MERGE`, table-valued parameters, case and bracket quoting).

## 5. The run sequence

Every operation, SQL or API, follows the same order, in one process, with no agent text in it:

1. **Validate the call.** The tool inputs are `environment_id`, `spec_item_id`, `spec_version` and the operation's parameters (the spec item supplies most of them). The server repeats the Phase 3 checks (D20): the registry entry and a live fingerprint check, role, approved and pinned spec version and hash. Then it loads the spec item and builds the parameters from it. An agent cannot pass a value the item does not hold.
2. **Check the script.** Catalog entry exists, hash matches, status allows this environment.
3. **Begin a transaction** on a connection from the environment's `.env` user (O14 driver, autocommit off).
4. **Snapshot before.** For each declared table: the rows whose key column holds one of the call's key values, and the table's row count. `OBJECTCACHESTAGING` is excluded from counts because the application drains it.
5. **Execute.** The script, then typed DDL, then typed procedures, then the cache call.
6. **Snapshot after.** The same, plus `INFORMATION_SCHEMA.COLUMNS` for any DDL table.
7. **Compare.** Each table's count change must equal the manifest formula, the key rows must match what the operation says it creates or removes, and a DDL step must show exactly its column. Anything else rolls the transaction back, returns the difference and writes no change log entry (the Phase 3 hook flags it as well).
8. **Commit and log.** One `ChangeLogEntry` (the model already exists in `spec/models.py`), with both snapshots, `rows_expected`, `rows_changed`, script id and version and the parameters, written to `change-log.jsonl` only after the commit. The tool then returns `change_set_id`, `committed: true` and the counts, which is what the Phase 3 Stop hook watches for.

A setup API operation replaces steps 3 to 7 with its own: a read of the object by name before, the POST, a read after, and a compare of the one object. An HTTP call cannot be rolled back, so section 6 says how it is undone.

A crash between commit and log leaves a committed change with no log line. The Stop hook already blocks the agent from finishing in that case, and a startup check in the server lists committed change sets that have no entry, by looking for the change set's key rows.

## 6. Undo

`tyl_epl_config_change_set_void` (the stub's name, kept) takes a `change_set_id` and runs that operation's rollback script through the same sequence: validate, transaction, snapshot, execute, compare against the change log's after-snapshot (the rows to remove must be exactly those it created), commit, and write a second change log entry that names the first. The rollback script keeps the POC's guards: it refuses while a permit holds a value, a work class uses the object, or a computed fee points to it, and says what blocks it.

The POC also names two things that cannot be undone by SQL: setup API objects have no decoded delete endpoint (the manifest says "delete in the Admin UI"), and an `ALTER TABLE ... DROP COLUMN` is refused while any permit holds a value. A setup API operation therefore records its undo as a manual step in the change log and the catalog says so. Phase 4 checks the application's Swagger spec for delete endpoints (none has been decoded yet, per the in-bounds file) and adds each one it can prove by calling it in the sandbox.

## 7. DDL and procedures

DDL and procedure calls are typed steps, so no free-form text reaches the server. Each has its own check:

- `add_column`: the table is on the in-bounds list, the column name matches `^[A-Za-z][A-Za-z0-9]{0,63}$` and is not present, the type is one of the proven custom field types (`int`, `nvarchar(n)`, and the others the sandbox shows), and after the step the column exists with that type and nothing else changed.
- `drop_column` (rollback only): the column holds no value in any row, checked first by a fixed `SELECT COUNT(*)`.
- Procedures: only the two in the in-bounds list. `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE` is compared by the `ROLERECORDTYPEXREF` rows it adds (the POC saw 14 for the fence permit); `USP_OBJECTCACHESTAGING_INSERT_BULK` is excluded from comparison as above.

Built in 4b: a DDL step may run over a list of columns (`per`, `column_field`, `type_field`), every step is checked before the first runs, and each added column is read back from `INFORMATION_SCHEMA.COLUMNS` for its type and the table's column count. A run also sets `LOCK_TIMEOUT 8000` first, because the running application locks workflow template rows (evidence: `docs/evidence/phase-4/slice-4b.md`).

One thing is unproven and the in-bounds file says so: which of the `CUSTOMSAVERPERMITMANAGEMENT` tables (1 to 7) the application chooses for a new field. The first operation to need it is `custom_field_layout`, so the proving query runs before that operation is built, against the sandbox, and the answer goes into `docs/epl-schema-notes.md`.

## 8. Ids, users and idempotence

The POC fixed every GUID in the SQL. A catalog script takes them as parameters. The tool derives them deterministically: `uuid5(namespace, environment_id + spec_item_id + role)`, where role names the row (`template`, `fee-1-group`). This gives three properties: re-running the same item in the same environment cannot create a second copy (the existence guard sees the id); a rollback finds its rows without a lookup; and a different environment gets different ids. The ids are visible in the change log, not secret.

`LASTCHANGEDBY` takes the user the application records as the author. The POC used one `SUSERGUID` literal, which cannot go into the repo (hygiene). Phase 4 resolves it at run time from a user named in the environment's registry entry, by a fixed query on `USERS`. That is a registry field that does not exist yet, so adding it follows the same rule as any registry change: a person registers it (decision 10.4).

## 9. `get_object_state` and what it returns

Added to `epl-read` as `tyl_epl_db_object_get` (kind and key, in the Tyler naming rules). Each kind has a fixed reader that returns the configured state in the shape of the spec item's `attributes`, so a test, a fit-gap check and the Validation agent can compare the two with one function. The readers come from the knowledge pack's data model and the existing named queries (`permit-casetype`, `permit-workflow`, `permit-fees`, `permit-customfields`), and are built for the kinds the write tools build, in the same order as the tools. Where an EPL setting has no field in the spec attributes, the reader leaves it out, and that gap becomes a note in `docs/epl-schema-notes.md` and a model change for Nick to approve (the spec model is D24).

## 10. Decisions for Nick

1. **Setup API access (O11).** The proof of concept sent its five calls from a signed-in browser, so no credentials were stored. A tool the hooks can see needs direct HTTP, and ECHO-CX's `energov_api.py` documents the auth as two layers: an Okta client id and secret, and an EPL application user's name and password. Neither is in the sandbox `.env` that I know of, and I will not look. Options: (a) you put both in a new gitignored `.env.epl-api` for the sandbox, and I build the direct path; (b) use the browser path from inside the tool, which needs a signed-in Playwright session every time; (c) skip the setup API operations in Phase 4 and have the Configuration agent report that library objects (fees, inspection types, workflow steps and actions, combo box templates) must exist already. **Recommendation: (a), and until it arrives build everything else.** Without (a) or (b), the fence permit's fees and inspection type cannot be created by the tool.
2. **Slices.** I recommend building and showing you in three steps, as for R2: **4a** the engine (loader, write checker, sequence, change log, void, `get_object_state` for fee templates) with the `fee_template` operation end to end in the sandbox; **4b** workflow, permit type and custom fields (the procedure and the DDL); **4c** setup API operations and the review packet. Each slice ends with a short report and your go-ahead.
3. **Draft status.** Every script lands as `draft`. Only you move one to `reviewed`, after Development reads the packet (O4). That is unchanged.
4. **Registry field for the changing user (section 8)**, and the deterministic id scheme. I recommend both as written. The first needs you to add one field with `epl env register` (a person action).
5. **Sandbox state.** The fence objects may still be in the sandbox from the 2026-11-03 proof of concept. If they are, integration tests use throwaway names and ids and roll back, and never touch them. If you would rather start from the clean `epl-baseline` copy (D33), say so. The sandbox must be resumed for any of this to run; it was unreachable when I checked (the connection timed out).

## 11. Test plan

- **Offline, built first:** the write checker's bypass suite; loader refusals (bad hash, out-of-bounds object, undeclared table, undeclared parameter, `draft` where not allowed); the sequence against a fake connection that records statements (a forced row mismatch rolls back and writes no log line; a failing guard rolls back; the change log entry has both snapshots and matching counts); `void` refusing when a dependent exists; the hooks and Stop check against real tool output.
- **Sandbox integration, per write tool:** apply with throwaway ids, confirm through `get_object_state`, void, confirm the prior state, and record counts before and after to show nothing else moved. Marked `EPL_LIVE=1`, like the live read tests.
- **Live hook session:** the Phase 3 live script gains rows for a real `epl-config` call, replacing the stubs.
- **Audit:** the audit log shows every write came from an `epl-config` tool, as the Done-when line asks.

## 12. Assumptions and open items

- The write checker is a new security component. If it cannot be made tight, a script's tables are compared with its declared `writes` by running the script in a rolled-back transaction first and reading what changed, which is slower and a fallback only.
- The row counts are table-wide, so a background job writing to a declared table at the same moment would cause a false mismatch and a rollback. The agent retries; the log shows why.
- The spec attributes do not yet cover every column the POC set on a permit type (it copied most from the existing Sign permit type). Phase 4 writes what the spec holds; anything copied from an existing object stays a `copy_existing` operation with the source named in the spec item.
- TBD: the exact list of `get_object_state` kinds beyond the five the fence permit needs; the delete endpoints; the proven custom field column types.
