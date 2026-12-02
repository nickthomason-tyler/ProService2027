# Design: `spec-authoring`, `fit-gap` and `decision-log` (Phase 9)

Status: draft for Nick's review (D17). Nothing in this design is built yet. Section 10 lists the decisions, each with a recommendation.

## 1. Purpose

Phase 9 builds the Assess & Define stage, the end point of the onboarding track (D22). It turns the client profile frozen at Gate 1 into a draft configuration spec and the A&D documentation, ready for the client workshops and Gate 2.

- `spec-authoring` writes schema-valid spec items. It replaces the Excel intake workbook and absorbs `permit-config-guide` (D17).
- `fit-gap` records, for each item, whether what the client needs is already there, needs changing, or is new.
- `decision-log` holds every open question and decision for the workshops, with the items each one blocks.
- `process-mapping` and the four domain skills feed them. The A&D documentation is generated from the same items.

The spec model built in Phase 2 covers Permitting only (ten object kinds, D24). This design keeps that scope for the spec. The other modules get A&D documentation only in Phase 9 (decision 7).

## 2. The A&D flow

1. **Read the frozen profile** (profile version 1 from Gate 1): processes, findings by topic, open questions, legacy profiles, the ledger.
2. **Map each in-scope process** (`process-mapping`): As-Is from the findings and the legacy profile; To-Be as a proposal for the workshop.
3. **Check what exists** (`fit-gap`): the bound environment through `epl-read` for reuse candidates, and the baseline records exported from the clean reference sandbox (D33).
4. **Draft the spec** (`spec-authoring`): one item per object, each tied to the findings it came from, with its fit-gap status.
5. **Log every open point** (`decision-log`): gaps, conflicts, values the sources do not give, and each departure from the baseline.
6. **Check** with `validate_spec`, including the setup-guide rules (section 6).
7. **Generate the A&D documentation** in the Tyler Word template (section 8).
8. **Workshops**: the client confirms items and answers decisions; people record both through the `epl` command line. Gate 2 approves the spec version.

## 3. What a spec item carries

Today an item has one free-text `source`. A&D needs the same traceability the profile has. Every spec item gains:

| Field | Meaning |
| --- | --- |
| `evidence` | The five evidence states and `SRC-nnn` ledger refs, as on profile items; confidence follows from the state |
| `derived_from` | The profile items it came from (findings, processes, legacy profiles). A check confirms each one exists in the frozen profile |
| `fit_gap` | Section 5 |
| `notes` | Free text for the consultant, never shown as a fact |

- `source.type` gains `epl`, for a value read from an environment through `epl-read`.
- `process` becomes a checked reference to a profile `process_id`, so every item belongs to a known business process.

**Values the sources do not give.** The model requires some fields, such as a fee's rate and effective date. A&D may set such a field to `TBD` only while a decision blocks the item. `validate_spec` reports each `TBD`, and Gate 2 refuses a spec that still holds one (decision 3). A&D never fills an amount, a GL account or a date from memory or from similar jurisdictions, a rule kept from CSProServices `permit-intake`.

## 4. Decisions

A new spec kind, `decision`, holds the decision log (decision 1):

| Field | Meaning |
| --- | --- |
| `question` | In plain terms, with the codes and counts involved |
| `kind` | `gap`, `conflict`, `missing_value`, `departure` or `design_choice` |
| `owner` | `client`, `tyler` or `joint`, with the department when known |
| `blocks` | The spec items that cannot be confirmed until it is answered |
| `raised_from` | The profile open questions or findings behind it |
| `proposed` | The answer A&D proposes or assumes, marked as a proposal |
| `answer`, `status` | `open`, `answered` or `deferred`; only a person answers or defers, in the `epl` command line |

- Gate 2 requires every decision answered or deferred by a person, mirroring Gate 1.
- The profile stays frozen. A&D carries the profile's open questions into decisions and never edits the profile.
- This matches the pattern in the CSProServices client build notes: a numbered decision per departure, assumption and open question, grouped by owner, each with what is proposed.

## 5. Fit-gap

Each item carries a `fit_gap` block, in the ECHO-CX terms (decision 2):

| Status | Meaning |
| --- | --- |
| `have` | It exists and matches: reuse it (`*_existing` set) |
| `gap` | It exists but needs a change |
| `need` | It does not exist: create it, from scratch or by copying the closest existing object |
| `tbd` | The sources cannot say yet; a decision blocks it |

With `baseline_ref`, `baseline_value`, `client_value` and `reason` for every departure from the baseline.

- **The baseline is a clean EPL sandbox** (D33), registered with `--purpose baseline` so it never takes draft scripts or writes. Its configuration is exported once through `epl-read` into baseline records in spec format, stamped with its EnerGov build. `fit-gap` compares each item with those records, and with the client's bound environment for reuse candidates. A new EPL release means a new export.
- **Reuse comes first**, as in `permit-intake`: an existing object of the same name and meaning is reused; otherwise the closest one is copied.

## 6. Setup-guide rules as checks (D18)

The 22 machine-checkable rules from the AssessDefine2026 guide bundle become `validate_spec` checks keyed to spec kinds. Each keeps its guide citation, which today names the guide file and year, not a page.

- A finding gains `severity` (`error` or `warning`) and `rule` (the rule id and citation).
- Each rule has a status: `draft` warns, `reviewed` fails. The statuses live in a reviewed rules file in the plugin, like the in-bounds list. Changing a rule to `reviewed` needs a person (decision 4).
- `epl spec approve` ignores warnings and refuses on errors.

How the 22 rules land:

| Group | Rules | What happens |
| --- | --- | --- |
| Already enforced by the schema or an existing check | 7 (template name, workflow link, steps, actions under steps, every step has an action, inspection and review sub-records) | Keep the check and add its citation |
| Checkable now | 7 (a permit type has a work class, workflows and fees come after work classes, a fee template has a fee, a layout has a field, fields on one tab) | New draft checks |
| Conflict with the model | 3 (every work class must link a fee template and a layout) | Draft warnings; a work class with no fees says so in `notes` (decision 5) |
| Need a model change | 5 (default and online status, adjustable fee tiers, inspection status sets, custom field workflow alignment) | Default and online status are added in Phase 9, because PT-3 proves the columns; the rest wait (section 7) |

The per-guide guidance (setup order, prerequisites, constraints) is ported as a reference for `spec-authoring`, without the full guide text (D18). The rule logic comes from the Atlas intake app in AssessDefine2026. It is not in `docs/source-inventory.md` yet, so it gets an inventory row as a reference source.

## 7. Model gaps

The workbook and the guides capture things the Phase 2 model cannot hold. Phase 9 adds what the fence and one other permit type need; the rest wait for Phase 11 (residential building) and are listed in the spec as Admin UI steps meanwhile (decision 6).

| Gap | Phase 9 | Later |
| --- | --- | --- |
| Notes on every item | Yes | |
| Permit type default and online status | Yes (rules 20, 21) | |
| Required documents per permit type | Yes (the `documents` finding topic has nowhere to go today) | |
| The Label control | Yes | |
| Sub-permit target work class | Yes | |
| "Change an existing object" as an action | Yes, as `fit_gap: gap` on a reused object | |
| Adjustable fee tiers, table columns, inspection status sets | | Phase 11 |

## 8. A&D documentation

Generated from the frozen profile, the draft spec and the decisions, in the Tyler Word template (D30): the body cleared, the styles, headers and images kept, and the author set per document.

1. Discovery report and process inventory.
2. A business process guide per in-scope process, with As-Is and To-Be.
3. The decision log, grouped by owner.
4. The configuration requirements spec, per permit type.

Rules, from the ECHO-CX evidence discipline:
- Drafting creates no new facts; it formats the items. Every statement traces to a profile or spec item and its source.
- Confidence shows in the text: confirmed facts are stated plainly; inferred or unconfirmed ones carry "verify"; values the sources do not give read "TBD"; disagreements read "conflict: a versus b" and become decisions, never resolved silently.
- After generating, the report gives the counts of populated, TBD, verify and conflict statements, and the consultant's worklist.

The Markdown onboarding drafts (D25) move to the same generator.

## 9. Guardrails for A&D

- The A&D agent has `epl-read` and spec drafts only. It never writes the profile, never confirms an item, never answers a decision and never approves a gate.
- Values come from the profile, the ledger or an environment read. Defaults A&D proposes (from the closest existing object or a domain skill) are evidence `Inferred` with the reason, owned by the client to confirm, and never amounts, GL accounts or dates.
- The domain skills cover US practice. For a Canadian or US Virgin Islands client, A&D says that the reference covers US practice and asks the client, and never applies a US state rule.

## 10. Decisions for Nick

| # | Decision | Recommendation | Alternatives |
| --- | --- | --- | --- |
| 1 | Where the decision log lives | A new spec kind, `decision`, that blocks spec items; Gate 2 needs each answered or deferred by a person | A&D writes profile open questions, which breaks the Gate 1 freeze; or a separate file outside the spec |
| 2 | How fit-gap is recorded | A `fit_gap` block on each item, compared with the baseline records exported from the clean sandbox (D33) | Separate fit-gap records; or decisions only |
| 3 | Values the sources do not give | A `TBD` value allowed only while a decision blocks the item; Gate 2 refuses any `TBD` | Hold the item back until the value is known; or loosen the required fields |
| 4 | Who reviews a setup-guide rule into a blocking check | A person, recorded with name and date, like the in-bounds list | Development reviews them; or all stay warnings |
| 5 | The three rules that require a fee template and a layout on every work class | Draft warnings; a work class without fees says why in `notes` | Make both fields required; or mark the rules not applicable |
| 6 | Model gaps | Add the six in section 7 now; tiers, table columns and inspection status sets in Phase 11 | Add everything now; or defer everything and list Admin UI steps |
| 7 | Modules | The spec stays Permitting only in Phase 9; Plan, Code, licensing and EH get the A&D documentation only | Extend the spec model to other modules now |
| 8 | The Excel intake workbook | Retired: the spec store replaces it, and the Phase 10 review export gives the client a workbook-style view | Keep an import adapter for consultants who still fill workbooks |

## 11. Assumptions and open items

My calls, unless Nick says otherwise:
- Gate 2 approves the whole spec version, as Phase 2 built it, not one permit type at a time.
- `process` on spec items is checked against the profile's processes.
- The Atlas intake app gets an inventory row as a reference source for the rule logic.
- The first other permit type, for the "fence and one other" Done-when line, is chosen from the Lake County profile's in-scope processes.
- Profile topics with no spec kind today (requirements, automations, online settings, integrations) appear in the documentation and the decision log, not in the spec.

Open:
- Registering the clean baseline sandbox (D33), then the first export.
