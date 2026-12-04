# Permitting Knowledge Pack

Product knowledge for configuring the EPL **Permitting** module, verified against the clean sandbox (SQL Server 2019,
2026-11-02). Agents read this before querying and cite it as `[KB: <file>]`. It was ported from CSProServices
(`docs/provenance.md`). Release 0.1.0 reads configuration only; the writing notes in `gotchas.md` are background, not
something a consultant tool does.

| File | Answers | Owner |
|---|---|---|
| `data-model.md` | Which tables and columns hold what; shared vs. owned objects; triggers | all |
| `gotchas.md` | Traps when reading configuration (and background on writing it) | all |
| `config/case-types.md` | Permit type, work class, numbering, expiry, CSS, contacts, documents, licenses | `permit-casetype` |
| `config/workflow.md` | Templates, steps, actions, reviews, inspections, fee timing | `permit-workflow` |
| `config/fees.md` | Fee types, amounts and schedules, inputs, templates, GL | `permit-fees` |
| `config/custom-fields.md` | Layouts, tabs, fields, online layouts, value storage | `permit-customfields` |

## Reading the live environment

Use the `epl-read` tools, never a shell. Find the reviewed queries with `tyl_epl_db_named_query_search` and run one
with `tyl_epl_db_named_query_get`. Every query's parameters are declared in the library; `PermitType` and `WorkClass`
take a name or an id, and an empty `WorkClass` means all work classes.

| Named query | Returns |
|---|---|
| `permit-inventory` | Permit types and work classes, with who shares each template and layout |
| `permit-casetype`, `permit-workflow`, `permit-fees`, `permit-customfields` | One specialist's configuration read, in tagged result sets |
| `audit-casetype`, `audit-workflow`, `audit-fees`, `audit-customfields` | Findings as `Severity \| CheckName \| PermitType \| WorkClass \| Object \| Detail` |

## Keeping it honest

A column is cited here as `` `TABLE.COLUMN` `` only once a query has proven it. Add a citation in that form whenever
you document a column, with the proving query in `docs/epl-schema-notes.md`.
