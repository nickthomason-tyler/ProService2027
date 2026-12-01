# Evidence and profile items

The rules the profile checks enforce (`docs/design/epl-discovery.md` section 3).

## Evidence states

| State | Use when | Needs | Confidence |
| --- | --- | --- | --- |
| `Confirmed` | An official or client-provided source states it directly | At least one source id; a contextual source alone cannot confirm | high |
| `Inferred` | Several clues point to it but no source states it | At least one source id and a `rationale` | medium |
| `Not Explicitly Stated` | You looked and the sources are silent | Nothing; say where you looked in the item or an open question | low |
| `Conflicting Sources` | Two different sources disagree | At least two different source ids, both values in `details` or `notes` | low |
| `Needs Client Validation` | Only the client can say | An `open_question` that blocks it | low |

A conflict inside one document is not `Conflicting Sources`. Record each statement as its own finding with its locator (for example `SRC-008 p.8` and `SRC-008 p.30`), then create an `open_question` that names both locators and blocks both findings.

Leave `confidence` out: it follows from the state. Evidence is not sign-off. Every item you create is `proposed` until its owner confirms it.

## Item shape

```json
{
  "id": "find-building-residential-fees-permit-fee",
  "kind": "finding",
  "source": {"type": "web", "reference": "SRC-012 section 4.2", "captured": "2026-12-01"},
  "owner": "client",
  "process": "Building permitting",
  "evidence": {"state": "Confirmed", "refs": ["SRC-012"]},
  "attributes": {
    "process": "proc-building-residential",
    "topic": "fees",
    "name": "Residential permit fee",
    "details": {"amount": "See adopted fee schedule", "calculation": "Valuation based", "trigger": "Issuance"}
  }
}
```

- `source.type`: `web` for public pages, `document` for client files and the contract, `person` for something a person told you.
- `source.reference`: the ledger id plus the narrowest locator.
- `owner`: `client` for facts about the client's processes; `tyler` for coverage items.
- `process`: the business process the item belongs to, in plain words.

## Ids

Ids are lowercase, hyphenated, at most 64 characters, and built from the content so a second run produces the same ids. When an id would be longer, shorten the name slug, never the prefix or the process id:

- coverage: `cov-<domain>` (created by `tyl_epl_intake_coverage_refresh`)
- process: `proc-<process-id>`
- finding: `find-<process-id>-<topic with hyphens>-<slug of the name>`
- open question: `oq-<process-id>-<slug of the question's subject>`

## Finding details by topic

| Topic | Detail keys |
| --- | --- |
| case_types | name, classification, description, status, notes |
| requirements | name, category, requirement, timing, notes |
| contacts | role, required, validation, owner_system, notes |
| reviews | name, department, trigger, outcome, notes |
| inspections | name, department, trigger, outcomes, notes |
| documents | name, type, generation_point, delivery, notes |
| workflow_steps | order, name, owner, entry_criteria, exit_criteria, status, notes |
| fees | name, amount, calculation, trigger, due, accounting, notes |
| fields | name, group, data_type, requirement, values, notes |
| automations | name, trigger, action, conditions, notes |
| online_settings | area, decision, visibility, notes |
| integrations | name, direction, system, data, notes |

Detail values are strings. Any other key is rejected.

## Open questions

An `open_question` holds only these attributes: `question`, `rationale`, `priority` (`high`, `medium` or `low`) and `blocks`, the ids of the items that cannot be confirmed until it is answered. It has no `process` or `topic`; put the business process in the item's own `process` field and name the topic in the question.

```json
{
  "id": "oq-building-residential-inspection-list-readable-copy",
  "kind": "open_question",
  "source": {"type": "document", "reference": "SRC-014 p.1-2", "captured": "2026-12-01"},
  "owner": "client",
  "process": "Building permitting",
  "evidence": {"state": "Needs Client Validation", "refs": ["SRC-014"]},
  "attributes": {
    "question": "The inspection list (SRC-014) has no readable text. Please send a text-based PDF or a spreadsheet of the residential inspection types.",
    "priority": "high",
    "blocks": ["proc-building-residential"]
  }
}
```
