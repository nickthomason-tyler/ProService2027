# Phase 4d: what the library objects touch in the database (2026-12-07)

Written for Nick. This is the discovery step for option 3 (build the library objects by direct SQL as catalog operations). No write was made. Every query was a read through the Phase 0 query path against the registered sandbox `echo-sandbox`.

## Why this had to be done first

The previous project built these objects through the setup API, and its notes say why: saving a setup type in the application writes more than its own row (`CSProServices/knowledge/permitting/gotchas.md`, item 23). Its recommendation was the API, "or call the same procedures". Direct SQL is the fallback. So a SQL operation is only safe if it writes every row the application writes. The API hid that list, so I built it from the objects the API already created.

## Method

1. The seven fence-1 objects (two fees, a combo box template, an inspection type, a workflow step, two workflow actions) are still in the sandbox, from the 2026-11-03 run.
2. I listed every `char(36)` column in every base table of the sandbox database (4,403 columns in the `dbo` schema). The scan query was generated from that list and run from a temp folder, so it is not saved in the repo. The object ids are not committed either (the hygiene scan rejects GUID literals). If you want it repeatable, I will save it as a script that takes the ids as arguments.
3. For each column I counted rows holding any of the seven ids. 12 seconds, read only, counts only.
4. I repeated it for one existing review type (`CLAUDE TEST Spa Plan Review` and its item review type), because fence-1 created no review type.

A column that is not `char(36)`, and a table that holds a child row under a different key, would be missed by this method. The application's own `HISTORYSYSTEMSETUP` is the cross-check: it recorded 26 rows for the seven objects, all of them from triggers on the tables below.

## What each object writes

| Object | Rows the application wrote |
| --- | --- |
| Library fee | `CAFEE` 1, `CAFEESETUP` 1, `CAMODULEFEEXREF` 1, `CAFEEGLACCOUNTXREF` 5 (one per payment method) |
| Combo box template | `CUSTOMFIELDTEMPLATE` 1, `CUSTOMFIELDTEMPLATEITEM` 5 (one per value) |
| Inspection type | `IMINSPECTIONTYPE` 1, `WFACTION` 1 (action type 6, its inspection action), `ROLERECORDTYPEXREF` 14 (one per role) |
| Review (submittal) type | `PLSUBMITTALTYPE` 1, `PLITEMREVIEWTYPE` 1, `PLSUBMITTALTYPEITEMREVIEWTYPEX` 1, `PLITEMREVIEWTYPEUSERALLOW` 1, `SYSTEMTASKTYPESUBMITTALTYPE` 2, `WFACTION` 1 (action type 1, its Receive Submittal action) |
| Workflow step | `WFSTEP` 1 |
| Workflow action | `WFACTION` 1 each |
| All of them | `HISTORYSYSTEMSETUP` rows, written by the triggers. The engine already sets the author for them |

Not part of creating an object (they are the objects in use): `CAFEETEMPLATEFEE`, `CUSTOMFIELD`, `WFTEMPLATESTEP`, `WFTEMPLATESTEPACTION`, `PMPERMITWFACTIONSTEP`, `IMINSPECTION`, `PLITEMREVIEW`, and the 30 rows of the review bridge.

Also from the notes, not visible in a scan because they drain: `CACHECLEARQUEUE` and `OBJECTCACHESTAGING` rows (the cache queue). The existing catalog operations already end with `USP_OBJECTCACHESTAGING_INSERT_BULK`.

## What a SQL operation would add to the in-bounds list

This is version 2 of `config/in_bounds_objects.yaml`, for your approval. Nothing is added until you approve. Tables to insert and delete:

`CAFEE`, `CAFEESETUP`, `CAMODULEFEEXREF`, `CAFEEGLACCOUNTXREF`, `CUSTOMFIELDTEMPLATE`, `CUSTOMFIELDTEMPLATEITEM`, `IMINSPECTIONTYPE`, `WFACTION` (library actions and the two app-created kinds), `WFSTEP`, `PLSUBMITTALTYPE`, `PLITEMREVIEWTYPE`, `PLSUBMITTALTYPEITEMREVIEWTYPEX`, `PLITEMREVIEWTYPEUSERALLOW`, `SYSTEMTASKTYPESUBMITTALTYPE`.

Already in bounds: `ROLERECORDTYPEXREF` (delete), `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE` (version 1 proves it for module record type 1, permit type). For an inspection type the verify query in fence-1 used module record type 4, so version 2 widens the procedure's allowed argument to 4. A review type's role security does not appear in the scan, so it is not added.

Setup API endpoints stay as listed and stay unused. They are the deferred route.

## What is not yet proven (needed before any script is written)

Each is a proving query, recorded in `docs/epl-schema-notes.md` before use.

1. The column list, nullability and the values the application sets, for each table above. Where a table has many columns (`IMINSPECTIONTYPE` has 54), the plan is the permit type pattern: clone the unlisted settings from a named existing row, and take only the few settings the spec states.
2. The GL account on a fee's five `CAFEEGLACCOUNTXREF` rows. The fence-1 run left every one on `PENDING ASSIGNMENT` (open question DC-01 in the previous project). A fee operation needs your answer or the same placeholder.
3. What `PLITEMREVIEWTYPEUSERALLOW` and the two `SYSTEMTASKTYPESUBMITTALTYPE` rows hold, and whether they depend on settings or are fixed.
4. The exact values on the app-created `WFACTION` rows (name, type, the link back to the type), and whether deleting the type is refused by the application while a workflow template uses it.
5. The cache class names each object needs queued. I would take them from what the application queued for the fence-1 run, which is no longer visible because the queue drained. The alternative is to create one object in the Admin UI with the queue watched, which is a person's action.
6. Spec fields. The spec items for fees, inspection types, review types and pick lists exist, but the builders refuse them today. Their fields need mapping to columns, the same way the permit type was done.

## Operations this would add

Four draft catalog operations: `library-fee-create`, `combo-box-template-create`, `inspection-type-create`, `review-type-create`. Workflow step and action creation follow the same pattern and can come after, because the fence spec uses library steps and actions that already exist.

Each would follow the existing engine: hash-pinned script, row comparison, change log, apply and void tested live in the sandbox, and a review packet entry for Development. Every operation stays `draft` until Development reviews it and you confirm.

## Risks, plainly

- Direct SQL into tables the application normally owns can leave an object that saves fine but misbehaves in a screen we haven't opened. The fence-1 objects are proven because the application made them. A SQL-made object has to be compared with one the application made, field by field, and opened once in the Admin UI.
- The Phase 4 checkpoint wording ("every proof of concept write is a catalog operation") would be met by this route, not by the deferral. The deferral entry in `checkpoint.md` would be replaced when these operations pass.
- Development has not yet answered the saver table question, which is a separate open item.

## Assumptions and TBDs

- Assumption: the scan found every table, within the limits above.
- TBD: your approval of in-bounds version 2 (list above), with the procedure argument widened to module record type 4.
- TBD: the GL account for fees (DC-01).
- TBD: whether you want the Admin UI comparison (create one inspection type and one review type by hand, with the queue watched) to prove items 4 and 5, or I infer them from the existing objects.

## Comparison with objects made in the Admin UI (2026-12-07)

Nick created one of each on the `echo-sandbox` site (names start `ZZ LIB`) while a watcher polled `CACHECLEARQUEUE` and `OBJECTCACHESTAGING` once a second. I scanned every `char(36)` column for the new ids and compared each row, column by column, with the object the setup API made on 2026-11-03. Read only.

### What changes the earlier table

| Object | Tables written | Different from the API-made one |
| --- | --- | --- |
| Inspection type | `IMINSPECTIONTYPE` 1, `WFACTION` 1 (type 6), `ROLERECORDTYPEXREF` 14, `IMINSPECTIONTYPECHKLSTXREF` 8 | **New table:** the checklist, one row per item chosen. Optional. The other 42 columns of `IMINSPECTIONTYPE` are identical to the API-made row, so only the stated settings differ (priority, prefix, extend date, fee template, layouts, default report) |
| Review type | `PLSUBMITTALTYPE` 1, `PLSUBMITTALTYPEREVIEWSET` 1, `PLSUBMITTALTYPEITEMREVIEWTYPEX` 1, `SYSTEMTASKTYPESUBMITTALTYPE` 2, `WFACTION` 1 (type 1) | **New table:** `PLSUBMITTALTYPEREVIEWSET` (id, submittal type, name, priority). Optional |
| Item review type | `PLITEMREVIEWTYPE` 1 | `PLITEMREVIEWTYPEUSERALLOW` got no row here, so it holds the users allowed to review and is optional |
| Fee | `CAFEE` 1, `CAFEESETUP` 1, `CAMODULEFEEXREF` 6, `CAFEEGLACCOUNTXREF` 4 | The UI wrote six module rows (the API wrote one) and four payment method rows (the API wrote five). **The UI left the GL accounts NULL**, where the API put the PENDING ASSIGNMENT placeholder |

Findings that matter for the scripts:
- **The app-created `WFACTION` rows are clones.** For both the inspection and the review action, 43 and 42 of 48 columns equal the API-made one. Only id, name, description, the type link and (review) `DAYSTOCOMPLETE` differ. A script can copy a named existing action and set those.
- **`SYSTEMTASKTYPESUBMITTALTYPE` is fixed:** two rows per review type, with system task type 2 and 3, everything else 0 or NULL. Same on the API-made and the UI-made type.
- **Role security is the same 14 rows** as the API-made one, through the procedure already in bounds.
- The fee GL accounts and the module list are parameters, not constants.

### Cache work the application queued

Classes seen in `OBJECTCACHESTAGING` at the time of each save (a class that queued and drained between two one second polls would be missed):

| Save | Classes (prefix `EnerGovBusiness.`) |
| --- | --- |
| Item review type | `PermitManagement.ReadOnlyPermitSearchSecondaryData`, `PermitManagement.ReadOnlyPermitSecondaryData`, `PlanManagement.ReadOnlyItemReviewTypeList`, `PlanManagement.ReadOnlyPlanSearchSecondaryData`, `PlanManagement.ReadOnlyPlanSecondaryData` |
| Review type | `PermitManagement.ReadOnlyPermitSearchSecondaryData`, `PlanManagement.ReadOnlyMyItemReviewSecondaryData`, `PlanManagement.ReadOnlyPlanSearchSecondaryData`, `SystemSetup.ReadOnlyGlobalWorkflowActionSecondaryData` |
| Inspection type | eight `Inspections.*SecondaryData` classes (DashMyInspection, IMQuickView, InspectionCaseType, Inspection, MyInspection, PrereqRule, QuickSearchInspection, SearchInspection) and `SystemSetup.ReadOnlyGlobalWorkflowActionSecondaryData` |
| Fee | `AssetManagement.WorkOrderSecondary`, `ImpactManagement.ReadOnlyImpactCaseSearchSecondaryData`, `ImpactManagement.ReadOnlyImpactCaseSecondaryData`, `PlanManagement.ReadOnlyApplicationSearchSecondaryData`, `PlanManagement.ReadOnlyApplicationSecondaryData`, `ProjectManagement.ReadOnlyProjectSecondaryData` |

An inspection type save also wrote **14 rows to `CACHECLEARQUEUE`** (area 3, business object `Role`, one per role id). They did not drain in about 30 minutes of watching. `CACHECLEARQUEUE` is not in the in-bounds list. Whether `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE` writes them is not yet known. The first inspection type operation will show it, and if it does not, adding that table is a version 3 question for Nick.

### Not delivered by this round

- **No combo box template was created.** `ZZ LIB Combo` exists as a custom field on a layout, with its own pick list (Applicant, Owner, Agent). The fixture's pick list is a combo box template (`CUSTOMFIELDTEMPLATE`), so that comparison is still open.
- **An existing layout was changed.** The new field was added to the layout named Footing Inspection in the history, which `ZZ LIB Inspection` also uses as its internal and online layout. The history shows `Top Position` and `Height` updates on about 20 existing fields of that layout. Removing the field is a UI step, and the positions will not be restored by that.

### Combo box template (added 2026-12-07, after the watcher stopped)

`ZZ LIB Combo` (template) writes `CUSTOMFIELDTEMPLATE` 1 and `CUSTOMFIELDTEMPLATEITEM` 3 (`SVALUE` text, sort order, `ISRETIRE` 0), and 4 history rows. Every column of the template row other than id, name, default value, field tip and change time equals the API-made `Fence Material` row. No other table holds a row for it except the field that uses it (`CUSTOMFIELD.FKGCUSTOMFIELDTEMPLATE`). Its cache classes were not watched, so they are unknown.
