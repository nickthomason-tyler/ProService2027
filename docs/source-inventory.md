# Source inventory

What already exists in the source projects, what each asset does, and what happens to it in this repo. This file covers Phase 0 steps 2 and 3 of `PLAN.md`. It was written on 2026-11-30 from a read-only review of the source repos. Nothing in them was changed.

Read it with these rules:

- **Source repos are read-only.** Port by copying. Every ported file gets a row in `docs/provenance.md`.
- **Client data is never copied here.** Client names appear in this file only where they are part of a source path. No client facts are reproduced.
- **Facts about EPL tables in this file are leads, not proof.** Each one is re-proven by a query in Phase 0 and recorded in `docs/epl-schema-notes.md`.

Dispositions:

| Disposition | Meaning |
| --- | --- |
| Port | Copy into this repo, adapt, and test. Provenance row required |
| Rebuild | Keep the design, rewrite the code |
| Reference | Read for design or content. No code is copied |
| Defer | Port later than the phase named, or in a later release |
| Retire | Do not carry forward |
| Leave | Out of scope for this project. Stays in its source repo |

## Sources at a glance

| Source | Path | Version state on 2026-11-30 | Role |
| --- | --- | --- | --- |
| CSProServices | `/Users/nick.thomason/Tyler_Codex_Projects/CSProServices` | Commit `3ba96cc`. Uncommitted: `docs/superpowers/specs/2026-11-18-evaluation-set-design.md` (modified), the intake template xlsx (modified), `docs/Leadership-Summary.md` and `docs/Productization-Roadmap.md` (untracked). Local `main` is 10 commits ahead of its remote | Permitting configuration agents. Code source |
| ECHO-CX | `/Users/nick.thomason/Tyler_Codex_Projects/ECHO-CX` | Commit `d3c5369`. 12 modified files (including `ssrs/README.md` and `ssrs/queries/ds_fee_detail.sql`) and 19 untracked items (including `CLAUDE.md`, `connections/*.py`, `eh-consultant-agent/`) | Environmental Health A&D agent. Code source |
| MiltonGA_DataExtract | `/Users/nick.thomason/Tyler_Codex_Projects/MiltonGA_DataExtract/SQL-CityView` | Not a git repo. Record file mtimes and sha256 at port time | CityView legacy configuration extract. Code source |
| Echo - MCP Server | `/Users/nick.thomason/Tyler_Codex_Projects/Echo - MCP Server` | Not a git repo | EnerGov Web API MCP server. Reference |
| Implementation20 | `/Users/nick.thomason/Tyler_Codex_Projects/Implementation20` | Not reviewed for state | A&D agent team design and record service. Reference only |
| AssessDefine2026 | `/Users/nick.thomason/Tyler_Codex_Projects/AssessDefine2026` | Not a git repo. Record file mtimes and sha256 at port time | A&D Codex plugin, module workbooks, client surveys. Code source for its ingest, crawl and validate scripts only (D9). Otherwise reference |
| Legacy Data Analysis | `/Users/nick.thomason/Tyler_Codex_Projects/Legacy Data Analysis` | Not reviewed for state | Per-client legacy folders, an Incode extractor with tests. Reference only |

Because two code sources have uncommitted changes, a provenance row records the commit, an "uncommitted working tree" flag and the sha256 of the copied file.

## CSProServices

A Claude Code agent package for Permitting module configuration. It has 362 offline tests across 20 files (last recorded run had no failures). It built the fence permit end to end and a nine-permit-type client build in the sandbox.

| Asset | Path | Purpose | Maturity | Target | Disposition | Known defects |
| --- | --- | --- | --- | --- | --- | --- |
| Guarded SQL client | `connections/epl_sql.py` | Lexer-based read-only check, reads inside a rolled-back transaction, NOEXEC compile, hash-bound approve and apply, write allowlist read only from the root `.env` | 105 tests (`tests/test_epl_sql.py`), including 22 bypass cases. Used on 30 changesets | R1 (`epl-read`), Phase 4 (`epl-config`) | Port the lexer and the hash pinning (D11). Transport is O14 | `parse_rows` splits on `\|` and pairs with `zip`, so a value containing `\|` shifts every later column. `.env` is read relative to `REPO_ROOT`, which points into the plugin cache once installed. One subprocess per call, so a multi-step transaction cannot be held. Multi-statement reads are accepted |
| Raw sqlcmd hook | `.claude/hooks/block_raw_sqlcmd.py`, `.claude/settings.json` | PreToolUse hook that blocks `sqlcmd` in Bash. Permission rules for allow, ask and deny | 11 tests | R1 hooks | Port and fix | Returns 0 (allows) on bad hook input. Matches only `sqlcmd`; `bash -c`, `bcp` and drivers are known gaps. `.env` is denied for Read but not for Bash. `APPROVED` and `APPLIED.*` files are protected only by skill text |
| Permitting knowledge pack | `knowledge/permitting/` (`data-model.md`, `gotchas.md`, `build-sequence.md`, `setup-data-migration.md`, `config/`, `write-patterns/`) | Permit-module data model, gotchas (triggers, ROWVERSION, char(36) ids, cache layers), build tiers, proven write patterns | 40 tests (`tests/test_knowledge_pack.py`); live column checks with `EPL_LIVE=1`. Records SQL Server 2019 but not the EnerGov release | Phase 0 seed, R2 | Port (R2). Seed schema notes (Phase 0) | Proves that columns exist, not each fact. Nested folders (D12 exception) |
| Read queries | `knowledge/permitting/queries/{inventory,casetype,workflow,fees,customfields}.sql`, `queries/audit/*.sql` | Parameterized reads per permit type | Checked read-only by test | R2 query library | Port as hash-pinned named queries | Multi-statement `DECLARE` scripts with tagged result sets. `casetype.sql` returns a person's name (`AssignedTo`), so masking must work by source column |
| Metrics queries | `knowledge/permitting/queries/metrics/{permits,fee_payments}.sql` | One row per permit and per payment for the scorecard | Used by the scorecard | None | Leave | Row-level resident data. Must not ship in a read-only release |
| Router skill | `.claude/skills/permit-orchestrator/` | Main-session router for document, qa, audit and draft modes | Used on all runs | R2 | Port read routes only, renamed `permit-consult` | Name collides with the D7 orchestrator |
| Document skill | `.claude/skills/permit-document/` | Runs the four specialists and writes per-permit-type documentation | One generated output (`docs/Pool (Residential)/`) | R2, Phase 10 consultant view | Port | Writes server and database into tracked `docs/`. Output must move to `clients/<id>/out/` |
| Audit skill | `.claude/skills/permit-audit/` | Severity-ranked configuration findings | Never run end to end | R2 | Port | Untested end to end |
| Intake skill | `.claude/skills/permit-intake/` | Turns a workbook, PDF or chat request into `changes/<slug>/spec.md` | Used on fence, pool and the client build | Phases 2 and 9 | Reference | Free-form Markdown spec |
| Build skill | `.claude/skills/permit-build/` | Draft changeset, self-check, approve, apply, verify, rollback | Used on 30 changesets | Phases 4 and 5 | Reference | Agents draft SQL, which D5 forbids |
| Specialist agents | `.claude/agents/permit-{casetype,workflow,fees,customfields}.md` | Per-object specialists, each owning its tables, knowledge file and queries | Used on all runs | R2 (read modes), Phase 5 knowledge | Port read modes, Bash removed | Tools include Bash and Write, and the prompts allow ad hoc SELECTs |
| Setup API writer | `tools/setup_api.py` | Admin setup API writes for inspection, submittal, task, activity and item review types, workflow steps and actions, fees, ComboBox templates | 33 tests. Used on fence-1 and the client build | Phase 4 (O11) | Port as an `epl-config` back end. Deferred 2026-12-04; fee, ComboBox template, inspection and submittal types became direct SQL catalog operations on 2026-12-07 | Runs through `send.js` in a signed-in browser, invisible to `epl-config` hooks. No delete endpoints, so rollback is manual |
| Workflow generator | `tools/build_workflow.py` | Workflow spec JSON to SQL | 23 tests | Phase 4 | Port as a catalog script generator | Emits GUIDs inline |
| Custom field generators | `tools/build_custom_fields.py`, `tools/build_cf_table.py` | Custom field and table field SQL | 5 and 17 tests | Phase 4 | Port as catalog script generators | Emits GUIDs inline |
| Clone generator | `tools/clone_casetype.py` | Read-only generator for a clone-permit-type changeset | 17 tests | Phase 4 | Port | None noted |
| DB diff | `tools/db_diff.py` | Before and after snapshot comparison | 5 tests. Used in spikes | Phases 4 and 6 | Port | None noted |
| Eval tooling | `tools/eval_common.py`, `eval_rows.py`, `eval_run.py`, `eval_compare.py`, `eval_report.py`, `eval_questions.py`, `evals/` | Backtest pipeline: row model, DB extractor in spec-like shape, headless worktree runner, comparison, report, question bank | About 78 tests. No real backtest run (`runs.csv`, `gaps.csv` are header-only) | Phase 2 (row model), Phase 4 (`eval_rows.py from-db` for `get_object_state`), Phase 7 (isolation pattern), Phase 12 | Port | `eval_run.py` runs with no `.env` by design, so it cannot evaluate skills that read the database |
| Intake workbook | `tools/make_intake_workbook.py`, `templates/Config Insert Template - EPL-Permitting-Intake-Workbook.xlsx` | Defines the intake workbook sheets (CaseTypes, WorkClasses, Templates, Workflow, Fees, CustomFields, Picklists, Decisions) | 7 tests | Phase 2 model design, Phase 10 review export | Reference | Template has uncommitted changes |
| Fence changesets | `changes/2026-11-03-fence-1-prerequisites` through `fence-5-case-type` | The proof of concept. See "Fence permit proof of concept" below | Applied and verified | Phase 0 step 5, Phase 4 | Port as catalog scripts, GUIDs as parameters | Hard-coded GUIDs and a real user id in `spec.json` |
| Pool and spa changesets | `changes/2026-11-02-*spa*`, `changes/2026-11-03-spa-*`, `cf-pilot-*`, `cf-table-spa-equipment` | Clone, fee template, role security, review fee conditions, setup API, workflow actions | Applied | Phase 11 (review fees, multiple inspections) | Reference | Hard-coded GUIDs |
| Restore changeset | `changes/2026-11-03-restore-epl-research` | `RESTORE DATABASE` | Approved, never applied | None | Retire | Must never be a catalog operation |
| Client build changesets | `changes/2026-11-16-*` (14 changesets and one planning folder) | A nine-permit-type client build | Applied, some partial sends | Phase 9 fit-gap pattern, Phase 11 | Reference only. Never copied | Client data, already pushed to the private remote (see "Hygiene findings") |
| Client build generators | Gitignored `sources/` folder inside the client planning changeset | Fee templates, valuation, case types, library specs (about 2,300 lines) | Untested, not in git | Phase 11 | Reference | Client-specific |
| Decode spikes | `spikes/2026-11-02-custom-fields`, `2026-11-03-{fee-conditions,fence-decode,setup-api-types,table-field,wf-actions,workflow}` | Before and after DB diffs and network captures of UI saves | Evidence for the write patterns | Phase 0 schema notes, Phase 4 | Reference | `fence-decode` has no README. Snapshots are gitignored |
| Playwright snapshots | `.playwright-mcp/` (384 files, gitignored) | Interactive UI checks | Evidence only | Phase 6 page map seed | Reference | Contains sandbox UI state |
| Synthetic fence fixture | `evals/projects/sample/` | Fake fence project used by tests | Used in tests | Phase 2 fixture fallback | Port | Synthetic only |
| Overview docs | `docs/EPL-Permitting-Agents-Overview.md`, `docs/Leadership-Summary.md` | Team overview and leadership summary | Current to 2026-11 | Background | Reference | `Leadership-Summary.md` is untracked |
| Productization roadmap | `docs/Productization-Roadmap.md` | Per-client variables, skills to build, hardening (Production safety, credentials, audit, PII, test refresh, release) | Untracked | R1, R2, Phase 7 | Reference | Its read-only and per-consultant login items are superseded by D13 |
| Other API clients | `connections/energov_api.py`, `confluence_api.py`, `ai_foundry_api.py`, `dynamics_mcp.py` | Copies of the ECHO-CX clients plus Confluence | Not tested here | See ECHO-CX | Port from ECHO-CX, not from here | Duplicates |
| Scorecard and dashboard | `scorecard/`, `tools/metrics.py`, `tools/metrics_engine.py`, `dashboard/` | Community Development Scorecard (Angular and Forge) | 21 tests plus 1 TypeScript spec | None | Leave | Out of plan scope |

## ECHO-CX

A Claude Code agent package for the A&D phase of Environmental Health implementations. One persona, five skills, a knowledge pack and stdlib API clients. No tests or evals for the skills.

| Asset | Path | Purpose | Maturity | Target | Disposition | Known defects |
| --- | --- | --- | --- | --- | --- | --- |
| EH consultant agent | `.claude/agents/eh-consultant.md` | One persona routing to five skills | Used on several engagements | R3 | Reference | Combines Intake and A&D with Bash, Write and WebFetch. Rules live only in the prompt |
| EH regulatory domain skill | `.claude/skills/environmental-health-domain/` (SKILL.md and six references) | Food, onsite wastewater and wells, hazardous waste, pools, body art and other regulated businesses, cross-program operations | Most mature skill. Self-contained | R3, Phase 9 domain skill | Port as is | Stray untracked `references/ECHO-CX.code-workspace` (exclude) |
| EH configuration Q&A skill | `.claude/skills/eh-domain-qa/` | How to configure EH in EPL, routed into the knowledge pack | Used | R3 | Port with the knowledge pack | Depends on `knowledge/` outside the skill folder |
| EH current-state skill | `.claude/skills/eh-current-state/` with `reference-queries.sql` | Reads a live EPL database into a reusable vs net-new inventory | Proven on the reference instance | R3 | Port, rewired to `epl-read` | Runs `sqlcmd` from Bash, which the R1 hook denies |
| Requirements and deliverables skills | `.claude/skills/eh-gather-requirements/`, `eh-draft-deliverables/` | Merge sources into a tagged `evidence.md`, then draft four A&D deliverables | Proven | Phases 8 and 9 | Reference | No check that every template row is emitted |
| EH knowledge pack, generic part | `knowledge/environmental-health/{config,reviews,gis,integrations}/` | Generic EPL configuration knowledge (about 60 percent of the pack) | Distilled from 28 source guides, ingest log in `sources/README.md` | R3, Phase 9 product capability catalog | Port | Each file has an EH section to keep or trim. `reviews/review-setup.md` line 20 names a real client (scrub on port) |
| EH knowledge pack, EH part | `knowledge/environmental-health/{data-model,build-sequence,gotchas}.md`, `runtime/` | EH-specific model and runtime limits | Used | R3 | Port | Models the Operational Permit (`BLLICENSETYPE`), not the Permit module the fence pilot uses |
| Raw source guides | `knowledge/environmental-health/sources/` (gitignored) | Tyler guides the pack was distilled from | Local only | None | Leave | Not to be redistributed |
| Deliverable templates | `knowledge/environmental-health/deliverable-templates/` (`discovery-workbook.csv`, `build-checklist.md`, `assess-and-define-narrative.md`, `config-requirements-spec.md`), `evidence-file.template.md` | A&D deliverable skeletons and a 50-question discovery workbook with Source, Confidence, Owner and Status columns | Used on engagements | Phase 8 readiness checklist, Phases 9 and 10 | Reference | Hand-edited Markdown and CSV, while the plan generates documents from the spec |
| Source tag conventions | Throughout the skills | `[DOC]`, `[WEB]`, `[NOTE]`, `[DB]`, `[INFERRED]`, `high`, `med`, `low`, `TBD`, `CONFLICT` | In use | Phase 2 `source` and `confidence` fields, Phase 9 `decision-log` | Reference | `[DB]` and `[INFERRED]` have no plan equivalent. Spelling `med` vs `medium` |
| SSRS read queries | `ssrs/queries/ds_{permit_header,workclass_summary,custom_field_detail,fee_detail,workflow_detail,required_cert_license,required_contact_type}.sql` | Permit-module reads per permit type and work class, SELECT-only | Backs a deployed report | Phase 0 seed, R3 query library, Phase 4 `get_object_state`, Phase 6 `state-diff` | Port | `ds_fee_detail.sql` has uncommitted changes. No dedicated full-attribute query for inspection or review types |
| SSRS schema corrections | `ssrs/README.md` | Joins verified from foreign keys (workflow chain, fee bridge, GL and payment tables, custom field pointer) | Uncommitted changes | Phase 0 schema notes | Reference | Uncommitted |
| SSRS reports and deploy | `ssrs/reports/*.rdl`, `ssrs/scripts/deploy_ssrs.ps1`, `ssrs/tests/` | The Permit Module Configuration report and its deploy script | 15 static tests (untracked) | None | Leave | Separate deliverable |
| EnerGov Web API client | `connections/energov_api.py` | Two-layer auth (OAuth for Swagger, app login cookie for data), Swagger discovery, guarded GET and POST | Used. Untracked in git | Phase 4 (O11) | Port | Guards are substring matches that `allow_writes=True` switches off |
| Foundry and Dynamics clients | `connections/ai_foundry_api.py`, `connections/dynamics_mcp.py` | Foundry catalog and generate. Dynamics MCP initialize and list | Untracked in git | O1 runtime question, later support knowledge | Reference | None noted |
| User insert script | `connections/insert_users_from_template.sql` | Inserts users cloned from a template user | Untracked | None | Retire | Free-form write outside any catalog |
| Distributable copy | `eh-consultant-agent/` | Cleaned, self-contained copy of the agent with install steps | Untracked | R2 INSTALL.md | Reference | Duplicate of the top-level package |
| Reverse-engineered baseline | `output/EH_AD_Methodology/Food_Establishment_Reverse_Engineered_CurrentState.md` (gitignored) | Current-state baseline built from the reference instance | Local only | Phase 9 `fit-gap` pattern | Reference | None noted |
| Object-state prototype | `tmp/well_permit_full.json` | Permit type plus resolved workflow template as JSON | Local only | Phase 4 `get_object_state` shape | Reference | None noted |
| Inspection arrival window design | `docs/superpowers/specs/2026-10-20-inspection-arrival-window-design.md` | Web API write service design | Design only | None | Leave | Writes outside any catalog. Names a client |
| Engagement folders | `engagements/` | Per-client evidence and drafts | Client data | None | Never copied | Client data |

## MiltonGA_DataExtract (SQL-CityView)

Read-only configuration extracts from restored legacy databases on a Tyler-side SQL Server (the plan's intermediary database). No git, tests or README.

| Asset | Path | Purpose | Maturity | Target | Disposition | Known defects |
| --- | --- | --- | --- | --- | --- | --- |
| CityView extractor | `extract_permit_config.py` (288 lines) | Configured catalog left-joined to usage counts and first and last use, for permit types, subtypes, work classes, fees, inspections and `att*` custom columns. Writes 12 numbered CSVs | Used on two CityView clients | R3 `legacy-profile` CityView adapter | Port into `legacy-read` | Passes the password on the command line with `-P`. Read-only by convention only. Modified on Nov 16, after the existing CSV outputs (Nov 12), so the current code has never been shown to produce them. Some `ORDER BY` clauses can tie |
| Second legacy schema extractor | `extract_stlouispark_config.py` (490 lines) | Same pattern for a different legacy schema (permits, licenses, code enforcement, fee groups and tables, inspections, counts) | Used on one client | Later adapter | Defer | `.cache/*.json` is never cleared, so reruns can serve stale data |
| Workbook preparer | `build_augusta/prepare_workbook.py` | Types values, adds a permit key, builds a master list, findings and control totals | Used | R3 | Port | Paths passed as arguments; check for client-specific logic on port |
| Export checker | `build_augusta/check_export.py` | Checks every data cell of the workbook against the prepared data, plus chart and zip integrity | Used | R3 tests | Port the logic as tests | Hard-coded paths |
| Workbook builders | `build_augusta/build_workbook.mjs`, `build_stlouispark/build_workbook_slp.mjs` | Builds a 16 or 17 sheet consolidated workbook with formulas and previews | Used | R3 | Rebuild in openpyxl | Depends on the Codex-only `@oai/artifact-tool`. `node_modules` is a symlink into the Codex runtime. No `package.json` |
| Second schema preparer | `build_stlouispark/prepare_slp.py` | Preparer for the second schema | Used | Later adapter | Defer | One finding has a hard-coded count |
| First-version builder | `output/tmp/{prepare.py,build.mjs,check_export.py}` | Original single-client version | Superseded | None | Retire | Hard-coded client name and paths |
| Extract outputs | `output/`, `output_augusta/`, `output_stlouispark/` | CSVs and consolidated workbooks | Client data | R3 one-time local check only | Never copied into tracked files | Client data. `output_augusta/0_summary_by_permit_type.csv` has no generating script here |
| Connection settings | `.env.local` | sqlcmd settings | Not opened | None | Never read or copied | Secrets |

How the CSV outputs map to spec object kinds:

| Spec kind | CityView files | Fit |
| --- | --- | --- |
| `permit_type` | 1 permit types, 2 subtypes, 3 work classes, 4 combinations in use | Strong |
| `custom_field` | 10 field catalog with percent populated, 11 fields in use per type, 12 top values | Good (columns, not layouts). File 12 holds raw free-text values, so it needs masking |
| `fee` | 5 catalog with calculation expression, 6 fees per type, 7 fee items | Good. Amounts are historical, not rates |
| `inspection_type` | 8 catalog, 9 per permit type | Good |
| `workflow` | None | Gap |
| `review_type` | Only a plan-check flag on subtypes | Gap |

## AssessDefine2026 (partial code source)

An internal Codex plugin for evidence-grounded A&D discovery across all EPL modules (`plugins/epl-assess-define`, last modified 2026-09-15). Python 3.11 with `openpyxl`, `pypdf` and `python-docx`. 9 tests (`tests/test_pipeline.py` 7, `tests/test_registration.py` 2). Only the ingest, crawl and validate scripts are ported (D9). Paths below are relative to `plugins/epl-assess-define/skills/epl-assess-define/`.

| Asset | Path | Purpose | Target | Disposition | Known defects |
| --- | --- | --- | --- | --- | --- |
| Crawler | `scripts/epl_assess_define/crawler.py` | Controlled crawl of approved public seed URLs | Phase 8 `epl-discovery` | Port | Check rate limits and robots handling on port |
| Ingest | `scripts/epl_assess_define/ingest.py` | Reads supplied DOCX, XLSX and PDF files | Phase 8 `document-ingest` | Port | Source files are untrusted data: run with `python3 -I`, paths as arguments |
| Validation | `scripts/epl_assess_define/validation.py` | Validates run outputs before completion | Phase 8 | Port | Output contract changes to `spec-store` profile items |
| Support modules | `scripts/epl_assess_define/{model,run,cli,io_utils,constants}.py`, `resources/module_catalog.json`, `resources/module_adapters.json` | Run model, run directory, CLI, module catalog the scripts depend on | Phase 8 | Port with the scripts | The `approve` command overlaps the spec store's approval; drop it |
| Research references | `references/research_playbook.md`, `data_contracts.md`, `module_catalog.json`, `module_adapters.json`, `qa_rubric.md` | The scripts' data contracts and the research method | Phase 8 `epl-discovery` | Port as skill references | None noted |
| Client manifest template | `assets/client.template.yaml` | Per-run client manifest | Phase 8 | Reference | Replaced by the client record |
| Setup-guide tools | `scripts/guide_tools/{extract_setup_guides,validate_setup_guides,build_setup_rules}.py` | Setup guide DOCX (41 guides, 2020 to 2025) to setup rules and guidance | Later, when guides need a refresh | Defer (D18). This copy is canonical over the Codex copy | About 1,100 lines of DOCX parsing. Reads Tyler training material from a local folder |
| Setup rules and guidance | `references/guide_bundle/setup_rules.json`, `guide_bundle_manifest.json` | 9 dependency rules and 13 validation citations with guide provenance, plus per-guide overview, setup order, prerequisites and action constraints | Phase 9 `validate_spec` checks and `spec-authoring` reference | Port the rules and guidance (D18) | Rules are keyed to intake-app section ids, not spec object kinds. 19 of 41 guides have no setup order or prerequisites extracted |
| Extracted guide text | `references/guide_bundle/extracted_guides.json` | Full text extracted from the setup guides | None | Leave (D18) | Raw source text, not shipped |
| Renderers | `scripts/epl_assess_define/render*.py`, `resources/*.mjs`, `package.json` | Word, Excel, Markdown and PowerPoint packets | Phase 10 views | Reference | PowerPoint rendering needs Node and the Codex runtime |
| Pipeline tests | `tests/test_pipeline.py` | End-to-end pipeline test | Phase 8 | Port with the Lake County fixture | None noted |
| Test fixture | `tests/fixtures/lake_county/` | Discovery report and implementation model for Lake County, FL | Phase 8 fixture jurisdiction | Port. Built from public sources only (Nick, 2026-11-30) | None noted |
| Codex packaging | `.codex-plugin/`, `scripts/register_local_plugin.py`, `tests/test_registration.py`, `skills/epl-assess-define/agents/openai.yaml` | Codex plugin registration | None | Retire | Codex-specific |

## Atlas_v2 (reference only, rule logic)

A Next.js and Prisma web app for guided permit configuration capture: sections for permit type and work class, workflow, fees, and custom fields, with readiness scoring, a canonical JSON export and role-aware editing (consultant, client, reviewer). `/Users/nick.thomason/Tyler_Codex_Projects/Atlas_v2`, a git repository with no commits yet and 266 uncommitted paths on 2026-12-03, so record file sha256 values at any port time. Nothing is ported as code (D34 decision 8: the spec store replaces the intake workbook and the app's role).

| Asset | Path | Purpose | Target | Disposition | Known defects |
| --- | --- | --- | --- | --- | --- |
| Setup rules | `lib/knowledge/setup-rules.json` | The setup-guide rules the intake app checks, keyed to its section ids. Rule ids from the 22 rules in `plugin/epl-delivery/data/rules/setup-rules.yaml` (for example `dep-workflow-template-name-required`) appear in this file; the two files were not compared rule by rule. The plugin's rules are keyed to spec object kinds (D18, D35) | Phase 9 `validate_spec` rules | Reference. The rules are rewritten, not copied | Keyed to the app's section ids, not spec kinds. Guide citations name a file and year, not a page |
| Section model and readiness scoring | `app/`, `lib/` | How the app groups fields and scores readiness | Phase 9 `spec-authoring`, Phase 10 review export | Reference | Replaced by spec kinds and `validate_spec` |
| Canonical export and migration test | `tests/migration-export.test.ts`, `mappings/` | Canonical JSON export of a configuration | Phase 10 review export | Reference | Not read for this inventory beyond the file list |

## Supplied by Nick (inbox, 2026-12-01)

Files Nick placed in `inbox/`. Record each file's sha256 in `docs/provenance.md` when it is ported (source repo: "inbox, supplied by Nick").

| Asset | Path under `inbox/` | Purpose | Size | Target | Disposition | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Project onboarding skill | `existing-skills/epl-project-onboarding/` (SKILL.md, `references/Project_Initiation.md`) | Source-grounded Project Summary, six-stage implementation plan, welcome email and kickoff agenda from contract, SOW, RFP and requirements | SKILL.md 320 lines, reference 260 lines | Phase 8 Intake | Port under its existing name | The skill the plan called `pm-onboarding`. The welcome email stays a draft for the PM |
| Land development domain skill | `existing-skills/land-development-domain/` (SKILL.md and 6 references) | Zoning, entitlements, permitting, plan review, inspections | SKILL.md 40 lines | Phase 9 | Port | Description 896 characters |
| Business licensing domain skill | `existing-skills/business-licensing-domain-v1/skills/business-licensing-domain/` (SKILL.md and 4 references) | Local business licensing, business tax receipts, occupation tax | SKILL.md 39 lines | Phase 9 | Port the skill folder | Packaged as a plugin; the plugin wrapper is not used |
| Code enforcement domain skill | `existing-skills/code-enforcement-domain/` (SKILL.md and 5 references) | Property maintenance, zoning and nuisance enforcement, rental inspection, vacant property, vehicle abatement | SKILL.md 41 lines | Phase 9 | Port | Description 1,016 characters, close to the 1,024 limit |
| Professional licensing domain skill | `existing-skills/professional-licensing-domain/` (SKILL.md and 5 references) | Licensing of individual practitioners | SKILL.md 47 lines | Phase 9 | Port | Description 995 characters |
| Environmental Health domain skill, packaged | `existing-skills/Environmental health domain-v1/skills/environmental-health-domain/` (SKILL.md and 6 references) | Environmental Health regulatory domain | SKILL.md 61 lines | R3 | Port. This copy is the source | The 6 references are byte-identical to the ECHO-CX copy. Its SKILL.md is newer and shorter, and its description (837 characters) fits the limit where the ECHO-CX one (1,075) does not. Packaged as a plugin; the wrapper is not used |
| Tyler Word template | `reference/Tyler_Template.dotx` (supplied 2026-12-02) | The Tyler Word template for A&D documents (D25, D30) | 402 KB; 38 styles: Title, Subtitle, Heading 1 to 7, Body Copy, Cover Text, Intense Quote, List Paragraph, header and footer; only the default table style | Phase 9 | Ported unchanged to `plugin/epl-delivery/templates/word/tyler-template.dotx` | The body holds sample text from another document (a Tyler Connect naming style guide), so a generated document clears the body and keeps the styles, headers and images. The file's properties name its last editor, so a generated document sets its own author. python-docx opens it once the template content type is swapped for the document one (probe on 2026-12-02) |
| Fence example workbook | `poc/Fence Example - EPL-Permitting-Intake-Workbook.xlsx` | The intake workbook the fence POC was built from | 1 permit type, 2 work classes, 4 templates, 2 workflow rows, 4 fees, 1 custom field, 2 pick list values (example rows excluded) | Phase 2 fixture | Port as a test fixture | Sandbox example data, not client data |

## Other sources

| Asset | Path | Purpose | Target | Disposition | Notes |
| --- | --- | --- | --- | --- | --- |
| EnerGov MCP server | `Echo - MCP Server/` | TypeScript stdio server, 17 tools, 3 vitest files | Phase 6 end-to-end runs | Reference | All tools work on permit records (search, get, create, update, workflow step and action, fees, invoices, attachments, contacts). None configures permit types, custom fields, workflow templates or fee templates. `energov_request` allows GET, POST, PUT and DELETE on several paths. Any Phase 6 wrap must drop it and the write fallbacks. Corrects O7 |
| A&D record service | `Implementation20/record-service/` | TypeScript MCP server: 37 tools, per-agent write rights, append-only facts, page versions, gate approvals, validators, audit trail, tests | Phases 2, 7 and 10 design | Reference only | Built for Foundry (JWT, tenant isolation). Not adopted as the spine (D9) |
| A&D team design | `Implementation20/agents/`, `Implementation20/0*.md` | Eight-agent A&D design. `agents/03-client-evidence.md` defines the legacy profile contract (aggregates only, no raw records). `agents/05-epl-solution-design.md` references `permit-config-guide` | Phases 8 and 9 | Reference only | None |
| A&D Codex plugin | `AssessDefine2026/plugins/epl-assess-define/` | See the AssessDefine2026 section above | Phase 8 | Partly ported (D9) | Rendering and Codex packaging stay behind |
| Module workbooks and surveys | `AssessDefine2026/EPL - * Module *.xlsx`, `AssessDefine2026/[Client] - * Survey.docx` | Tyler module decision workbooks and client surveys (including a legacy data survey) | Phase 8 readiness checklist, Phase 9 | Reference only | Templates, no client data |
| Incode extractor | `Legacy Data Analysis/MiltonGA_DataExtract/extract/` | Incode backup decoded into Postgres, with README and tests | Later `legacy-profile` adapter | Reference only | Third legacy system |
| permit-config-guide outputs | `~/Documents/Claude/permit-config-guide-workspace/` | Outputs of one test run of the original skill (`configuration-guide.md`, `qa-checklist.md`, `validation_script.py`) | Phase 9 `spec-authoring` design | Reference | The original skill is replaced, not ported (D17). These show what it produced |
| Codex intake skill | `~/.codex/skills/epl-permit-config-intake/` | Setup guide DOCX to `setup_rules.json` | None | Retire (D18) | An older copy of the AssessDefine2026 `guide_tools/`, which is canonical |
| Tyler MCP requirements | `~/.claude/plugins/cache/tyler-foundry/foundry/0.1.0/skills/mcp-dev/references/tyler-mcp-requirements.md` | Tyler's rules for MCP servers used from Foundry: Streamable HTTP, TLS 1.3, TID JWT auth, multi-tenancy, naming, OpenTelemetry, `/health`, rate limits | R1 onward (D20) | Reference | Part of the Foundry plugin, version 0.1.0 |
| Foundry API docs | `~/.claude/plugins/cache/tyler-foundry/foundry/0.1.0/api-docs/` | Agents, workflows (13 step types including `suspend` and `database`), teams, knowledge bases, evaluations, MCP server registry | O1, Phase 7, Phase 12 | Reference | Checked 2026-12-01 |
| Municipal discovery plugin | `Process Discovery /plugins/municipal-discovery/skills/municipal-process-discovery/` | April 2026 predecessor of AssessDefine2026 discovery: source log, coverage matrix, process inventory, controlled confidence labels, a validation gate | Phase 8 `epl-discovery` design (D17) | Reference | Folder name has a trailing space |

## Skill catalog corrections

The Status column in `docs/ARCHITECTURE.md` is corrected from this inventory. In short:

- **Supplied by Nick on 2026-12-01:** `epl-project-onboarding` (the plan's `pm-onboarding`) and the land development, business licensing, code enforcement and professional licensing domain skills, plus a newer packaged copy of the Environmental Health domain skill. See "Supplied by Nick".
- **Replaced, not supplied (D17):** `epl-discovery` is rebuilt in Phase 8 from AssessDefine2026 and Process Discovery. `permit-config-guide` is absorbed into `spec-authoring` in Phase 9.
- **Exists and ports:** the Environmental Health domain skill (`environmental-health-domain`), and the read-only consultant tools listed above.
- **Partly covered by existing work:** `epl-discovery` and `document-ingest` (AssessDefine2026 scripts, ported), `readiness-check`, `fit-gap`, `spec-authoring` and `decision-log` (ECHO-CX evidence and deliverable skills, CSProServices intake work, AssessDefine2026 setup-guide rules), `legacy-profile` (CityView extractor), `config-*` skills (CSProServices write patterns and generators), `snapshot-rollback` (changeset snapshots and rollbacks, `db_diff.py`).
- **Nothing exists yet:** `change-planning`, `test-generation`, `state-diff` (queries exist, the skill does not), `e2e-playwright` (interactive only), `defect-triage`, `evidence-pack`.

## Fence permit proof of concept

The fence permit was built in the sandbox by five changesets and checked end to end in the UI: a test permit received $190 in fees, ran its workflow and inspection, and reached Issued. The citizen portal path was not tested.

| Changeset | Route | Writes (from a grep of the write statements; Phase 0 step 5 confirms each statement) |
| --- | --- | --- |
| `fence-1-prerequisites` | Setup API, 7 POSTs | `globalsetup/api/workflow-steps` (1), `custom-field-templates` (1), `workflow-actions` (2), `inspection-types` (1), `fees` (2) |
| `fence-2-custom-fields` | SQL | DDL `ALTER TABLE CUSTOMSAVERPERMITMANAGEMENT` (2). Inserts into `CUSTOMFIELDLAYOUT`, `CUSTOMFIELD`, `CUSTOMFIELDOBJECT`, `CUSTOMFIELDPICKLIST`, `CUSTOMFIELDPICKLISTITEM`. `EXEC USP_OBJECTCACHESTAGING_INSERT_BULK` |
| `fence-3-fee-template` | SQL | Inserts into `CAFEETEMPLATE`, `CACONDITIONGROUP`, `CAFEETEMPLATEFEE`. `EXEC USP_OBJECTCACHESTAGING_INSERT_BULK` |
| `fence-4-workflow` | SQL from `spec.json` through `tools/build_workflow.py` | Inserts into `WFTEMPLATE`, `WFTEMPLATESTEP`, `WFTEMPLATESTEPACTION`. `EXEC USP_OBJECTCACHESTAGING_INSERT_BULK` |
| `fence-5-case-type` | SQL | Inserts into `PMPERMITTYPE`, `PMPERMITWORKCLASS`, `PMPERMITTYPEWORKCLASS`, `PMCONTACTTYPEREF`. `EXEC SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE`, `EXEC USP_OBJECTCACHESTAGING_INSERT_BULK` |

Each SQL changeset also has `snapshot.sql`, `rollback.sql`, `verify.sql` and a `manifest.md` whose "Outcome" section is the proof of concept log. Supporting evidence is in `spikes/2026-11-03-fence-decode/`.

Missing: the fence example workbook named in the fence `spec.md`. Only its Office lock file (`templates/~$Fence Example - EPL-Permitting-Intake-Workbook.xlsx`) exists, and the workbook is not on this machine. The synthetic fixture in `evals/projects/sample/` is the fallback for Phase 2.

## Doc conflicts

Found while comparing the sources with `docs/ARCHITECTURE.md`. Phase 0 step 7 adds what the hook, plugin and Agent SDK pages show.

1. **In-bounds is wider than tables.** The fence SQL runs stored procedures and DDL, and the prerequisites went through setup API endpoints. The in-bounds list and the catalog manifest cover tables, procedures, DDL and endpoints (D21).
2. **Setup API writes ran from a browser.** `send.js` ran through Playwright in a signed-in session, so hooks on `epl-config` tools would not see the write. O11 resolves the path.
3. **Database names are not evidence.** The sandbox database is named `energov_prod`. A "contains prod" check is useless, so the registry checks a fingerprint.
4. **Layer 1 changed.** The original plan's strongest guardrail was a read-only database login. D13 replaces it with one read and write SQL user per environment, so read-only behavior lives in the lexer, the rolled-back read and the hooks.
5. **The query library is multi-statement.** The shipped queries declare variables and return several result sets. Ad hoc `query` keeps the one-SELECT rule. `run_named_query` runs hash-pinned files that may hold several statements but still pass the lexer.
6. **O7 was wrong.** The EnerGov MCP server has 17 permit-record tools and none for configuration.
7. **Skills reach outside their folders.** ECHO-CX skills read `knowledge/` and `output/` outside the skill. Ported skills read the shared pack through `${CLAUDE_PLUGIN_ROOT}` (D12).
8. **Hooks fail open by default.** A hook that exits with a code other than 2, cannot start or times out lets the call through. Database and write hooks set `onFailure: "block"`, and the manifest sets a minimum Claude Code version (docs/en/hooks, checked 2026-11-30).
9. **`setting_sources=[]` is not full isolation.** It does not turn off auto memory, managed policy settings or `~/.claude.json`. The docs do not say whether plugins passed by path still load under it, so Phase 7 tests it (docs/en/agent-sdk/claude-code-features).
10. **Hooks may not fire at `max_turns`.** Confirmed by the docs. The plan already treats Gate 3 and the validator as the real test of done (docs/en/agent-sdk/hooks).
11. **WebSearch is not available on Bedrock.** Skills cannot rely on it; discovery uses the ported crawler. Model versions are pinned for consultants (docs/en/amazon-bedrock).
12. **Plugin `userConfig` can hold secrets.** Values marked `sensitive` go to the operating system's secure store and reach MCP servers without passing through Bash. Recorded as O16 for R1 (docs/en/plugins-reference).
13. **Custom field values span nine tables.** The knowledge pack describes one value table with 318 columns. The sandbox has `CUSTOMSAVERPERMITMANAGEMENT` with 419 columns plus tables 2 to 7, MS and WS. Which table the application uses for a new field is a Phase 4 question (docs/epl-schema-notes.md).
14. **EPL settings tables hold credentials.** `SETTINGS` stores password-type settings as plain values. The read path denies the settings tables, and the fingerprint reads one named setting through fixed code.

## Hygiene findings

None of these are fixed by this repo. They are recorded so nothing is copied forward.

1. CSProServices' first commit pushed 109 files from the client build to its private GitHub remote. This repo starts fresh with no history (D10). Nick decided on 2026-11-30 not to purge the remote, because it is private.
2. CSProServices tracks the sandbox SQL and web hostnames (about 88 files), the sandbox SQL login name (about 35 files), a real user id in `spec.json` files, and sandbox UI screenshots in spikes. Ported files are scrubbed, and the Phase 1 hygiene test checks for these patterns.
3. Resolved, false positive: line 24 of ECHO-CX `.env.sqlcmd.sample` and `connections/.env.client.sample` is `export SQLCMDPASSWORD="$SQLCMD_PASSWORD"`, a reference to the variable above it, not a password. Checked on 2026-11-30 without printing any value.
4. ECHO-CX `.claude/settings.local.json` holds allow entries that look like they contain credentials. It is not copied.
5. ECHO-CX `knowledge/environmental-health/reviews/review-setup.md` line 20 names a real client. Scrub on port.

## Questions for Nick

Status as of 2026-11-30.

1. Resolved: the sandbox SQL user is in `ProServices2027/.env`.
2. Not needed yet: only the Echo sandbox is in use, so no client environment is registered (D16).
3. Resolved: the Bedrock account is Tyler's (D19).
4. Resolved: AI-assisted reads are allowed while the data stays within Tyler's ecosystem (D14).
5. Open: pilot consultants for R2. Nick supplies the list once project teams are set.
6. Resolved: the marketplace lives in Tyler's GitHub organization (D15). Open: the exact org and repo name, by R2.
7. Resolved: the Echo sandbox has Environmental Health configured and serves as the R3 EH environment (D16).
8. Resolved: the skills arrived on 2026-12-01 (see "Supplied by Nick").
9. Resolved: the fence example workbook arrived on 2026-12-01.
10. Resolved: the ECHO-CX `.env` sample finding was a false positive (Hygiene finding 3).
11. Resolved: no purge of the CSProServices remote (Hygiene finding 1).
12. Open: the CityView connection in its own `.env.cityview` file (not `.env`, which uses the same variable names), for R3.
13. Resolved: Nick added a permission rule on 2026-12-01 that lets only `check` and `query --file` on the proving-queries folder run outside the network sandbox. Later phases need it widened, for example to the `epl-read` server once R1 builds it.
14. Resolved: Nick signed in to the sandbox UI on 2026-12-01 (Microsoft sign-in through the Echo Okta preview). Credentials were entered by Nick, not by the build session.
15. Open, for the Tyler AI team: does Foundry expose an endpoint in Anthropic Messages or Bedrock format that Claude Code can use as its gateway (O17)?
16. Resolved: Nick replaced `AI_FOUNDRY_API_KEY` on 2026-12-01. The key authenticates without a tenant header and resolves to the `foundry` tenant (Tyler Technologies), with 14 Bedrock, 4 Google and 8 Azure models. `FOUNDRY_TENANT=dev` in `.env` is not needed and does not match the tenant.
17. Open, by Phase 9: the Tyler Word template for A&D documents. `Claude-Code/templates` is empty; ECHO-CX holds `Tyler Word Template SHORT.docx`. Nick confirms which file is current.
18. Open, before any distribution outside this team: the plugin's license. `claude plugin validate` asks for one; Tyler decides which.
