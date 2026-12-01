# EPL schema notes

Facts about the EPL database that this repo relies on. A fact goes here only with the query that proved it and the date it was proven, against the Echo sandbox unless stated otherwise. Phase 12 replays these queries as a schema drift check.

Server names, login names and passwords are never recorded here.

## Status

Nothing is proven yet. On 2026-11-30 the build session could not reach the Echo sandbox (see `docs/evidence/phase-0/query-log.md`). The proving queries are ready:

| File | Covers | Query ids |
| --- | --- | --- |
| `docs/evidence/phase-0/proving-queries/00-environment.sql` | Engine and version, where the EnerGov release is stored, candidate settings for the fingerprint | ENV-1 to ENV-3 |
| `01-permit-type.sql` | Permit type, work class, type and work class link, contact types, role security, statuses | PT-1 to PT-4 |
| `02-custom-field.sql` | Layouts, controls, fields, pick lists, field and control types, value tables | CF-1 to CF-5 |
| `03-workflow.sql` | Templates, template steps and actions, shared steps and actions, action types in use | WF-1 to WF-5 |
| `04-fee.sql` | Fee templates, template fees, inputs, fees, setups, schedules, conditions, GL and payment methods | FE-1 to FE-4 |
| `05-inspection-type.sql` | Inspection types | IN-1 to IN-4 |
| `06-review-type.sql` | Submittal types and item review types | RV-1 to RV-4 |
| `07-procedures.sql` | Which tables the two fence procedures read and write | PR-1 to PR-3 |

For each kind, query 1 lists columns, 2 primary keys, 3 declared foreign keys, and 4 triggers.

## Leads to prove

These come from `CSProServices/knowledge/permitting/data-model.md` (proven on the same sandbox on 2026-11-02 under a different login) and `ECHO-CX/ssrs/README.md`. They are leads until a query here proves them.

- The spine is `PMPERMITTYPE`, `PMPERMITTYPEWORKCLASS` and `PMPERMITWORKCLASS`. Workflow template, fee templates and custom field layouts hang off the type and work class row, and `PMPERMITTYPEWORKCLASS.WFTEMPLATEID` is NOT NULL.
- `PMCONTACTTYPEREF.OBJTYPEID` points at `PMPERMITTYPEWORKCLASS.PMPERMITTYPEWORKCLASSID` with no declared foreign key.
- Workflow: `WFTEMPLATE`, `WFTEMPLATESTEP`, `WFTEMPLATESTEPACTION`, with `WFSTEP` and `WFACTION` as shared library rows. `WFACTION.WFACTIONTYPEID` selects the sub-record: 6 is Inspection (`IMINSPECTIONTYPEID`), 1 is Receive Submittal (`PLSUBMITTALTYPEID`, then item review types).
- Fees: `CAFEETEMPLATE`, `CAFEETEMPLATEFEE` (bridge), `CAFEE` (shared), `CAFEESETUP` (amount by schedule window), `CACONDITIONGROUP` and `CACONDITION`, `CAFEEGLACCOUNTXREF` by `CAPAYMENTMETHOD`.
- Custom fields: `CUSTOMFIELDLAYOUT`, `CUSTOMFIELDOBJECT`, `CUSTOMFIELD`, `CUSTOMFIELDPICKLIST`, `CUSTOMFIELDPICKLISTITEM`. Values are stored one column per field in `CUSTOMSAVERPERMITMANAGEMENT*`, named after `CUSTOMFIELD.SFIELDNAME`.
- Role security: `ROLERECORDTYPEXREF`, one row per role per type, `MODULERECORDTYPEID` 1 for permit types.
- `LASTCHANGEDBY` references `USERS.SUSERGUID` and is NOT NULL on some tables. Core configuration tables carry insert, update and delete triggers.

## Environment

TBD, from ENV-1 to ENV-3.

## Proven facts

None yet.
