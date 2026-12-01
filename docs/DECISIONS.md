# Decisions

Build on the default in each row. A row marked Open may flip, so keep the affected code behind the interface named in the last column.

## Decided

| ID | Decision | Choice |
| --- | --- | --- |
| D1 | Scope | Full framework, all four agents, built in the phase order of `PLAN.md`, with the read-only release (D8) first |
| D2 | Packaging | One versioned Claude Code plugin, `epl-delivery`, holding skills, agent definitions, hooks and MCP servers |
| D3 | Language | Python for tools, hooks and the orchestrator |
| D4 | EPL access | The sandbox is the build environment, reached only through `epl-read` and `epl-config`. From R2, consultant tools may read registered client Test and Implementation environments once the R2 gate lines in `PLAN.md` are met. Reviewed catalog scripts may run in any registered environment. Draft scripts run in the sandbox only |
| D5 | Write path | Configuration APIs and MCP tools first where they exist, reviewed catalog SQL scripts second, agent-composed SQL never |
| D6 | Validation independence | The Validation agent tests from the approved spec, through `epl-read` only, with no access to the change log. The role hook denies it every write tool |
| D7 | Stage hand-offs | A fixed sequence run by code with human gates. No agent decides what stage runs next |
| D8 | Release order | A staged read-only release ships before the spine and the write path. R1 (guardrails, sandbox only), R2 (Permitting consultant tools, 0.1.0), R3 (Environmental Health and legacy profile, 0.2.0). Each has its own checkpoint |
| D9 | Consolidation sources | Code is ported from CSProServices, ECHO-CX and MiltonGA_DataExtract, and from AssessDefine2026 for its ingest, crawl and validate Python scripts only (Nick, 2026-11-30). The rest of AssessDefine2026, Implementation20 and Legacy Data Analysis are reference only: designs, checklists, workbooks and surveys, no code. See `docs/source-inventory.md` |
| D10 | Repo history and client data | A fresh repo with no history from the source repos. Every ported file gets a row in `docs/provenance.md` with its source repo, path, commit, an "uncommitted working tree" flag and its sha256. Client data lives only under gitignored `clients/`. Source repos are never modified. The repo is `github.com/nickthomason-tyler/ProService2027`, private, created by Nick on 2026-12-01 |
| D11 | What is ported from `epl_sql.py` | The read-only lexer and the sha256 hash pinning, with their tests. The transport (subprocess and parser) is not assumed; see O14 |
| D12 | Knowledge pack layout | The Permitting and Environmental Health packs live under the plugin's `knowledge/` and stay nested. This is a recorded exception to the one-level-deep reference rule, because several skills share the packs |
| D13 | SQL users | One SQL user per environment, read and write, supplied by Nick in that environment's gitignored `.env`. There is no separate read-only user. Read-only behavior is enforced in software: the lexer, reads inside a rolled-back transaction, and hooks. Per-consultant SQL users are optional, and attribution comes from the audit log |
| D14 | Client data boundary | AI-assisted reads of client Test and Implementation environments are allowed as long as the data stays within Tyler's ecosystem (Nick, 2026-11-30). No tool sends client data to a service outside it. D19 meets this constraint |
| D15 | Plugin distribution | A private plugin marketplace repo in Tyler's GitHub organization (Nick, 2026-11-30). The exact org and repo name are set in R2. Until the repo exists, consultants install with `--plugin-dir` |
| D16 | Current environments | Only the Echo sandbox in `ProServices2027/.env` is in use. It also has Environmental Health configured, so R3 uses it as the EH environment (Nick, 2026-11-30). No client environment is registered until one exists |
| D17 | Replaced skills | `epl-discovery` and `permit-config-guide` are not ported from their original versions (Nick, 2026-11-30). `epl-discovery` is rebuilt in Phase 8 from Nick's later discovery work: the AssessDefine2026 `epl-assess-define` scripts (ported, D9), the Process Discovery `municipal-process-discovery` design (reference) and the ECHO-CX source tags. `permit-config-guide` is not built as a separate skill. `spec-authoring` absorbs it in Phase 9, designed from CSProServices `permit-intake`, the intake workbook, the client build decision log pattern and the setup-guide rules. Each gets a short design in `docs/design/` that Nick reviews before it is built |
| D18 | Setup-guide rules | Port the rules, not the extraction tools (Nick, 2026-11-30). In Phase 9 the 22 machine-checkable rules in the AssessDefine2026 guide bundle (9 dependency rules, 13 validation citations) are rewritten as `validate_spec` checks keyed to spec object kinds, each keeping its guide citation. Each check starts as `draft` and reports a warning. It becomes a blocking failure only once it is `reviewed` and, where it can be, proven against the sandbox. The per-guide guidance (overview, setup order, prerequisites, action constraints) is ported as reference for `spec-authoring` and `change-planning`. The full extracted guide text is not shipped. The extraction tools stay in AssessDefine2026, whose copy is canonical over the Codex copy, and are ported only when the guides need a refresh, such as new guides for an EPL release |
| D19 | Model provider | Claude through AWS Bedrock in Tyler's AWS account (`CLAUDE_CODE_USE_BEDROCK=1`), confirmed by Nick on 2026-12-01. This satisfies D14. Direct Anthropic API use is not allowed for client data. The Bedrock setting moves from Phase 7 into R2, and consultants run pinned model versions |
| D20 | Foundry target | Foundry-ready, plugin first (Nick, 2026-12-01). Build and pilot through the Claude Code plugin (R1, R2). From R1, three rules hold so nothing is rebuilt if Foundry becomes the runtime: (1) every MCP server serves Streamable HTTP at `/mcp` as well as stdio, and follows the Tyler MCP requirements for tool naming (50 characters or fewer, Tyler namespace, side effects stated), logging (`tyler_tenant_id`, `tyler_user_id`, `correlation_id`, `session_id`), `x-correlation-id` and `/health`; (2) no guardrail lives only in a Claude Code hook: every hook check has a twin inside the server it protects, and hooks are a second layer; (3) eval scenarios are written so they can also run as Foundry evaluations across Claude, GPT and Gemini. Agents, skills, knowledge packs, workflows with approval gates and evaluations map to Foundry primitives; the tool and safety layer becomes hosted MCP services. Hosting is O1 |

## Open, with the default to build on

O12 (plugin distribution) was decided on 2026-11-30 and is now D15. O15 (model provider) was decided on 2026-12-01 and is now D19.

| ID | Decision | Default | Owner | Keep behind |
| --- | --- | --- | --- | --- |
| O1 | Runtime host and MCP hosting: when consultant tools and stage agents move to Foundry (D20), where do the MCP servers run, how do they reach EPL databases (sandbox, client Test and Implementation), how is Tyler Identity (TID) auth issued, and where are the database secrets held? | The Claude Code plugin and Agent SDK on Bedrock until the Tyler AI team answers. Never register an EPL database as a Foundry workflow `database` connection: that step runs SQL directly and would bypass `epl-read` and `epl-config` | Tyler AI team | The orchestrator package. Skills stay folders, tools stay MCP servers, guardrails stay checks at the tool boundary |
| O2 | Spec storage | File-backed store, one directory per client, one JSON file per item, append-only version log | Nick | The `SpecStore` interface |
| O3 | In-bounds objects for writes: tables, stored procedures, DDL statements and setup API endpoints | Empty until Nick approves the list you propose in Phase 0 | Development | `config/in_bounds_objects.yaml` |
| O4 | Who reviews catalog scripts | Nick routes each review packet to Development | Development | The `status` field in the catalog manifest |
| O5 | Gate owners | Gate 1 project manager, Gate 2 consultant and client, Gate 3 consultant | Nick | Gate config in the orchestrator |
| O6 | Fix loop cap | 3 attempts per spec item, as a config value to tune in the pilot | Nick | Orchestrator config |
| O7 | Existing EnerGov MCP server (`Echo - MCP Server`, TypeScript, 17 tools) | Not used by `epl-config`: every tool works on permit records and none configures permit types, custom fields, workflow templates or fees. Phase 6 may wrap its read and permit-lifecycle tools for end-to-end runs, with `energov_request` and every PUT and DELETE fallback removed | Nick | The Validation end-to-end tool layer |
| O8 | Client collection front door | SharePoint lists, not built until confirmed | Nick | Phase 13 |
| O9 | Pilot record types | Fence permit, then residential building permit. Stage 3 client not chosen | Nick | Fixtures and Phase 11 |
| O10 | Models | Configurable per agent. Record the model with every eval result | Nick | Orchestrator config |
| O11 | Setup API write path | Direct HTTP inside an `epl-config` tool, using the two-layer auth in ECHO-CX `energov_api.py`. The browser path (`send.js` through Playwright) is used only if direct auth fails, and then only from inside an `epl-config` tool so hooks see it | Nick | The `epl-config` tool layer |
| O13 | Environments | Sandbox, Test and Implementation only. Production is never registered, read or written | Nick | The environment registry |
| O14 | SQL transport | Decided by an R1 spike: the sqlcmd subprocess from CSProServices, or a Python driver. The choice must serve both `epl-read` (rolled-back reads, safe parsing) and Phase 4 (one transaction across snapshot, execute, snapshot, compare, commit or roll back) | Nick | The connection layer under `epl-read` and `epl-config` |
| O16 | Credential storage for consultant installs | Keep `.env` files (D13) for the build. In R1, evaluate plugin `userConfig` values marked `sensitive` for consultant installs: they are stored in the operating system's secure credential store, substituted into MCP server `env`, and never exported to Bash. That is stronger isolation than a file on disk | Nick | The registry and connection layer |
| O17 | Tyler Foundry as the model gateway for Claude Code (Nick's preference, 2026-12-01) | Not available as documented. Foundry's references describe API keys for calling Foundry agents and MCP servers as tools that Foundry agents use; they describe no endpoint in Anthropic Messages or Bedrock format that Claude Code could point at. Claude Code therefore stays on direct Bedrock (D19). If the Tyler AI team confirms such an endpoint, switching is configuration only (`ANTHROPIC_BASE_URL` or `ANTHROPIC_BEDROCK_BASE_URL` plus a gateway credential), and the gateway adds central credentials, usage tracking, cost controls and audit logging. Even through a gateway, Claude Code runs only Claude models: Anthropic does not support routing it to GPT or Gemini. Checked on 2026-12-01 against the instance in `AI_FOUNDRY_API_URL`: no MCP endpoint answered at `/mcp`, `/api/mcp`, `/api/mcp/stream` or `/mcp/sse`, and the Foundry API docs describe MCP only as a registry of servers that Foundry agents use, plus a REST call that runs a registered server's tool. Models are reached through Foundry agents (`/api/agents/{id}/generate` and `/stream`). The API key in `.env` was rejected (401) on every authenticated endpoint; the Foundry plugin's own connection authenticates | Tyler AI team | Runtime configuration. No code depends on the provider |

## Needs a human every time

- Approving the in-bounds object list, or adding an object to it.
- Changing a catalog script from `draft` to `reviewed`.
- Approving a gate.
- Registering an environment, changing an environment's `kind`, or changing its fingerprint.
- Confirming that an environment's SQL user is scoped to its database with no production grants, before it is registered.
- Anything that would touch an environment missing from `config/environments.yaml`.

## Out of scope

Production environments, deployment into Foundry, publishing to Confluence or SharePoint, data conversion, real client data in the repo, and the scorecard and dashboard (they stay in CSProServices).
