# Design: client profile and `epl-discovery` (Phase 8)

Status: draft for Nick's review (D17). Nothing in this design is built until Nick approves it.

## 1. Purpose

Phase 8 builds the Intake stage of the onboarding track (D22): from a signed contract and the client's public sources to a client profile that a project manager can approve at Gate 1. `epl-discovery` is its main producer. It replaces the original skill of that name with Nick's later discovery work: the AssessDefine2026 `epl-assess-define` scripts (ported, D9), the Process Discovery `municipal-process-discovery` method (reference) and the ECHO-CX source tags.

Phase 8 covers four skills that share one profile model: `epl-project-onboarding` (ported), `epl-discovery` (rebuilt), `document-ingest` (built on the ported ingest script) and `readiness-check` (new). `legacy-profile` follows in Phase 8b, after R1. A&D documentation is Phase 9.

## 2. The onboarding flow

```
Contract, SOW, RFP ──> epl-project-onboarding ──> jurisdiction + scope items, PM drafts (Project Summary,
                                                  Implementation Plan, Welcome Email)
                              │
         PM confirms the jurisdiction item (official domains) and the scope items
                              │
Official public sources ──> epl-discovery ──> source ledger, coverage rows, process inventory, findings,
                                               open questions
Client files ────────────> document-ingest ──> source ledger, findings, open questions
                              │
                       readiness-check ──> readiness report by module and owner
                              │
                     Gate 1: PM approves (epl gate approve --gate 1)
                              │
                     Phase 9: Assess & Define reads the confirmed profile
```

## 3. The client profile

### 3.1 Where it lives

The profile is a second collection in the client record, next to the spec, with the same mechanics: a draft of one JSON file per item, an event log, confirmation by the owner, and a frozen, hashed version. The spec store gains a `collection` (spec or profile); the code from Phase 2 is reused, not copied. Gate 1 freezes the profile as profile version 1.

```
clients/<id>/record/profile/draft/<item-id>.json
clients/<id>/record/profile/versions/<n>/...
clients/<id>/record/sources/ledger.json            one row per source, never edited after capture
clients/<id>/record/sources/snapshots/<SRC-nnn>.*   raw page or file, plus extracted text
clients/<id>/inbox/                                 files the client sends (gitignored with clients/)
```

### 3.2 Profile kinds

| Kind | One item per | Main attributes | Written by | Owner |
| --- | --- | --- | --- | --- |
| `jurisdiction` | client | name, state, jurisdiction type, base URL, official domains, known departments | onboarding | tyler (PM) |
| `scope_item` | module or scope line in the contract | module, in or out of scope, quantity or limit, contract reference | onboarding | tyler (PM) |
| `coverage` | EPL module or shared domain | status (`found`, `not found`, `not applicable`, `needs manual follow-up`), website, code, fees and forms checked | discovery | tyler |
| `process` | business process | process id, EPL module, family, name, department, purpose, scope status | discovery | client |
| `finding` | fact about a process | process, topic (the 12 AssessDefine2026 collections from case types to integrations), name, details | discovery, ingest | client |
| `open_question` | question the sources cannot answer | question, rationale, owner, priority, the item it blocks | all four | client or tyler |
| `readiness_input` | required input per module | input, module, owner, status (`provided`, `missing`, `deferred`), what satisfies it | readiness-check | tyler or client |
| `legacy_profile` | legacy record type (Phase 8b) | record type, volumes, data quality findings | legacy-profile | client |

Every profile item keeps the Phase 2 fields: id, status, source, confidence, owner, process, depends_on, version and confirmation. Ids are deterministic (built from the process id, topic and a slug of the name), so two runs over the same sources produce the same item set.

### 3.3 Evidence

Each profile item carries an **evidence state**, the five used by AssessDefine2026 and Process Discovery: `Confirmed`, `Inferred`, `Not Explicitly Stated`, `Conflicting Sources`, `Needs Client Validation`. The rules carry over:

- `Confirmed` needs at least one official or client-provided source. A contextual (third-party) source can support but never confirm.
- `Inferred` needs a rationale. `Conflicting Sources` needs at least two source references and records both values.
- Unpublished routing, exceptions, fees, deadlines or ownership are never `Confirmed`; each one gets an `open_question`.

The item's `confidence` follows from the evidence state: `Confirmed` is high, `Inferred` medium, the other three low.

The evidence state is not the item's `status`. Evidence says what the sources show. Status `confirmed` means the owner signed off, which only a person does. Every item taken from a website is stored as `proposed` (Phase 2 store rule).

Each item's `source.reference` names ledger entries and a narrow locator, for example `SRC-012 §4.2` or `SRC-003 p.7`. The ledger records title, URI or file name, class (`official`, `client_provided`, `contextual`, `tyler_contract`), retrieval date, sha256 and the snapshot path, as AssessDefine2026 does. ECHO-CX tags map onto it: `[WEB]` is official or contextual, `[DOC]` is client-provided, `[NOTE]` is a person source, `[INFERRED]` is the `Inferred` state.

## 4. `epl-discovery`

### 4.1 Run sequence

1. **Read the confirmed jurisdiction item.** Discovery refuses to start until the PM has confirmed it, because its official domains bound the crawl.
2. **Crawl** with the ported AssessDefine2026 crawler, exposed as an MCP tool: official domains only, robots.txt obeyed, GET only, page and depth caps (default 40 pages, depth 2; maximum 200 and 5), no authenticated portals, a snapshot and sha256 per page. Contextual URLs are fetched only when listed by name and are marked `contextual`.
3. **Inventory gate.** One `coverage` item per EPL module (7) and shared domain (16) from the ported module catalog, each with a status and the four searched flags. No detailed work starts until every row has a status.
4. **Process inventory.** One `process` item per independent workflow the sources show. A department, fee, form or landing page is not a process unless the sources show its own workflow (Process Discovery taxonomy rules).
5. **Detailed pass** for the processes in scope only (from the confirmed scope items): `finding` items by topic, each with an evidence state, source references and the narrowest locator.
6. **Open questions** for every material unpublished handoff, exception, owner, formula, deadline or decision.
7. **Validate** with the ported AssessDefine2026 checks, adapted to profile items: coverage complete, process ids unique, evidence rules above, every source reference resolves in the ledger. Findings use the Phase 2 format (item, field, check, message, fix).

### 4.2 What runs where

| Piece | Form | Source |
| --- | --- | --- |
| Crawler, ingest, ledger, snapshots | Code in the plugin, exposed as tools of a new `intake` MCP server | AssessDefine2026 `crawler.py`, `ingest.py`, `io_utils.py` (ported) |
| Module catalog, research playbook, data contracts | Skill references | AssessDefine2026 `module_catalog.json`, `research_playbook.md`, `data_contracts.md` (ported, adapted) |
| Profile validation | Code, in `validate_spec`'s profile counterpart | AssessDefine2026 `validation.py` rules (ported, adapted) |
| Reading sources, judging evidence, writing items | The agent, following the skill | Process Discovery playbook and taxonomy (reference) |
| Profile item writes | `spec-store` profile tools (`tyl_epl_profile_item_create` and so on) | Phase 2 store |

The crawler runs inside an MCP server rather than from Bash: the network sandbox blocks Bash, and the tool boundary is where the domain allowlist is enforced (D20 rule 2).

### 4.3 Not carried over

Word, Excel and PowerPoint rendering (Phase 9 A&D documentation and Phase 10 views), the Codex packaging, AssessDefine2026's own approve and render states (replaced by profile confirmation and Gate 1), and the setup-guide tools (D18).

## 5. The other three Intake skills

- **`epl-project-onboarding`**: ported under its name. Beyond its three PM drafts (Markdown under `clients/<id>/out/`), it writes the `jurisdiction` and `scope_item` items, citing contract sections. Its source order (contract, SOW, functional requirements, RFP, other) and its rule to keep both sides of a conflict stay as written.
- **`document-ingest`**: reads files from `clients/<id>/inbox/` with the ported ingest script (DOCX, XLSX, PDF, MD, TXT), adds them to the ledger as `client_provided`, and writes `finding` and `open_question` items under the same evidence rules.
- **`readiness-check`**: a script, not judgment. The checklist is data, one file per module (`readiness/<module>.yaml`), seeded from the readiness inputs table in `docs/ARCHITECTURE.md`, the ECHO-CX discovery workbook sections and the AssessDefine2026 module workbooks and surveys. Each input names its owner and what satisfies it (a confirmed item of a given kind or topic, or a client file of a given type). The report lists each missing input by module and owner, and the score moves when an input is added.

## 6. Gate 1

`epl gate approve --gate 1 --by <name>`, a person in an interactive terminal (the Phase 2 approval pattern), records who approved, when, and at which profile version. It is refused unless every `jurisdiction` and `scope_item` item is confirmed, and every required readiness input is `provided` or `deferred` with an owner and a reason. `epl gate status` shows the gates for a client record.

## 7. Guardrails for Intake

- No EPL access of any kind (`docs/ARCHITECTURE.md`, Agents). The Intake agent's tools are the `spec-store` profile tools, the `intake` MCP tools and file reads. It has no Bash.
- The crawl stays inside the confirmed official domains, uses GET only, obeys robots.txt and the caps, and never signs in.
- Client files are read only from `clients/<id>/inbox/`. Snapshots and extracted text stay under `clients/`, which is gitignored.
- Public pages can name residents (for example in agendas or permit lists). Findings record configuration facts, not personal details, and the skill says so.

## 8. Tests and evals

- **Fixture jurisdiction: Lake County, FL** (public sources only, confirmed by Nick). Its pages are captured once into `tests/fixtures/lake-county/pages/`. The crawler has a replay mode that reads that folder instead of the network, so tests are offline and repeatable.
- **Phase 8 Done-when lines become tests:**
  - every profile item has a source reference and a confidence;
  - every web item is proposed;
  - the readiness report lists missing inputs by module and owner, and the score changes when an input is added;
  - two runs on the fixture produce the same item set;
  - Gate 1 records the approval.
- **The AssessDefine2026 Lake County model** (two processes, `building-residential` and `business-tax-receipt`) is the expected result for the discovery evals.
- **Every skill gets three eval scenarios** in the format both `claude plugin eval` and Foundry evaluations support (D20), with a baseline recorded before the skill body is written.

## 9. Decisions for Nick

1. **Evidence labels.** Use the five evidence states, with confidence derived from them (recommended). The alternative is Process Discovery's three confidence labels (`Confirmed`, `Likely`, `Limited Evidence`), which lose the conflict and client-validation states.
2. **Process taxonomy.** Use the AssessDefine2026 EPL modules and shared domains as the coverage gate, with Process Discovery's municipal families kept as a `family` attribute for client-facing roll-ups (recommended). The alternative is the families as the gate, which do not map to configuration.
3. **Gate 1 rule.** Require no numeric readiness score. Every required input is either provided or deferred with an owner and a reason (recommended). A score threshold is easy to game and hides which inputs are missing.
4. **PM document format in Phase 8.** Markdown drafts now; Word in the Tyler template arrives with the A&D documentation in Phase 9, once the template is confirmed (open question 17) (recommended).
5. **Crawl bound.** The PM must confirm the jurisdiction item, and with it the official domains, before any crawl (recommended). This puts a person in front of every new site the agent reaches.

## 10. Assumptions and open items

- The `intake` MCP server follows the Tyler MCP requirements like `spec-store` (D20).
- The crawler needs outbound HTTPS to each client's official domains from wherever the MCP server runs. On a consultant's machine that is direct; in Foundry it is part of the hosting question (O1).
- The readiness checklists for modules other than Permit start thin and grow with the domain skills in Phase 9.
- Capturing the Lake County pages for the fixture needs a one-time crawl of its public site.
