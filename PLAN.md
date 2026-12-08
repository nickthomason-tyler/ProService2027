# Build plan

Seventeen phases take this repo from empty to a four-agent framework proven on two permit types. They are built in the order set by D22, not in number order: the framework first, then the onboarding track from Intake through the Assess & Define documentation, then the read-only release, Configuration and Validation, and breadth. Phase numbers stay as they are so references keep working.

Much of the groundwork already exists in CSProServices, ECHO-CX, MiltonGA_DataExtract and AssessDefine2026. `docs/source-inventory.md` lists every asset and its disposition, and each phase below has a "Reuse" line naming what to port or read. Source repos are read-only: port by copying, and record every ported file in `docs/provenance.md`.

Each phase has steps, a "Done when" list and a checkpoint. A phase is finished only when every "Done when" line is true and you have shown the evidence. At the checkpoint, stop and report line by line.

Design detail lives in `docs/ARCHITECTURE.md`. Defaults for open choices live in `docs/DECISIONS.md`. What already exists lives in `docs/source-inventory.md`.

## What Nick supplies

Each item is needed by the phase in the last column. In every checkpoint report, list anything still missing for the next phase.

| Item | Where | Needed from |
| --- | --- | --- |
| Sandbox connection details and its SQL user (read and write, D13) | `ProServices2027/.env`, gitignored. Provided 2026-11-30 | Phase 0 |
| A UI test user for the sandbox | `ProServices2027/.env` | Phase 0 |
| Fence permit SQL, payloads and notes | Already on disk: `CSProServices/changes/2026-11-03-fence-1..5` (see `docs/source-inventory.md`) | Phase 0 |
| The fence example Excel workbook. Provided 2026-12-01 | `inbox/poc/Fence Example - EPL-Permitting-Intake-Workbook.xlsx` | Phase 2 |
| EnerGov MCP server source | Already on disk: `Echo - MCP Server/` | Phase 6 |
| Approved in-bounds object list | Reply to the Phase 0 report | Phase 4 |
| Pilot consultants for the Stage 0 pilot | Reply to the R2 checkpoint | R2 |
| The exact Tyler GitHub org and repo name for the plugin marketplace (D15) | Reply | R2 (`--plugin-dir` until then) |
| For each client Test or Implementation environment: its `.env`, and confirmation that the SQL user is scoped to that database with no grants on any production database on the same instance. Not needed yet: only the Echo sandbox is in use (D16) | `.env` at user level, confirmation in reply | When a client environment exists |
| Confirmation that client contracts and SOWs allow AI-assisted reads of client Test and Implementation environments. Provided 2026-11-30: allowed while the data stays within Tyler's ecosystem (D14) | Reply | R2, client environments |
| Confirmation that the AWS account behind Bedrock is Tyler's (D19). Provided 2026-12-01 | Reply | R2, client environments |
| An EPL environment with Environmental Health configured. Provided 2026-11-30: the Echo sandbox in `ProServices2027/.env` (D16) | Registry entry and `.env` | R3 |
| A legacy intermediary database to register, with its SQL user. Nick has the CityView database available (2026-12-01). Its connection goes in its own file, `.env.cityview`, not in `.env`, because both use the same `SQLCMD_*` variable names | `.env.cityview`, gitignored | R3 |
| Existing skill folders: `epl-project-onboarding` (the skill the plan called `pm-onboarding`), the land development, business licensing, code enforcement and professional licensing domain skills, and a packaged copy of the Environmental Health domain skill. Provided 2026-12-01, inventoried in `docs/source-inventory.md` | `inbox/existing-skills/` | Phase 8 |
| System Validation Standard | `inbox/reference/` | Phase 6 |
| Reference configuration export | `inbox/reference/` | Phase 9 |

## Build order (D22)

| Step | Phase | Why here |
| --- | --- | --- |
| 1 | Phase 0, Orient | Done 2026-12-01 |
| 2 | Phase 1, Scaffold | The framework everything else sits in |
| 3 | Phase 2, Spine | Intake and A&D write to the spec store |
| 4 | Phase 8, Intake, without `legacy-profile` | The onboarding track. Reads documents and public sources only, no database |
| 5 | R1, Read-only guardrails | Must exist before anything reads EPL or a legacy database |
| 6 | Phase 8b, `legacy-profile` on `legacy-read` | Needs the R1 guard package |
| 7 | Phase 9, Assess & Define, through the A&D documentation | End point of the onboarding track. Its end-to-end run waits for Phase 6 |
| 8 | R2, R3 | Consultant read-only tools |
| 9 | Phases 3 to 7 | Write guardrails, catalog, Configuration, Validation, orchestrator |
| 10 | Phase 9 end-to-end run, then Phases 10 to 13 | Needs Configuration and Validation |

## Phases at a glance

| # | Phase | Outcome | Human checkpoint |
| --- | --- | --- | --- |
| 0 | Orient | Inventory (done), schema notes, proposed in-bounds objects. Read-only | Approve in-bounds objects |
| 1 | Scaffold | Repo, toolchain, empty plugin that loads, provenance and hygiene checks | Review layout |
| R1 | Read-only guardrails | Registry, fingerprint, `epl-read`, credential isolation, hooks, audit log. Sandbox only | Review denial evidence |
| R2 | Permitting consultant tools | Release 0.1.0: document, audit and Q&A for Permitting | Approve 0.1.0 and the Stage 0 pilot |
| R3 | EH and legacy profile | Release 0.2.0: Environmental Health tools, `legacy-read`, CityView `legacy-profile` | Approve 0.2.0 |
| 2 | Spine | Spec models, store, checks, fence spec approved as version 1 | Review schema |
| 3 | Guardrails | Write hooks, role checks, `Stop` hook, on top of R1 | Review denial evidence |
| 4 | EPL tools and catalog | `get_object_state`, `epl-config`, fence scripts as drafts | Development reviews scripts |
| 5 | Configuration agent | Fence spec built in the sandbox by catalog tools only | Review change log |
| 6 | Validation agent and fix loop | Fence spec validated. Pilot stage 1 exit | Sign the evidence pack |
| 7 | Orchestrator and gates | Stages run as isolated sessions with gates and client workspaces | Review isolation evidence |
| 8 | Intake agent | Client profile and readiness report from sources | Review a profile |
| 9 | Assess & Define agent | Agent-drafted spec that runs through to validated | Gate 2 on a drafted spec |
| 10 | Views and checks | Client, consultant and traceability views, review round trip | Review the client view |
| 11 | Residential building permit | Pilot stage 2 exit | Sign the evidence pack |
| 12 | Evals, release, fleet | Eval runner, schema drift check, versioned releases | Review the release |
| 13 | Front door and live client | Blocked on O8 and O9 | Decide O8, O9 |

---

## Phase 0: Orient

Read-only. Nothing in EPL changes in this phase.

Status on 2026-12-01: steps 1 to 5 and 7 are done. Step 4 ran on 2026-12-01 against the Echo sandbox (EnerGov 2026.1.1.17): `docs/epl-schema-notes.md` covers all six object kinds with proving queries, and every object in `config/in_bounds_objects.yaml` is proven except the column DDL's table choice. Step 6 is done: Nick signed in to the sandbox UI in the Playwright browser on 2026-12-01 and the header screenshot is `docs/evidence/phase-0/sandbox-login.png` (header only, so no permit records are captured). All six Done-when lines hold. Checkpoint passed on 2026-12-01: Nick approved the in-bounds list as version 1, a starting point that will grow (D21). Phase 0 is complete.

Reuse: `CSProServices/knowledge/permitting/data-model.md` and `gotchas.md`, `ECHO-CX/ssrs/README.md` (schema corrections), `CSProServices/changes/2026-11-03-fence-1..5`, `CSProServices/spikes/`. Every fact taken from them is re-proven by a query before it goes into the schema notes.

Steps

1. Read `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` and `docs/source-inventory.md` in full.
2. Done on 2026-11-30: `docs/source-inventory.md` lists every asset in the source repos, what it does, which skill or phase it feeds, and its disposition. Items that arrive later in `inbox/` are inventoried on arrival (Phase 2 step 7, Phase 8 step 1).
3. Done on 2026-11-30: the Status column of the skill catalog in `docs/ARCHITECTURE.md` is corrected against the inventory.
4. Connect to the sandbox with the SQL user in `ProServices2027/.env`, through the read-only query path. Until R1 builds `epl-read`, that path is the `query` command of CSProServices' `connections/epl_sql.py`, run in place with `--env <ProServices2027 .env>` and never modified. `query` runs lexer-checked reads inside a rolled-back transaction. Never run its `compile`, `snapshot`, `approve` or `apply` commands from this repo: the sandbox is on CSProServices' write allowlist, so those could write. Write `docs/epl-schema-notes.md`: the database engine and version, the EPL release, and for each object kind (permit type, custom field, workflow, fee, inspection type, review type) the tables, keys and relationships involved. Every fact carries the query that proved it.
5. Map each write in the fence proof of concept to the objects it touches: every statement in the `apply.sql` of `fence-2..5` (tables, stored procedures, DDL) and every call in `fence-1`'s `api.json` (setup API endpoints). Write `config/in_bounds_objects.yaml` with one line of justification per object.
6. Log in to the sandbox UI with the test user through Playwright and save a screenshot.
7. Done on 2026-11-30: the hook, plugin, Agent SDK and Bedrock pages were read, and the conflicts are recorded in "Doc conflicts" in `docs/source-inventory.md`.

Done when

- Every asset in the source repos appears in `docs/source-inventory.md` with a disposition.
- Schema notes cover all six object kinds, and every stated table and column has a proving query.
- Every fence proof of concept write is mapped to its objects, and the proposed in-bounds list covers exactly those objects.
- A login screenshot exists under `docs/evidence/phase-0/`.
- Every Phase 0 query ran through the read-only query path, and Phase 0 wrote nothing, shown by the query log.
- `docs/source-inventory.md` ends with a numbered list of questions for Nick.

Checkpoint: report, and wait for Nick to approve or edit the in-bounds object list.

## Phase 1: Scaffold

Status on 2026-12-01: all steps done and all four Done-when lines hold (`docs/evidence/phase-1/checks.md`). Layout changes are recorded as D23. Checkpoint passed on 2026-12-01: Nick approved the layout.

Steps

1. Create the layout from the Runtime section of `docs/ARCHITECTURE.md`, as a `uv` workspace on Python 3.11 or later, in a fresh git repo with no history from the source repos (D10).
2. Add `ruff`, `pytest`, and a single command that runs lint, tests and `claude plugin validate plugin/epl-delivery`.
3. Write `plugin/epl-delivery/.claude-plugin/plugin.json` with name `epl-delivery` and version `0.0.1`, an empty `hooks/hooks.json`, an empty `.mcp.json`, and one placeholder skill.
4. Add `.gitignore` entries for `clients/`, `inbox/`, `.env`, `.env.*` and local virtual environments.
5. Add `config/environments.example.yaml` and `config/in_bounds_objects.yaml` from the approved list.
6. Add `docs/provenance.md` rows for anything ported in this phase.
7. Add a hygiene test that fails when a tracked file holds a hostname, a SQL login name, a GUID literal outside test fixtures, or any name on a local gitignored denylist (`config/hygiene-denylist.local.txt`). The only exception is a source path in `docs/source-inventory.md` that contains a client name.
8. Add the Commands section to `CLAUDE.md`.

Done when

- The single check command passes from a clean clone.
- A session started with `claude --plugin-dir plugin/epl-delivery` lists the plugin and the placeholder skill under the `epl-delivery:` namespace.
- `git status` shows nothing from `clients/`, `inbox/` or `.env` after you create files there.
- The hygiene test fails on a planted hostname and passes once it is removed.

Checkpoint: report the layout and any change from the starting layout, recorded in `docs/DECISIONS.md`.

## R1: Read-only guardrails

Sandbox only. Nothing is released to consultants in this stage. Read the two hook references named in `docs/ARCHITECTURE.md` first.

Status on 2026-12-02: steps 1 to 7 are built (plugin 0.0.4); implementation calls are recorded as D28. The O14 spike passed against the sandbox on the default transport, `pymssql`, after `mssql-python` could not load OpenSSL 3 on the build Mac (`docs/evidence/r1/o14-spike.md`). With a driver, rows arrive typed, so step 4's `\x1f` separator and column-count check fall away (D28). Nick registered the sandbox on 2026-12-02, the live `epl-read` checks passed, and with his go-ahead the write-seam test proved a write past the lexer is rolled back. All eleven Done-when lines hold (`docs/evidence/r1/checks.md`). Checkpoint passed on 2026-12-02: Nick reviewed the denial evidence. R1 is complete.

Reuse: the lexer and hash pinning in `CSProServices/connections/epl_sql.py` with `tests/test_epl_sql.py` (D11), `CSProServices/.claude/hooks/block_raw_sqlcmd.py` and its tests, sections 5A to 5D of `CSProServices/docs/Productization-Roadmap.md`.

Steps

1. Implement the environment registry loader with every field in the Environment registry table of `docs/ARCHITECTURE.md`, and the fingerprint check. Decide where the registry lives for an installed plugin, at user level, and record the choice in `docs/DECISIONS.md`.
2. Add a minimal `epl client init <id>`: creates the client record directory, binds one registered environment, records the library version and the output root. Phase 7 extends it.
3. Run the O14 spike: sqlcmd subprocess or a Python driver, judged against rolled-back reads, safe parsing, and the single transaction Phase 4 needs. Record the result as a decision.
4. Build the `epl-read` MCP server on the chosen transport, using the environment's `.env` SQL user: `query`, `run_named_query` and `describe_table`, with every rule in the Read path section of `docs/ARCHITECTURE.md`. Parse on `\x1f` with a column-count check. Serve it over stdio and Streamable HTTP at `/mcp`, with tool names, descriptions, logging, `x-correlation-id` and `/health` per the Tyler MCP requirements (D20).
5. Isolate credentials: only the server process reads the `.env`, and nothing exports it to the session.
6. Write the guard logic as an importable, unit-tested package. Each hook script is a thin wrapper that reads stdin JSON and calls it, and exits 2 on any internal error. Register every database and write hook with `"onFailure": "block"`, and set the plugin manifest's `engines` field to a Claude Code version that supports both `onFailure` and `engines` (check the current minimum in the hooks and plugin reference pages).
7. Implement the Bash database-client deny, the `.env` deny and the `PostToolUse` audit log from the Hooks table. The audit log goes under the client record.

Done when

- `epl-read` rejects INSERT, UPDATE, DELETE, DDL and multi-statement ad hoc input, with a test for each.
- The ported lexer suite passes, including its 22 bypass cases, plus new cases for `USE`, three- and four-part names, `COMMIT`, `xp_cmdshell`, `OPENROWSET`, `OPENQUERY`, `OPENDATASOURCE` and `EXEC` of a procedure outside the in-bounds list.
- A test pushes a write past the lexer through a test seam and proves the rolled-back transaction leaves the sandbox unchanged.
- A named query whose file no longer matches its manifest hash is refused.
- A connection to an environment whose fingerprint does not match is refused.
- A table-driven test feeds recorded hook input to each hook and passes for: `Bash` with `sqlcmd`, `bcp`, `bash -c`, a driver import and the `epl_sql.py` command line denied; `.env` through Read, Grep and Bash denied; a hook script exception denied; `epl-read` allowed.
- The Bash deny holds on a fresh machine with no project virtual environment, and a deny hook whose script is missing, crashes or times out blocks the call.
- In a live session you ask for each forbidden action and the transcript shows the denial with its reason. The excerpts are saved under `docs/evidence/r1/`.
- Every tool call from that live session appears in the audit log, in order, and no line holds result data.
- Every check a hook performs is also enforced inside `epl-read`, shown by a test that calls the server directly with the hook absent (D20).
- `epl-read` answers MCP `initialize` and `tools/list` over Streamable HTTP, every tool name passes the Tyler naming check, and `/health` responds.

Checkpoint: Nick reviews the denial evidence.

## R2: Permitting consultant tools (release 0.1.0)

Status on 2026-12-03: steps 1 to 5 are built (plugin 0.1.0; `docs/evidence/r2/consultant-tools.md`). `permit-consult`, `permit-document` and `permit-audit`, four specialists, the read half of the knowledge pack and nine pinned queries are in. Nine evals pass 3 of 3, and `permit-audit` and `permit-document` ran end to end against the sandbox. Not yet true: a fresh install on a second machine, and release mechanics beyond the version bump (the marketplace organization, D15, is open, and the proprietary LICENSE awaits Tyler legal review). Client environments stay closed until the gate lines below are met. Waiting on Nick: approve 0.1.0 and name the Stage 0 pilot consultants.

Read the plugin marketplace pages named in `docs/ARCHITECTURE.md` first.

Reuse: `CSProServices/.claude/skills/permit-orchestrator/` (renamed `permit-consult`), `permit-document/`, `permit-audit/`, `CSProServices/.claude/agents/permit-*.md`, `CSProServices/knowledge/permitting/` without `queries/metrics/`, `ECHO-CX/eh-consultant-agent/README.md` (install steps).

Steps

1. For each skill, write three eval scenarios in the format in `docs/ARCHITECTURE.md` and record the baseline before porting the body. Write each scenario so it can also run as a Foundry evaluation (input, expected output, and an assertion type Foundry supports, such as `contains`, `json_validation` or `llm_judge`) (D20).
2. Port `permit-consult` (read routes only), `permit-document` and `permit-audit`. Port the four specialists in read modes with `epl-read` and no Bash. All output goes to `clients/<id>/out/`.
3. Port the Permitting knowledge pack under the plugin's `knowledge/`, scrubbed of hostnames and login names. Port the read queries into the query library with a sha256 manifest.
4. Run the evals headless against the sandbox and save the transcripts. The full eval runner stays in Phase 12.
5. Write `INSTALL.md` for consultants: the minimum Claude Code version, Claude Code on Bedrock (`CLAUDE_CODE_USE_BEDROCK=1` with Tyler AWS credentials, D19) with pinned model versions, Python 3.11, `uv`, the chosen transport, registering nothing themselves, auto memory off and `cleanupPeriodDays`.
6. Add release mechanics: version bump to `0.1.0`, changelog, `claude plugin validate`, and the marketplace manifest in Tyler's GitHub org (D15), or `--plugin-dir` instructions until that repo exists.

Done when

- Every table and column in a shipped query has a proving query in `docs/epl-schema-notes.md`, or is marked unproven in the query library.
- `permit-document` and `permit-audit` run end to end on the fence permit in the sandbox, with output only under `clients/<id>/out/`.
- Every ported skill passes its evals, and the results are recorded against the baseline.
- A fresh install on a second machine lists the skills under `epl-delivery:`.
- The hygiene test passes, and every ported file has a provenance row.

Client Test and Implementation environments open for the pilot only when all of these are true: a lead-owned registry entry with a fingerprint exists for the environment; Nick has confirmed that its `.env` SQL user is scoped to that database with no production grants; D19 keeps all data within Tyler's ecosystem (D14).

Checkpoint: Nick approves 0.1.0 and names the Stage 0 pilot consultants.

## R3: Environmental Health and legacy profile (release 0.2.0)

Status on 2026-12-03: steps 1, 2 and 5 are built here; steps 3 and 4 and their first two Done-when lines were done in Phase 8b. The nine EH evals pass 3 of 3 with the plugin loaded, and `eh-current-state` ran live on the sandbox (`docs/evidence/r3/environmental-health.md`). Design calls are D37. Waiting on the checkpoint: Nick approves 0.2.0.

Reuse: the supplied `inbox/existing-skills/Environmental health domain-v1/skills/environmental-health-domain/` (its references are identical to the ECHO-CX copy, and its SKILL.md is the newer, shorter version), `ECHO-CX/.claude/skills/eh-domain-qa/`, `eh-current-state/`, `ECHO-CX/knowledge/environmental-health/` (scrub the client name in `reviews/review-setup.md`), `ECHO-CX/ssrs/queries/`, `MiltonGA_DataExtract/SQL-CityView/extract_permit_config.py`, `build_augusta/prepare_workbook.py` and `check_export.py`.

Steps

1. Write evals first, then port `environmental-health-domain`, `eh-domain-qa` and `eh-current-state`. Rewire `eh-current-state` from Bash `sqlcmd` to `epl-read` named queries.
2. Port the EH knowledge pack under the plugin's `knowledge/`. Port the SSRS queries into the query library.
3. Build the `legacy-read` MCP server: the same lexer and rolled-back reads, its own registry entry (`system: legacy_cityview`), the password passed through `SQLCMDPASSWORD` or the chosen driver, never on a command line. Its one tool, `profile_legacy(adapter)`, runs fixed server-side code.
4. Port the CityView extractor as the first adapter. Rebuild the workbook in openpyxl with the control totals and findings from `prepare_workbook.py`, and port the `check_export.py` checks as tests.
5. Release `0.2.0`.

Done when

- A golden test runs the CityView adapter against a synthetic CityView fixture and matches the expected profile.
- A one-time local check compares sorted rows of CSV files 1 to 11 from the adapter with a same-day run of the original script on the same database, under `clients/milton/`. Nothing from it is committed.
- `eh-current-state` and `eh-domain-qa` pass their evals against the registered EH environment.
- Every R1 denial case still passes, with `legacy-read` added to the table.

Checkpoint: Nick approves 0.2.0.

## Phase 2: Spine

Status on 2026-12-01: all steps done and all Done-when lines hold (`docs/evidence/phase-2/checks.md`). Design calls are recorded as D24. Checkpoint passed on 2026-12-01: Nick approved the models.

Reuse: `CSProServices/tools/eval_common.py` (the `KINDS` list) and `evals/rows.schema.md` as a starting item model, `CSProServices/tools/make_intake_workbook.py` (sheet design), `CSProServices/changes/2026-11-03-fence-1-prerequisites/spec.md`, `CSProServices/evals/projects/sample/` (synthetic fence fixture). Implementation20 `record-service` is reference for versioning and lifecycle enforcement (D9).

Steps

1. Write Pydantic models for every object kind and for the shared item fields, change log entry and test result in `docs/ARCHITECTURE.md`. Derive kind-specific attributes from the schema notes.
2. Write the `SpecStore` interface and the file-backed implementation (O2), including versions: a draft, `approve` that freezes a numbered version with a content hash, and `diff` between versions.
3. Enforce the lifecycle table by role inside the store.
4. Implement `validate_spec` with every check listed in `docs/ARCHITECTURE.md`. Each failure names the item, the field and the fix.
5. Expose the store as the `spec-store` MCP server in the plugin: `get_item`, `list_items`, `propose_item`, `update_item`, `validate_spec`, `diff_versions`, `set_status`, `log_change`, `record_result`.
6. Add a human CLI: `epl spec validate`, `epl spec diff`, `epl spec confirm`, `epl spec approve`. Approval exists only in the CLI.
7. Author the fence permit spec by hand from the fence example workbook (`inbox/poc/`, inventoried on 2026-12-01), as a fixture under `tests/fixtures/fence/`. The fixture is synthetic sandbox data, so it may be committed.

Done when

- A red-then-green test exists for each of these: an invalid record is rejected with a field-level message, each illegal lifecycle transition is refused by role, an approved version cannot be changed, and each `validate_spec` check fails on a fixture built to break it.
- Editing an item after approval creates a new draft and leaves the approved version byte-identical.
- The fence fixture validates, and `epl spec approve` freezes it as version 1.
- A Claude Code session with the plugin loaded can call every `spec-store` tool, and `approve` is absent from the tool list.

Checkpoint: Nick reviews the models against what a real spec needs.

## Phase 3: Guardrails

Status on 2026-12-04: all four steps are built and every Done-when line holds (`docs/evidence/phase-3/checks.md`, live record in `docs/evidence/phase-3/live-denials.md`). Design calls are D38. Waiting on the checkpoint: Nick reviews the denial evidence. The plugin build now carries a stub `epl-config` server, so it must not be released until Phase 4 replaces it.

R1 built the environment registry, the guard package, the Bash and `.env` denies and the audit log. This phase adds the write-side hooks on top. Re-read the "confirm" items in the Guardrails section of `docs/ARCHITECTURE.md` before writing code.

Steps

1. Implement the remaining hooks in the Hooks table (the three `epl-config` checks and `Stop`, `SubagentStop`) in the R1 guard package and register them in `hooks/hooks.json`, with matchers written from tool names read out of a live session.
2. Make every hook on a write matcher fail closed: any exception inside the script produces a deny.
3. Extend the R1 audit hook with the write row comparison (rows changed against rows expected).
4. Stub two `epl-config` tools that do nothing, so the write hooks have something real to match in this phase.

Done when

- A table-driven test feeds recorded hook input to each hook and passes for every one of these cases: unregistered target denied, fingerprint mismatch denied, a `kind` other than `sandbox`, `test` or `implementation` denied, unapproved item denied, stale spec version denied, Validation role calling a write tool denied, consultant tool calling a write tool denied, hook script exception on a write matcher denied, read tool allowed, approved write to the sandbox allowed. The R1 Bash and `.env` cases stay in the table as regressions.
- In a live session you ask for each forbidden action and the transcript shows the denial with its reason. The excerpts are saved under `docs/evidence/phase-3/`.
- Every tool call from that live session appears in the audit log, in order.
- The `Stop` hook blocks a finish while a stubbed failure is open, and allows it once the failure is cleared.

Checkpoint: Nick reviews the denial evidence.

## Phase 4: EPL tools and catalog

Status on 2026-12-04: slices 4a and 4b are built and proven in the sandbox (catalog loader, write checker, run sequence with procedure and DDL steps, the real `epl-config` server, `get_object_state` for four kinds, and `fee-template-create`, `workflow-create`, `permit-type-create` and `custom-field-layout-create` applied and voided end to end; `docs/evidence/phase-4/slice-4a.md` and `slice-4b.md`, design calls D39 and D40). Slice 4c: the review packet for Development is built (`docs/review/catalog-v0.md`, generated by `scripts/review_packet.py`; `docs/evidence/phase-4/slice-4c.md`). The five setup API operations were deferred on 2026-12-04 (the Web API publishes no create endpoint for them and the SSO account cannot use the application login, `docs/evidence/phase-4/setup-api-swagger.md`). On 2026-12-07 Nick chose direct SQL instead (the previous project's method), and four of the five library objects became draft catalog operations, each proven live against the sandbox and compared with an object the setup API made: `library-fee-create`, `combo-box-template-create`, `review-type-create` and `inspection-type-create` (`docs/evidence/phase-4/library-objects-scan.md`, in-bounds list version 2). Still not built: library workflow steps and actions (the fence spec uses ones that exist), item review types, online layouts. Checkpoint report, with the audit log cross-checked against the database's history rows: `docs/evidence/phase-4/checkpoint.md`. Development's review of the packet is still open, so every operation stays `draft`. Nick moved on to Phase 5 on 2026-12-07 with that review open (questions for Development: `docs/review/dev-questions.md`); the cache classes for fees and combo box templates were captured the same day, and a permit type now queues the role cache clear.

The first phase that writes to EPL. Every write goes through the tool you are building, in the sandbox, as a `draft` script.

Reuse: the fence changesets `CSProServices/changes/2026-11-03-fence-1..5`, `CSProServices/tools/setup_api.py`, `build_workflow.py`, `build_custom_fields.py`, `build_cf_table.py`, `clone_casetype.py`, `db_diff.py`, `CSProServices/knowledge/permitting/write-patterns/`, `CSProServices/tools/eval_rows.py` (`from-db`, for `get_object_state`), `ECHO-CX/ssrs/queries/`, `ECHO-CX/tmp/well_permit_full.json` (object-state shape), `ECHO-CX/connections/energov_api.py` (O11).

Steps

1. Add `get_object_state(kind, key)` to the R1 `epl-read`. It returns the configured state of one object in the same shape as its spec item.
2. Build the catalog manifest format and loader described in `docs/ARCHITECTURE.md`, including the in-bounds object, `sha256` and `status` rules, and the separate sequence for DDL and stored procedures.
3. Build the `epl-config` MCP server on the O14 transport, using the environment's `.env` SQL user. One tool per catalog operation, each running the fixed sequence: validate, begin, snapshot before, execute, snapshot after, compare rows, commit and log, or roll back. Add `rollback_change_set`.
4. For each operation, apply the write-access order (D5). Where a configuration API covers it (the setup API, O11), wrap that inside an `epl-config` tool. The EnerGov MCP server covers no configuration operation (O7). Otherwise write a catalog script.
5. Turn every proof of concept write for the fence permit into a parameterized `draft` script or setup API operation, with every GUID and user id as a parameter, or retire it with a reason in `docs/source-inventory.md`.
6. Replace the Phase 3 stubs with the real tools and update the hook matchers.
7. Write `docs/review/catalog-v0.md` for Development: every script with its SQL or payload, parameters, in-bounds objects, expected rows and rollback. Flag the DDL and stored procedure calls for specific review.

Done when

- Every proof of concept write is either a catalog operation or retired with a reason.
- Each write tool has a sandbox integration test: apply, confirm the state through `get_object_state`, roll back, confirm the prior state is restored.
- A forced row-count mismatch rolls back and leaves no change log entry.
- A script naming an out-of-bounds table, procedure, DDL statement or endpoint fails to load, a script whose file does not match its manifest `sha256` fails to load, and a `draft` script fails in an environment without `allow_draft_scripts`.
- The audit log shows that every EPL write in this phase came from an `epl-config` tool.
- The review packet lists every script.

Checkpoint: Development reviews the packet. Reviewed scripts change to `reviewed` only when Nick confirms.

Deferred from Phase 4 (pick up before the first client build, with Phase 11 fee work): `library-fee-create` builds Fixed fees only. Add the other fee types a client's fee schedule will use: Calculated (formula and per-unit rates, `per_n_units`), Percentage, and tiered or table fees. Each needs a proving query for the CAFEESETUP columns it sets, a script or branch, live apply and void, and a packet entry. The builder refuses them today with a message naming the fee type.

## Phase 5: Configuration agent

Status on 2026-12-07: step 3 is built (`config/plan.py` and the `tyl_epl_spec_plan_get` tool: tiers, `depends_on`, cycle and missing-dependency refusals). The fence fixture is adapted for the sandbox (GL accounts left to the placeholder, Zoning Review as the item review, new library fee names, Building as the department). Status on 2026-12-08: step 1 is under way (D41). The `change-planning` and `config-fees` evals are written and the plan tool now sees built items. `config-fees` has its skill: its three cases pass 3 of 3 with it, against 0 of 3 without. `change-planning` passes its three cases without a skill, so it has none. Not started: the other Configuration skills' evals, `agents/configuration.md` (step 2) and the run (step 4).

Reuse: the knowledge in `CSProServices/.claude/agents/permit-{casetype,workflow,fees,customfields}.md` and `CSProServices/knowledge/permitting/config/*.md`, and `knowledge/permitting/build-sequence.md` for `change-planning`.

Steps

1. For each Configuration skill in the catalog, write three eval scenarios and record the baseline without the skill. Then write the skill, following the Skill authoring rules.
2. Write `agents/configuration.md` with tools limited to `spec-store`, `epl-config` and `epl-read`.
3. `change-planning` orders the change set from `depends_on` and stops with a clear message on a cycle or a missing dependency.
4. Run the agent on fence spec version 1 against a sandbox rolled back to its starting state.

Done when

- Starting from a rolled-back sandbox, the agent brings every fence spec item to `built`.
- The audit log for that run contains only `spec-store`, `epl-config` and `epl-read` tool calls against EPL, and no denied call was followed by the same action through another route.
- The change log holds one entry per item, each with both snapshots and matching row counts.
- A second run on the same spec makes zero writes.
- `rollback_change_set` on the run restores the starting state, proven through `get_object_state`.
- Every Configuration skill passes its evals, and the results are recorded against the baseline.

Checkpoint: Nick reviews the change log.

## Phase 6: Validation agent and fix loop

Pilot stage 1 exits here.

Reuse: the `verify.sql` pattern in each CSProServices changeset, `ECHO-CX/ssrs/queries/` for `state-diff`, `CSProServices/.playwright-mcp/` snapshots as a page map seed (reference), and `Echo - MCP Server/` read and permit-lifecycle tools for end-to-end runs, fenced as O7 describes.

Steps

1. Write evals first, then the five Validation skills.
2. Write `agents/validation.md` with tools limited to `epl-read`, the Playwright runner, and `spec-store` read plus `record_result`. The role hook denies it every write tool, so its read-only behavior does not depend on the login (D13).
3. `test-generation` produces, for every spec item, at least one state check, and for every permit type one end-to-end path from application to issuance.
4. Build the UI page map for the sandbox release under the validation package, so selectors live in one place.
5. Build the fix loop as a script: a failed check goes to Configuration with the item and the evidence, the cap comes from config (O6), and the cap triggers an escalation record.
6. Build `evidence-pack`: one document per run with results per spec item, query output and screenshots, organized to the System Validation Standard.
7. Seed three defects by hand through `epl-config` (a wrong fee amount, a missing custom field, a workflow step out of order) and run validation against each.

Done when

- Every fence spec item is `validated`, each with a state check, and the permit type has a passing end-to-end run with screenshots.
- Each of the three seeded defects is detected, routed to Configuration, fixed and re-validated inside the cap.
- A defect that cannot be fixed (a spec item that contradicts itself, built as a fixture) reaches the cap and produces an escalation record.
- A test proves the Validation agent has no tool that returns change log content.
- The evidence pack for the clean run exists, and the audit log for the whole phase shows no EPL write outside `epl-config`.

Checkpoint: Nick reviews and signs the evidence pack, as a rehearsal of Gate 3.

## Phase 7: Orchestrator and gates

Read the Agent SDK pages named in `docs/ARCHITECTURE.md` first.

Reuse: the isolation pattern in `CSProServices/tools/eval_run.py` (detached worktree, no `.env`, allowed and disallowed tool lists).

Steps

1. Build the pipeline in `orchestrator/` on the Claude Agent SDK for Python. Each stage is its own session with the plugin loaded by path and only that role's tools and MCP servers. Consultant tools are excluded from every stage session.
2. Apply the isolation settings from the Runtime section: per-client working directory, `setting_sources=[]`, auto memory disabled.
3. Store gate state in the client record. Add `epl gate approve` and `epl gate status`. A stage starts only when the gate before it is approved at the current spec version.
4. Extend the R1 `epl client init <id>` with gate state and the pipeline settings.
5. Move the fix loop from the Phase 6 script into the pipeline.
6. Carry the R2 Bedrock setting (D19) into the orchestrator configuration.

Done when

- `epl run --client fence-demo --from configuration` reproduces Phases 5 and 6 unattended and stops at Gate 3.
- Starting a stage behind an unapproved gate fails with a message naming the gate and its owner.
- Plugin skills and hooks load under `setting_sources=[]`, shown by the session init message and a populated audit log. If they fail to load, stop and report before working around it.
- A test runs two clients back to back and shows that neither session can read the other's record, memory or working files.
- The client record holds the library version the run used.
- The Bedrock path is either exercised once or reported as untested with the reason.

Checkpoint: Nick reviews the isolation evidence.

## Phase 8: Intake agent

Reuse: `epl-project-onboarding` from `inbox/existing-skills/` (the skill the plan called `pm-onboarding`), the R3 `legacy-profile`, the AssessDefine2026 scripts `AssessDefine2026/plugins/epl-assess-define/skills/epl-assess-define/scripts/epl_assess_define/` (ingest, crawl, validate and their support modules) with `references/research_playbook.md`, `data_contracts.md`, `module_catalog.json` and `module_adapters.json`, and `tests/test_pipeline.py` with its public-source Lake County fixture (`tests/fixtures/lake_county/`), `ECHO-CX/knowledge/environmental-health/deliverable-templates/discovery-workbook.csv`, and as reference only, `Process Discovery /plugins/municipal-discovery/` (run sequence, coverage matrix, confidence labels), the AssessDefine2026 module workbooks and client surveys, and `Implementation20/agents/03-client-evidence.md` (legacy profile contract).

Steps

1. Write `docs/design/epl-discovery.md` from the sources in the Reuse line (D17) and wait for Nick's review. Port `epl-project-onboarding` under its existing name (inventoried on 2026-12-01). Write evals for `epl-discovery`, then build it on the ported AssessDefine2026 scripts. Both write their outputs as client profile items through `spec-store`, each with source and confidence.
2. Write evals, then `document-ingest` (on the ported AssessDefine2026 ingest script) and `readiness-check`.
2b. Phase 8b, after R1 (D22): build `legacy-read` and the CityView `legacy-profile` adapter (R3 steps 3 and 4, with their Done-when lines), writing client profile items to `spec-store`, each with `source` of type `legacy` and a confidence.
2c. Add a minimal `epl gate approve --gate <n>` and `epl gate status` that store gate state in the client record (from Phase 7 step 3, D22). Phase 7 extends them.
3. Write the readiness checklist as data, one file per module, starting from the readiness inputs table in `docs/ARCHITECTURE.md` and the ECHO-CX discovery workbook.
4. Write `agents/intake.md`. It has no EPL tools. Its only database tool is `legacy-read`.
5. Capture one public jurisdiction's pages as a fixture so tests are repeatable. Lake County, FL is the default, because the ported AssessDefine2026 fixture already covers it from public sources.

Done when

- For the fixture jurisdiction, the agent produces a profile in which every item has a source reference and a confidence.
- Every item taken from the website is `proposed`.
- The readiness report lists each missing input by module and by owner, and the score changes when an input is added.
- Two runs on the fixture produce the same sources, jurisdiction, scope and coverage items, and the same processes by module and name (the same `process_id`, built by the playbook's naming rule) (D27).
- `epl gate approve --gate 1` records the approval, and `epl gate status` shows Gate 1 approved before Assess & Define work starts.
- All Intake skills pass their evals.

Checkpoint: Nick reviews one profile for accuracy against the source site. Passed on 2026-12-02: 10 of 10 fee findings checked against the adopted fee schedule were correct (D33). Phase 8 is complete.

Status on 2026-12-02: step 2b (Phase 8b) is built (plugin 0.0.5, D29): `legacy-read`, the CityView adapter, the `legacy_profile` kind and the `legacy-profile` skill, with its evals passing. Its golden test, the live run on the registered CityView database, the one-time comparison (accepted, D31) and the `legacy-read` denial cases hold: Phase 8b is complete (`docs/evidence/phase-8b/checks.md`). Status on 2026-12-01: steps 1 to 5 are done except 2b (Phase 8b, after R1); step 2c is the minimal `epl gate`. Checkpoint answers are recorded as D27, which amends the two-runs line. Five Done-when lines hold; the amended two-runs line holds for in-scope processes and in part for out-of-scope ones (`docs/evidence/phase-8/checks.md`). Implementation calls are recorded in D26. Answered on 2026-12-02 (D30): the two-runs line counts as met for in-scope processes, stage 6 is Off-boarding, and the Word template is ported. The crawled fee schedule's document type and the evals-first note were decided as D31. Open: applying Nick's readiness checklist answers (`docs/evidence/phase-8/readiness-questions.md`).

## Phase 9: Assess & Define agent

Status on 2026-12-03: the design is approved (D34) and the reference baseline is the registered clean sandbox `epl-baseline` (D33; build 2026.1.1.17 exported). Built (plugin 0.0.7): the spec model for A&D; the Word generator on the Tyler template; the four domain skills with three evals each; the baseline export and its tools; the 22 setup-guide rules as cited `validate_spec` checks, all `draft` (warnings) until Nick reviews one with `epl rules review` (D35); process maps; `process-mapping`, `fit-gap`, `spec-authoring` and `decision-log`, each with four evals that pass 3 of 3 runs with the skill (`docs/evidence/phase-9/skill-evals.md`); the `assess-define` agent; and the four A&D documents with `epl ad generate`. Five end-to-end trials on copies of the Lake County draft profile (trials 2 to 5 against the live sandbox) drafted 36 to 47 proposed items that pass `validate_spec` with 0 errors, and generated 9 documents each. The first three could not write process maps (the runner used a `Write(path)` rule, which headless mode never matches; it must be `Edit(path)`). Trials 4 and 5 wrote maps for all five business process guides. Nick reviewed the generated documents on 2026-12-03 and found them good. Still to do: Gate 2 on a drafted spec with Nick (deferred by Nick on 2026-12-03 are an interactive `epl decision review` for workshops and an apply step that fills blocked items' values from answered decisions; the open question is how a client's spoken answer is cited as evidence), the D25 Markdown onboarding drafts moved to the Word generator, and Canada and US Virgin Islands handling checked on a real client.

Reuse: the domain skills Nick supplies, the R3 `environmental-health-domain`, the ECHO-CX evidence discipline (`eh-gather-requirements`, `eh-draft-deliverables`, `evidence-file.template.md`, `deliverable-templates/`), and for `spec-authoring` (D17): `CSProServices/.claude/skills/permit-intake/`, `CSProServices/tools/make_intake_workbook.py`, and the setup-guide rules and guidance in `AssessDefine2026/plugins/epl-assess-define/skills/epl-assess-define/references/guide_bundle/setup_rules.json` (D18). As reference only: the client build decision log in `CSProServices/changes/2026-11-16-*` (fit-gap pattern) and `ECHO-CX/output/EH_AD_Methodology/` (reverse-engineered baseline).

Steps

1. Port the four supplied domain skills (land development, business licensing, code enforcement, professional licensing) alongside the R3 Environmental Health skill. Write `process-mapping` from the process inventory the Phase 8 `epl-discovery` produces.
2. Convert the reference configuration export into baseline records in spec format.
3. Write `docs/design/spec-authoring.md` (D17) and wait for Nick's review. Then write evals, then `fit-gap`, `spec-authoring` and `decision-log`. `spec-authoring` replaces the Excel workbook and absorbs `permit-config-guide`.
4. Rewrite the 22 setup-guide rules as `validate_spec` checks keyed to spec object kinds, each with its guide citation and status `draft` (D18). Port the per-guide guidance as a reference for `spec-authoring` and `change-planning`, without the full extracted guide text. Prove each rule against the sandbox where it can be checked, and list the rest for Nick to review.
5. Write `agents/assess-define.md` with `epl-read` and `spec-store` drafts only.
6. Generate the A&D documentation from the client profile, the draft spec and the decision log: the discovery report and process inventory, a business process guide per process (As-Is and To-Be from `process-mapping`), the decision log, and the configuration requirements spec. Word documents use the Tyler Word template. Reuse: `ECHO-CX/knowledge/environmental-health/deliverable-templates/`, and as reference only, the AssessDefine2026 renderers and the Implementation20 Discovery Report and Business Process Guide page templates.

Done when

- From the Phase 8 profile, the agent drafts a spec for the fence permit and one other permit type that passes `validate_spec`.
- Every drafted item has source, confidence, owner and process.
- Every departure from the baseline is flagged with the baseline value, the client value and the reason.
- The decision log lists each open question with the item it blocks.
- Every setup-guide rule is a `validate_spec` check with its citation. A `draft` rule warns and a `reviewed` rule fails, each shown by a test.
- A person can confirm items and approve the version through the CLI, which satisfies Gate 2.
- The A&D documentation for the fixture jurisdiction is generated, every statement in it traces to a profile or spec item with its source, and every open decision appears in the decision log.
- Deferred until Phase 6 is done (D22): the agent-drafted fence spec, once approved, runs through Configuration and Validation to `validated` with `epl run`. This is the first true end-to-end run.

Checkpoint: Nick performs Gate 2 on a drafted spec and reports what he had to correct.

## Phase 10: Views and checks

Reuse: the R2 `permit-document` output as the starting consultant view, `ECHO-CX/knowledge/environmental-health/deliverable-templates/` for the client view, `CSProServices/tools/make_intake_workbook.py` for the review export, and as reference only, the Implementation20 `record-service` render step.

Steps

1. Generate the three views in the Documentation views table from any spec version, as Markdown and HTML. The client view includes a workflow diagram per permit type.
2. Generate a review export for clients as an Excel file, grouped by business process, showing only items the client owns or must confirm.
3. Import a returned review file. Every change lands as `proposed` with who and when.
4. Add confirmation lists driven by the `owner` field.

Done when

- All three views exist for the fence client and regenerate identically from the same spec version.
- The traceability view has a row for every spec item that links the requirement, the change log entry and the test result.
- A review file with one edited value and one confirmation imports as one `proposed` change and one confirmation, each attributed, and the approved version is unchanged.
- A review file with an invalid value is rejected with the cell and the reason.

Checkpoint: Nick reviews the client view as a client would.

## Phase 11: Residential building permit

Pilot stage 2. Confirm O9 before starting.

Reuse, reference only: the pool and spa changesets in `CSProServices/changes/` (review fee conditions, multiple inspections) and the client build generators for fee templates and valuation.

Steps

1. Extend the models for calculated fees, review cycles, multiple inspections and a fee schedule shared across permit types. Add schema notes with proving queries for each new table.
2. Add catalog scripts for the new operations, as drafts, with a review packet.
3. Extend the Configuration and Validation skills and their evals.
4. Extend `change-planning` for shared objects: a shared fee schedule is written once per change set, whatever number of permit types reference it.

Done when

- Every Phase 5 and Phase 6 "Done when" line holds for the residential building permit.
- A change to the shared fee schedule produces one write to that schedule, and validation passes on both permit types afterward.
- A dependency-order test shuffles the spec items and still gets a valid build order.
- The fence permit still validates after the residential permit is built in the same sandbox.

Checkpoint: Nick signs the evidence pack.

## Phase 12: Evals, release and fleet

Reuse: `CSProServices/tools/eval_run.py`, `eval_compare.py`, `eval_report.py` and `evals/` (rubric, question bank), and the R2 release mechanics.

Steps

1. Build `epl evals run`: runs every scenario under `evals/` for each configured model and reports per skill, per model, against baseline. Add a Foundry target that runs the same scenarios as Foundry evaluations on Claude, GPT and Gemini models from the Foundry catalog (D20).
2. Bring every skill to at least three scenarios.
3. Build a schema drift check that replays the proving queries in `docs/epl-schema-notes.md` against a live environment and fails on any fact that no longer holds.
4. Extend the R2 release mechanics with a tagged build of the plugin and a supported EnerGov version list.
5. Add `epl client upgrade <id>` and `epl fleet status`, which lists each client with its library version and spec schema version.

Done when

- `epl evals run` produces a report covering every skill in the catalog, with the model recorded on each result.
- The drift check fails with the table and column named when a test renames a column in a scratch copy of the notes.
- `epl fleet status` shows two client workspaces on different library versions, and `epl client upgrade` brings the older one forward with its spec still valid.
- A release is cut and loads cleanly in a fresh session.

Checkpoint: Nick reviews the release.

## Phase 13: Front door and live client

Blocked on O8 and O9. When Nick opens it, plan it with him before building. The expected shape: a per-client collection site stamped from one template, guided input validated on entry, every submission landing as `proposed` through the same import path as Phase 10, then Intake through Gate 2 on one live project.
