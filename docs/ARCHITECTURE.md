# Architecture

Reference for every component in `PLAN.md`. Each section stands alone, so read the one that covers what you are building.

## Shape

Four agents run in a fixed order. Each writes one part of the per-client record, and people approve three gates.

```
Intake --Gate 1--> Assess & Define --Gate 2--> Configuration <--fix loop--> Validation --Gate 3--> Client System Validation
  |                      |                          |                           |
  v                      v                          v                           v
client profile     configuration spec          change log              results and evidence
+------------------------ per-client record (the spine) ------------------------+

Same for every client: hooks, central library (skills, schema, script catalog, tests), runtime
```

Consultant tools sit outside this sequence. They are read-only skills a consultant runs directly against a registered environment (document, audit, configuration Q&A, legacy profile). They ship first, in the read-only release, and are never loaded into a stage session. See "Read-only release".

Vocabulary used throughout:

- **Spine**: the per-client record, and above all the configuration spec inside it.
- **Gate**: a human approval recorded in the client record. A stage starts only when the gate before it is approved.
- **Catalog**: the set of reviewed, parameterized SQL scripts that are the only SQL allowed to write.
- **Change set**: one ordered batch of writes that builds a group of spec items.
- **Tracer bullet**: the fence permit, taken end to end through every layer before anything is widened.
- **Evidence pack**: the validator's results and screenshots, assembled for a consultant to sign.

## Per-client record

| Part | Written by | Holds |
| --- | --- | --- |
| Client profile | Intake | Scope, source inventory, readiness score, legacy profile |
| Configuration spec | Assess & Define | The items below, versioned and schema-checked |
| Change log | Configuration | Every write, with before and after snapshots |
| Results and evidence | Validation | Pass or fail per spec item, with proof |
| Gate record | People, through the CLI | Who approved which gate, when, at which spec version |
| Audit log | The post-tool hook | Every tool call any agent made |
| Outputs | Consultant tools | Generated documents, audit findings and legacy profiles, under `clients/<id>/out/` |

The record is the only per-client artifact. Skills, hooks, schema, catalog and runtime are identical for every client, and each client record stores the library version it runs.

## Spec

### Object kinds

Ten kinds (D24), following how EPL shares objects. Workflow and fee templates are shared across permit types and attach through the work class.

| Kind | Captures | References |
| --- | --- | --- |
| `permit_type` | Name, prefix, expiry, online availability, contact types, required licenses | Nothing |
| `work_class` | Name, and the templates and layouts the type and work class pair uses | `permit_type`, `workflow`, `fee_template`, `custom_field_layout` |
| `workflow` | Steps and actions in order, action types, auto fill and auto receive | The `inspection_type`, `review_type` or `permit_type` an action's sub-record names |
| `fee_template` | Name (30 characters at most) | Nothing |
| `fee` | Display name, fee type, rate, per-N units, bounds, input, condition, GL accounts, effective date | `fee_template` |
| `custom_field_layout` | Name | Nothing |
| `custom_field` | Label, database name, control type, field type, required, online | `custom_field_layout`, `pick_list` |
| `pick_list` | Name and ordered values | Nothing |
| `inspection_type` | Name, description, department | Nothing |
| `review_type` | Submittal type name and its item reviews | Nothing |

Field limits come from `docs/epl-schema-notes.md` and are enforced by the models in `plugin/epl-delivery/src/epl_delivery/spec/models.py`. Objects that already exist in an environment are named in `*_existing` fields rather than referenced. Phase 11 extends the kinds for calculated fees, review cycles and fee schedules shared across permit types.

### Fields on every item

| Field | Values | Purpose |
| --- | --- | --- |
| `id` | Stable, unique within the client | Referenced by change log entries and test results |
| `kind` | One of the object kinds | Selects the model and the catalog tools |
| `status` | `proposed`, `confirmed`, `built`, `validated` | Drives gates and views |
| `source` | Type (`document`, `web`, `person`, `legacy`), reference, captured date | Traceability. The client confirms anything scraped |
| `confidence` | `high`, `medium`, `low` | Tells the reviewer where to look first |
| `owner` | `tyler`, `client` | Decides who must confirm the item |
| `process` | The business process the item belongs to | Groups items for the client view |
| `depends_on` | Item ids | Orders change sets |
| `version` | The spec version the item last changed in | Diff, rollback, audit |
| `confirmation` | Who confirmed it, as which owner, when, and through the CLI or an imported review | Set only by a person. Cleared when the item is edited |

### Lifecycle

| Transition | Who may make it | Condition |
| --- | --- | --- |
| new item as `proposed` | Intake, Assess & Define, a person | Schema-valid |
| `proposed` to `confirmed` | A person, through the CLI or an imported review | The owner of the item confirms it |
| approve a spec version | A person, through the CLI | Every item in scope is `confirmed` and `validate_spec` passes. The version is frozen with a number and a content hash |
| `confirmed` to `built` | Configuration | A change log entry exists for the item at the approved version |
| `built` to `validated` | Validation | Every check for the item passed, with evidence recorded |
| any status back to `proposed` | Anyone who edits the item | Editing an item after approval creates a new draft version. The approved version stays frozen |

The spec-store server enforces these by role. An agent that asks for a transition outside its row gets a refusal that names the rule.

### Checks that `validate_spec` runs

- Every record matches its model.
- Every `depends_on` and every cross-reference resolves.
- A fee names a permit type that exists. A workflow step names an inspection or review type that exists.
- No two items of one kind duplicate each other, within or across departments.
- Every item taken from a public website is `proposed` until a person confirms it.
- From Phase 9, the setup-guide rules (D18). The 22 rules are data in `plugin/epl-delivery/data/rules/setup-rules.yaml`; each carries its guide citation (`Finding.rule`, the rule id and the guide file) and a status. A `draft` rule reports a warning. A `reviewed` rule is a failure like any other check. Rules the spec model already enforces keep their error and gain the citation. Only `epl rules review`, in an interactive terminal, moves a rule to `reviewed`, recording who and when in `review-status.yaml`. Three rules wait on model fields and are not checked yet. `epl spec approve` ignores warnings and refuses on errors, and `epl spec validate` exits 1 only on errors.

Each check reports the item id, the field and what would fix it.

### Change log entry

`change_set_id`, `spec_item_id`, `spec_version`, `tool`, `script_id` and `script_version` when a catalog script ran, `parameters`, `environment`, `before_snapshot`, `after_snapshot`, `rows_expected`, `rows_changed`, `timestamp`, `agent_role`.

### Test result

`spec_item_id`, `spec_version`, `check` (`state` or `e2e`), `expected`, `observed`, `passed`, `evidence` (query output, screenshots), `attempt`, `timestamp`.

## Agents

| Agent | Job | Writes | Knowledge it loads | Tools and access | Exit |
| --- | --- | --- | --- | --- | --- |
| Intake | Builds the client profile from the contract, the client's website and documents, and the legacy extract | Client profile, readiness score | Contract, SOW, modules purchased. Client site, forms, fee schedule, ordinances. Legacy extract. Readiness checklist per module | The `intake` server: official-domain crawl, inbox ingest, source ledger, coverage seed, readiness. Intermediary database, read through `legacy-read` (Phase 8b). Spec store, profile only. No EPL access | Gate 1: readiness check passes and the project manager confirms scope |
| Assess & Define | Turns the profile into the spec and flags every departure from the standard baseline | Draft spec, decision log, process maps (files under `clients/<id>/out/ad/process-maps/`) | Client profile, frozen at Gate 1. Baseline records of the clean sandbox (D33). Spec schema, setup-guide rules and order. Domain skills. Pattern library with no client data | `epl-read`. Spec store: reads the profile and baseline records, writes spec drafts and decisions. It has no profile write tool and no shell. It never confirms an item, answers a decision or approves a gate (`agents/assess-define.md`) | Gate 2: consultant and client approve the spec |
| Configuration | Builds the approved spec in a registered sandbox, Test or Implementation environment, one change set at a time | Change log | Approved spec at a pinned version. Object dependency order. Script catalog, in-bounds objects. Schema notes per release | `epl-config`, `epl-read`, spec store | No human gate. Validation runs on every change set |
| Validation | Proves the build matches the spec, independently | Results, evidence pack | Approved spec. System Validation Standard. Scenario library per vertical. UI page map per release | `epl-read` only, with write tools denied by the role hook. Playwright with a UI test user. Spec store, read plus `record_result` | Gate 3: consultant signs the evidence |
| Consultant tools (not a stage) | Read-only help for a consultant: document and audit configuration, answer configuration and domain questions, profile a legacy extract | Files under `clients/<id>/out/` | Knowledge packs, query library, domain skills | `epl-read` or `legacy-read`, bound to one environment per session. No write tools, no Bash | None. Excluded from stage sessions |

Three behaviors to preserve in every design choice:

- **The validator tests from the spec.** It has no tool that reads the change log, so a wrong build and a wrong report cannot agree with each other. It uses the same SQL user as every other role (D13), so its read-only behavior comes from its tool set and the role hook, not from the login.
- **State checks come before the browser.** `epl-read` comparisons run first. Playwright covers true end-to-end paths, from application through issuance. Anything written by SQL also needs proof in the UI.
- **The fix loop is capped.** A failed check returns to Configuration with the spec item and the evidence. At the cap (O6), the item escalates to a person.

## Skill catalog

Status is corrected against `docs/source-inventory.md`. Source paths are relative to `/Users/nick.thomason/Tyler_Codex_Projects`. "Nick supplies" means the skill was built elsewhere and arrives in `inbox/existing-skills/`, where it is inventoried on arrival.

| Skill | Agent | What it does | Status | Source |
| --- | --- | --- | --- | --- |
| `permit-consult` | Consultant tools | Routes a consultant's Permitting question to document, audit or Q&A | Built in R2 (0.1.0), read routes only, renamed from `permit-orchestrator`. Says plainly that a change request is out of scope. Three evals pass 3 of 3 | `CSProServices/.claude/skills/permit-orchestrator/` |
| `permit-document` | Consultant tools | Documents one permit type's configuration through the four specialists | Built in R2 (0.1.0). Output under `clients/<id>/out/documents/`. Three evals pass 3 of 3; run live on a sandbox permit type |
| `permit-audit` | Consultant tools | Severity-ranked findings on Permitting configuration | Built in R2 (0.1.0). Output under `clients/<id>/out/audit/<date>/`, severity labels kept as the checks gave them. Three evals pass 3 of 3; run live on the sandbox (370 findings, 0 ERROR) |
| `eh-domain-qa` | Consultant tools | Answers Environmental Health configuration questions from the knowledge pack | Built in R3 (0.2.0). Reads the EH pack through `${CLAUDE_PLUGIN_ROOT}`; instance questions go to `epl-read` named queries. Three evals pass 3 of 3 |
| `eh-current-state` | Consultant tools | Reads an EPL environment into a reusable vs net-new EH inventory | Built in R3 (0.2.0) on seven `epl-read` named queries. Output under `clients/<id>/out/eh/`. Three evals pass 3 of 3; run live on the sandbox |
| `epl-discovery` | Intake | Researches the client's public sources (site, code of ordinances, fee schedules, forms, GIS services) into a source log, coverage matrix and process inventory, written as `proposed` profile items | Built in Phase 8 (0.0.3) on the ported AssessDefine2026 crawler and ledger (D17), with the Process Discovery run sequence and evidence states. Uses the `intake` and `spec-store` servers | `AssessDefine2026/plugins/epl-assess-define/skills/epl-assess-define/scripts/epl_assess_define/`, `Process Discovery /plugins/municipal-discovery/skills/municipal-process-discovery/` |
| `epl-project-onboarding` | Intake | Turns the contract, SOW, RFP and requirements into a source-grounded Project Summary, a six-stage implementation plan and a welcome email with kickoff agenda (drafts for the PM) | Ported in Phase 8 (0.0.3) from the 2026-12-01 supply (the plan called it `pm-onboarding`): reads the source ledger, writes Markdown drafts under `clients/<id>/out/onboarding/`, records jurisdiction and scope items | `inbox/existing-skills/epl-project-onboarding/` |
| `document-ingest` | Intake | Extracts the forms, fee schedules and ordinances the client sends | Built in Phase 8 (0.0.3) on the ported AssessDefine2026 ingest script (D9) | `AssessDefine2026/plugins/epl-assess-define/skills/epl-assess-define/scripts/epl_assess_define/ingest.py`, `ECHO-CX/.claude/skills/eh-gather-requirements/` |
| `legacy-profile` | Intake (R3 as a consultant tool) | Profiles record types, volumes and data quality in the legacy extract | Built in Phase 8b (0.0.5) on `legacy-read` for CityView; writes `legacy_profile` items to `spec-store` (D29) | `MiltonGA_DataExtract/SQL-CityView/extract_permit_config.py` |
| `readiness-check` | Intake | Scores input completeness against the checklist for each module | Built in Phase 8 (0.0.3). Eight checklists in `plugin/epl-delivery/data/readiness/` from the ARCHITECTURE readiness inputs table, the ECHO-CX discovery workbook and the AssessDefine2026 surveys and module workbooks | `ECHO-CX/knowledge/environmental-health/deliverable-templates/discovery-workbook.csv` |
| Environmental Health domain skill | Assess & Define (and R3 consultant tool) | Regulatory domain knowledge for Environmental Health | Supplied 2026-12-01, port as `environmental-health-domain` (R3). Same references as ECHO-CX; the supplied SKILL.md is the newer version | `inbox/existing-skills/Environmental health domain-v1/skills/environmental-health-domain/` |
| Domain skills, four verticals | Assess & Define | `land-development-domain`, `business-licensing-domain`, `code-enforcement-domain`, `professional-licensing-domain` | Ported in Phase 9 (0.0.6) with two evals each; the third each and Canada and US Virgin Islands coverage are open | `inbox/existing-skills/` |
| `process-mapping` | Assess & Define | Drafts As-Is and To-Be flows per business process, as a file under `clients/<id>/out/ad/process-maps/` | Built in Phase 9 (0.0.7). Reads the frozen profile and legacy profile, marks each As-Is step with the evidence state of its sources, opens a decision for every unsettled point, and writes the map. Process Discovery `workflow_steps.csv` shows the pattern (reference) | `Process Discovery /plugins/municipal-discovery/skills/municipal-process-discovery/` |
| `fit-gap` | Assess & Define | Compares each item with the baseline records of a clean sandbox and the client's bound environment, and flags departures | Built in Phase 9 (0.0.7). Records `have`, `gap`, `need` or `tbd` on each item and one decision per departure; stops and writes nothing when no baseline is exported. The client build decision log and the EH reverse-engineered baseline show the pattern (reference) | `CSProServices/changes/2026-11-16-*` (reference only), `ECHO-CX/output/EH_AD_Methodology/` |
| `spec-authoring` | Assess & Define | Writes schema-valid spec records, replacing the Excel workbook | Built in Phase 9 (0.0.7) on the spec store. Absorbs `permit-config-guide`, which is not built separately (D17). Designed from CSProServices intake work. The setup-guide rules become `validate_spec` checks and the guide guidance becomes a reference (D18) | `CSProServices/.claude/skills/permit-intake/`, `CSProServices/tools/make_intake_workbook.py`, `AssessDefine2026/plugins/epl-assess-define/skills/epl-assess-define/references/guide_bundle/setup_rules.json` |
| `decision-log` | Assess & Define | Opens, updates and reports decisions for workshops, with who must answer and what each blocks | Built in Phase 9 (0.0.7). Opens only; a person answers or defers with `epl decision`. ECHO-CX `TBD` and `CONFLICT` conventions show the pattern | `ECHO-CX/.claude/skills/eh-draft-deliverables/` |
| `change-planning` | Configuration | Orders a change set by dependency before any write | To build. Build tiers exist as knowledge | `CSProServices/knowledge/permitting/build-sequence.md` |
| `config-types-and-workflows` | Configuration | Creates permit types and their workflows | Proven by SQL in the fence POC, rebuild on catalog tools | `CSProServices/changes/2026-11-03-fence-4-workflow`, `fence-5-case-type`, `tools/build_workflow.py`, `tools/clone_casetype.py` |
| `config-fees` | Configuration | Creates fees and links them to fee schedules | Proven by SQL and setup API in the fence POC, rebuild on catalog tools | `CSProServices/changes/2026-11-03-fence-3-fee-template`, `tools/setup_api.py` |
| `config-custom-fields` | Configuration | Creates custom fields | Proven by SQL in the fence POC, rebuild on catalog tools | `CSProServices/changes/2026-11-03-fence-2-custom-fields`, `tools/build_custom_fields.py`, `tools/build_cf_table.py` |
| `config-inspections-and-reviews` | Configuration | Creates inspection and review types and their sequence | Proven through the setup API in the fence POC, rebuild on catalog tools (O11) | `CSProServices/changes/2026-11-03-fence-1-prerequisites`, `tools/setup_api.py` |
| `snapshot-rollback` | Configuration | Reads snapshots, writes the change log and reverses a change set | To build. Per-changeset snapshot and rollback scripts and `db_diff.py` exist | `CSProServices/tools/db_diff.py`, `CSProServices/changes/*/rollback.sql` |
| `test-generation` | Validation | Generates checks from the approved spec | To build | None |
| `state-diff` | Validation | Compares configured state with the spec through `epl-read` | To build. Read queries exist | `ECHO-CX/ssrs/queries/`, `CSProServices/knowledge/permitting/queries/` |
| `e2e-playwright` | Validation | Runs a permit from application to issuance in the browser | To build. Interactive runs only so far | `CSProServices/.playwright-mcp/` (reference) |
| `defect-triage` | Validation | Routes a failure to the fix loop or escalates it | To build | None |
| `evidence-pack` | Validation | Assembles results and screenshots for System Validation | To build | None |

### Skill authoring rules

Read https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices before writing the first skill. The rules that shape this repo:

- Name: lowercase letters, numbers and hyphens, at most 64 characters. Ported skills keep their names, except `permit-orchestrator`, which becomes `permit-consult` so it does not collide with the D7 orchestrator.
- Description: third person, what the skill does and when to use it, at most 1,024 characters.
- `SKILL.md` body under 500 lines, with reference files one level deep.
- Deterministic steps ship as scripts inside the skill. The skill says "Run `x.py`", and the agent runs it.
- Write at least three eval cases in `plugin/epl-delivery/evals/<case>/`, tagged with the skill name (D26), and record the baseline before writing the skill body. For a ported skill, record the baseline before porting the body.

## Guardrails

Guardrails are code at the tool boundary. A prompt instruction is never the control.

Every environment has one SQL user, supplied by Nick in that environment's `.env`, and that user can read and write (D13). There is no separate read-only user. Read-only behavior for `epl-read`, the consultant tools and the Validation agent therefore lives in layers 2 and 3, and those layers are tested as if they were the only control.

### Layers, strongest first

1. **Environment registry and fingerprint.** Only registered environments are reachable. `kind` is `sandbox`, `test` or `implementation`. Production is never registered, so no tool can reach it. Each environment's SQL user is scoped to that one database, with no grants on any production database on the same instance. Every connection checks the environment's fingerprint before it runs anything.
2. **Server logic.** `epl-read` and `legacy-read` run only lexer-approved reads inside `BEGIN TRAN … ROLLBACK`, so a write that slipped past the lexer is still rolled back. `epl-config` exposes catalog operations and nothing free-form.
3. **Hooks.** The checks in the table below.

### Environment registry

The registry lives at user level, outside the repo and outside the plugin cache: `~/.config/epl-delivery/environments.yaml`, or the path in `EPL_REGISTRY` (D28). The repo holds only `config/environments.example.yaml`. A lead owns the registry, and consultants can only read it: the loader refuses a file that other users can write. A person adds an entry with `epl env register` in an interactive terminal, which shows the fingerprint the connection observes and asks for the scope confirmation and a typed phrase.

| Field | Meaning |
| --- | --- |
| `id` | Stable environment id, referenced by the client record and the audit log |
| `system` | `epl` or `legacy_cityview`. Selects the server (`epl-read` or `legacy-read`) and the fingerprint check |
| `kind` | `sandbox`, `test` or `implementation`. Nothing else is accepted |
| `server`, `database` | Connection identifiers |
| `fingerprint` | What the connection must observe before it runs anything. For EPL: database name, the `ApplicationURL` setting and the `EnerGovEnterpriseServerBuild` setting, read by fixed server-side code (proven in Phase 0, see `docs/epl-schema-notes.md`). For CityView: database name, `@@SERVERNAME` and a marker table that must exist (`LookupPRTypePermit` by default), read by fixed server-side code (D29) |
| `env_file` | Path to the gitignored `.env` holding the SQL user for this environment |
| `allow_draft_scripts` | `true` only for the sandbox |
| `output_root` | Where consultant tools write for this client, under `clients/<id>/out/` |
| `row_budget` | Rows `epl-read` returns per session before it refuses more. Default 5000 |
| `scope_confirmed`, `registered_by`, `registered_on` | The person's confirmation that the SQL user is scoped to this one database with no production grants, who registered the environment, and when. An entry without the confirmation is refused |

Rules:

- A `.env` cannot register its own environment. Only the registry decides which environments exist, and where a connection goes: the `.env` supplies only the SQL user, its password and the TLS settings, and a `.env` that names a different server or database is refused.
- A fingerprint mismatch refuses the connection before anything runs and names the fields, never the values. An upgrade changes the server build, so after one a person registers the environment again.
- The database name is never evidence of what an environment is. The sandbox database is named `energov_prod`, so only the fingerprint counts.
- `epl-read` binds to the one EPL environment in the client record's `client.json`; `legacy-read` to the legacy environments listed there (`legacy_environments`, added with `epl client init --legacy`), one per call.

### Read path

Tool names follow the Tyler namespace, whose actions are a fixed list, so the four tools are `tyl_epl_db_query_search` (`query`), `tyl_epl_db_named_query_get` (`run_named_query`), `tyl_epl_db_table_get` (`describe_table`) and, added in R1, `tyl_epl_db_named_query_search` (the library listing) and `tyl_epl_db_environment_get` (the binding and fingerprint status) (D28).

| Tool | Accepts | Rules |
| --- | --- | --- |
| `query` | One ad hoc SELECT | Single statement. Only tables on an allowlist of configuration tables (contacts, users, global entity, and row-level permit and payment tables are denied, and so are `SETTINGS`, `MIGRATIONSETTINGS`, `CLIENTCREDENTIALSETTINGS` and `CCAPISETTINGS`, which hold credentials in plain values; see `docs/epl-schema-notes.md`). Every name in the query is compared with the database's object catalog, so a table reached through a subquery, view, function or system view counts too; bare reserved keywords are skipped. Row budget per session, not per call. Columns masked by source table and column (`sys.dm_exec_describe_first_result_set`); a masked column used inside an expression is refused |
| `run_named_query` | A query id and parameters from the plugin query library | The file's sha256 must match the library manifest. Files may hold several statements and result sets, but every statement still passes the lexer. Parameters are declared in the manifest and bound by the driver (`DECLARE @Name <type> = %s;`), never spliced into the text |
| `describe_table` | A table name | Columns and types from `INFORMATION_SCHEMA` |
| `get_object_state` | An object kind and key | Added in Phase 4. Returns configured state in the shape of the spec item |

Besides writes, the lexer rejects:

- `USE`
- three- and four-part names
- `COMMIT`
- `xp_cmdshell`
- `OPENROWSET`, `OPENQUERY` and `OPENDATASOURCE`
- `EXEC` of any procedure: the in-bounds procedures are writes, so the read path refuses them all (D28)
- ODBC escape braces (`{call ...}`), which a driver can turn into a procedure call without `EXEC`
- sqlcmd commands

Three- and four-part names are refused in every form, including `schema.table.column`, because a lexer cannot tell them from `database.schema.table`. Library queries use aliases.

The transport is a Python DB-API driver, `pymssql` by default and `mssql-python` where it can load OpenSSL 3 (O14, decided as D28), so rows arrive typed and nothing is parsed from text; the `\x1f` separator and column-count check that a sqlcmd transport needed fall away. Every read runs on a connection in autocommit mode inside an explicit `BEGIN TRAN` that is always rolled back, and the read stops if `@@TRANCOUNT` shows the transaction did not open.

### Credentials

- Secrets live only in gitignored `.env` files named by the registry.
- Only the server processes read them. They are never exported to the session environment.
- Hooks deny Read, Grep and Bash access to any `.env`. The repo, the spec, prompts and skills hold none.

### Hooks

| Event | Fires on | Check | On failure |
| --- | --- | --- | --- |
| `PreToolUse` | Every `epl-config` tool | Target environment is the one the client record is bound to (which `epl client init` checked against the registry), its `kind` is `sandbox`, `test` or `implementation`, and no server has logged a fingerprint refusal for it since its last clean check. The server repeats the registry and live fingerprint check (D38) | Deny |
| `PreToolUse` | Every `epl-config` tool | The spec item is in an approved version, that version still matches its content hash (it was schema-valid when approved), and it is the version pinned for this run: `EPL_SPEC_VERSION`, else the latest approved | Deny |
| `PreToolUse` | Every `epl-config` tool | The calling agent's role may write: the subagent's `agent_type` and the session's `EPL_ROLE` must both be `configuration`. Validation, Intake, Assess & Define and consultant tools may not | Deny |
| `PreToolUse` | `Bash` | The command reaches a database some other way: `sqlcmd`, `bcp`, `bash -c` wrapping either, a driver import, a connection string, or the `epl_sql.py` command line | Deny |
| `PreToolUse` | `Read`, `Grep`, `Bash` | The call touches a `.env` file | Deny |
| `PostToolUse`, `PostToolUseFailure` | Every tool | Append one line to `audit/tool-calls.jsonl` in the client record (a denied call gets a `pre_denied` line from the PreToolUse guard): tool, inputs, row count, a sha256 of the result, OS user, `SUSER_SNAME()`, environment id, session id, time. Never the result itself. One locked append per line, because specialists run in parallel. For `epl-config` results, also the change set, whether it committed, and rows changed against rows expected (a response with no counts counts as a mismatch) | Log, and flag a mismatch to the agent as hook context |
| `Stop`, `SubagentStop` | A configuration agent tries to finish | No open failed check inside the fix-loop cap (O6), and no write committed this session without a change log entry. The sixth consecutive block in a session is released with a `stop_released` audit line | Block, with the reason |

Hooks do not fail closed by default. A command hook that exits with any code other than 2, cannot start, or times out lets the tool call through. So every hook on a write or database matcher sets `"onFailure": "block"`, which makes a failure block the call the way exit code 2 does (Claude Code v2.1.295 or later). The guard scripts also exit 2 on any internal error. In the Agent SDK, the same setting is `on_failure="block"` on the `HookMatcher` (Python Agent SDK v0.2.177 or later). The plugin manifest's `engines` field sets the minimum Claude Code version, so an older client cannot load the plugin with hooks that fail open.

Facts about hooks that the design depends on, checked against https://code.claude.com/docs/en/hooks and https://code.claude.com/docs/en/agent-sdk/hooks on 2026-11-30. Re-check them when the minimum Claude Code version changes:

- A deny from any hook wins over an allow from another ("`deny` takes priority over `defer`, which takes priority over `ask`, which takes priority over `allow`"), so each check stands alone.
- Matching hooks run in parallel and completion order is non-deterministic. The before and after snapshot therefore lives inside the write tool, in the same transaction.
- A command hook blocks with exit code 2, or with JSON carrying `hookSpecificOutput.permissionDecision: "deny"`. Any other exit code, a hook that cannot start, and a timeout are non-blocking unless the hook sets `onFailure: "block"`.
- MCP tools from a plugin are named `mcp__plugin_<plugin-name>_<server-name>__<tool>`. A matcher written against the bare server name never fires. Read the real tool names from a live session before writing matchers.
- Hook input carries `agent_id` and `agent_type` when the call comes from a subagent. The role check uses them.
- Hooks may not fire when an agent hits its `max_turns` limit, because the session ends first. Gate 3 and the validator remain the real test of done.
- Proven live on Claude Code 2.1.327 (R1, `docs/evidence/r1/live-denials.md`): with `onFailure: block`, a hook script that is missing, exits 1 or times out blocks the call, and the agent sees the reason. A matcher with regex characters is an unanchored regex, so the plugin's PreToolUse matcher is anchored with `^(...)$` (D28).

### Script catalog

Each script has a manifest entry: `id`, `version`, `description`, typed `parameters`, the `tables` it writes, the `procedures` it calls, any `ddl` it runs, the setup API `endpoints` it calls, `rows_expected`, the SQL or payload file and its `sha256`, a rollback strategy, `status` (`draft` or `reviewed`), `reviewer`, `reviewed_at`.

- In-bounds means objects, not only tables. The loader refuses a script whose `tables`, `procedures`, `ddl` or `endpoints` fall outside `config/in_bounds_objects.yaml`.
- The loader refuses a script whose file does not match its manifest `sha256`. Review pins the hash, so a reviewed script cannot change without a new review.
- A `reviewed` script runs in any registered environment. A `draft` script runs only where the environment sets `allow_draft_scripts: true`, which is the sandbox.
- Every catalog tool runs the same sequence: validate parameters, begin a transaction, snapshot before, execute, snapshot after, compare rows, then commit and write the change log entry, or roll back.
- DDL and stored procedures get their own sequence, because a row comparison cannot describe them. Phase 4 defines it, starting from the fence custom field DDL and the cache procedure the fence POC calls.
- Each catalog tool keeps the interface a future configuration MCP tool would have, so the back end can change without touching skills.

## Read-only release

Consultant tools ship before the spine and the write path, in three stages. No stage ships a write tool, a draft mode or Bash access for agents.

| Stage | Ships | Environments | Version |
| --- | --- | --- | --- |
| R1 | Registry and fingerprint, `epl-read`, credential isolation, hooks, audit log, a minimal client record | Sandbox only. Internal | Not released |
| R2 | `permit-consult`, `permit-document`, `permit-audit`, the four Permitting specialists in read modes, the Permitting knowledge pack and query library (no metrics queries) | The Echo sandbox (D16). Client Test and Implementation environments only once the R2 gate lines in `PLAN.md` are met | 0.1.0 |
| R3 | `environmental-health-domain`, `eh-domain-qa`, `eh-current-state`, the EH knowledge pack, `legacy-read` and `legacy-profile` with the CityView adapter | As R2 (the Echo sandbox has Environmental Health configured, D16), plus a registered legacy intermediary database | 0.2.0 |

Consultant tools write only under `clients/<id>/out/`. INSTALL.md tells consultants to turn auto memory off and set `cleanupPeriodDays`, because session transcripts hold query results.

## Runtime

Read these before Phase 1, R2 and Phase 7:

- https://code.claude.com/docs/en/plugins/manifest-reference for the plugin layout and variables.
- The plugin marketplace and distribution pages under https://code.claude.com/docs/en/ before R2.
- https://code.claude.com/docs/en/agent-sdk/overview, `/plugins`, `/claude-code-features`, `/subagents` and `/quickstart` under the same path for the orchestrator.

What the design relies on:

- **One plugin is the central library.** It holds `skills/`, `agents/`, `hooks/hooks.json`, hook scripts and `.mcp.json`. Use `${CLAUDE_PLUGIN_ROOT}` for bundled files and `${CLAUDE_PLUGIN_DATA}` for installed dependencies. A `CLAUDE.md` at the plugin root is not loaded, so plugin instructions live in skills.
- **Foundry-ready (D20).** Every MCP server serves Streamable HTTP at `/mcp` as well as stdio, and follows the Tyler MCP requirements (`~/.claude/plugins/cache/tyler-foundry/foundry/0.1.0/skills/mcp-dev/references/tyler-mcp-requirements.md`): tool names of 50 characters or fewer in the Tyler namespace, side effects in every tool description, `x-correlation-id`, `/health`, and the Tyler log fields. Every hook check has a twin inside the server it protects, because Foundry has no hooks. In Foundry, a stage's role is the list of tools its agent is given, approval gates are workflow `suspend` steps resumed by a person, and the fix loop is a workflow loop with a condition.
- **The plugin is self-contained.** Everything an agent needs at run time sits under the plugin root, because an installed plugin cannot rely on paths outside it. The registry and the `.env` files are the exception: they live at user level, outside the plugin.
- **Knowledge packs are shared.** The Permitting and Environmental Health packs live under the plugin's `knowledge/`, nested by design, and skills read them through `${CLAUDE_PLUGIN_ROOT}` (D12).
- **Each stage is its own session.** The orchestrator starts one Agent SDK session per stage, loads the plugin by local path, and gives the session only that role's tools and MCP servers. Consultant tools are excluded from stage sessions.
- **Each client is isolated explicitly.** Per-client working directory, `setting_sources=[]`, and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`. `setting_sources=[]` does not turn off auto memory, managed policy settings or `~/.claude.json`, which is why the memory variable is set separately. The docs do not say whether plugins passed by path still load under `setting_sources=[]`, so Phase 7 proves it.
- **Bedrock is a switch, and the default.** `CLAUDE_CODE_USE_BEDROCK=1` plus Tyler AWS credentials, set from R2 (D19), so data stays within Tyler's ecosystem (D14). Nothing else in the code depends on the provider. Two consequences: model versions are pinned for every consultant (`ANTHROPIC_DEFAULT_OPUS_MODEL` and its siblings), as the Bedrock docs advise for multi-user rollouts, and the WebSearch tool is not available on Bedrock, so no skill may depend on it. Discovery uses the ported crawler instead.

Starting layout. Adjust it if the docs require, and record the change in `docs/DECISIONS.md`.

```
CLAUDE.md  PLAN.md  docs/      docs/ includes source-inventory.md and provenance.md
plugin/epl-delivery/          the central library, self-contained
  .claude-plugin/plugin.json
  skills/<skill-name>/SKILL.md
  agents/intake.md  assess-define.md  configuration.md  validation.md  permit-<specialist>.md
  hooks/hooks.json
  scripts/hooks/
  .mcp.json                   intake, spec-store, epl-read, legacy-read (built); epl-config
  data/                       module catalog, readiness checklists, epl-read table allowlist
  evals/<case>/               plugin eval cases and mocks (D26)
  knowledge/                  shared knowledge packs (permitting, environmental-health)
  queries/                    read query library with a sha256 manifest
  src/epl_delivery/           spec, servers, catalog, guard, validation, legacy adapters
orchestrator/                 pipeline, gates, client workspaces, CLI
config/                       environments.example.yaml, in_bounds_objects.yaml
tests/                        includes fixtures/lake-county/, the captured public pages
clients/<client-id>/          gitignored
inbox/                        gitignored, what Nick supplies
.env                          gitignored, the sandbox SQL user
```

## Documentation views

The spec is the record. Every document is generated from it and never edited in its place.

| View | Reader | Organized by | Contains |
| --- | --- | --- | --- |
| Client | Client core team | Business process, one page per permit type | Plain-language summary, workflow diagram, fee table, open decisions, sign-off |
| Consultant | Tyler consultants | Configuration object | Full detail and the decision log, with the reason for each choice |
| Traceability | Consultants, Support, auditors | Requirement | What was asked, what was configured, the test that proved it |

Clients confirm and correct through a review export. Whatever they send back lands as `proposed`, with who and when, and a person or an agent checks it before it merges.

## Client onboarding sequence

1. Stamp the client workspace: record directory, environment binding, library version.
2. Load what Tyler holds: contract, SOW, modules purchased.
3. Run discovery on public sources: website, code of ordinances, fee schedule, GIS services.
4. Request what only the client has: forms, internal fee tables, inspection lists, the legacy extract.
5. Draft the client profile, with a source and a confidence on every item.
6. Run the readiness check, which lists what is missing by module and owner.
7. Gate 1.

The readiness check scores these inputs:

| Input | Needed for | Comes from |
| --- | --- | --- |
| Contract, SOW, modules purchased | Scope and module list | Tyler |
| Permit and license types offered | The list of record types | Public site, confirmed by the client |
| Fee schedule | Fees | Public site or the client |
| Ordinances and code | Workflow rules and required reviews | Public code |
| Application forms | Custom fields | The client |
| Inspection and review lists | Inspections and reviews | The client |
| Legacy extract | Types in use, volumes, conversion scope | The client, through the intermediary database |
| GIS services | Address and parcel references | Public map services |
| A named owner per business process | The `owner` field and confirmations | The client |

## Pilot stages

| Stage | Scope | Exit |
| --- | --- | --- |
| 0. Read-only pilot | Consultant tools from R2 (and R3 when released) used by named pilot consultants on registered environments | Nick has reviewed the audit log for the pilot, no denied action was redone another way, and consultant feedback is recorded per skill |
| 1. Fence permit | The proof of concept rebuilt on the spine: spec, catalog tools, validator | Every spec item `validated` with no manual SQL, and a consultant accepts the evidence pack |
| 2. Residential building permit | Calculated fees, review cycles, multiple inspections, a fee schedule shared with the fence permit | Stage 1 exit, plus a change to the shared fee schedule validates on both types |
| 3. One live client | Intake through Gate 2 on a real project | The client confirms the spec in the generated view |

Measures to record in stage 0: consultant hours saved per documented permit type or audit (consultant estimate), findings the consultant accepted against findings rejected, denied tool calls by rule, and questions the tools could not answer.

Measures to record from stage 1 onward: consultant hours per permit type, defects caught by the validator against defects caught later by people, share of drafted items confirmed without edits, fix-loop attempts per item.
