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
