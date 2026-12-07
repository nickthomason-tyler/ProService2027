# EPL configuration tool: questions for Development

Draft for Nick to send. 2026-12-07.

## Background

We have a tool that creates EPL configuration objects by direct SQL, in a sandbox, so a consultant does not have to build each one by hand in the Admin UI. Eight operations exist: fee template, workflow, permit type, custom field layout, library fee, combo box template, review type and inspection type. Each one writes the same rows the application writes, then queues the same cache work, and each can be undone ("void"). All eight are proven against the sandbox, and none is approved for use outside it until you have reviewed it.

The full scripts, with the rows each one writes and the checks it makes, are in `docs/review/catalog-v0.md`.

## What we need from you

**1. Custom field layouts: which saver table? (blocks this operation)**
The application picks one of the seven `CUSTOMSAVERPERMITMANAGEMENT*` tables for a new field by the table's column count and data size. What are the thresholds, and which table wins when several qualify? Our tool adds to the first table only, which already has 419 columns (table 7 has 42), so we do not yet know that is safe.

**2. Inspection types and permit types: the role cache queue**
When one is saved in the Admin UI, the application adds one row per role (14 in the sandbox) to `CACHECLEARQUEUE`, area 3, business object `Role`. Our tool adds the same rows after it creates the type, and again after it deletes one (a void). Is that everything a new type needs to show correctly for each role, and is queuing again on a void right?

**3. Cache classes: are these lists complete?**
We copied each list from what the Admin UI queued when we saved one object (watched in `OBJECTCACHESTAGING` every 0.2 to 1 second, so a class that drained between two polls would be missing).

| Operation | Classes queued |
| --- | --- |
| Library fee | 6 (same for a Permit only fee and an Inspection plus Permit fee) |
| Combo box template | 43 (spread across licensing, code enforcement, inspections, permits, plans, projects, system setup and tax remittance) |
| Inspection type | 9 (eight inspection classes and the global workflow action class) |
| Permit type | 6 (from an earlier run, not re-watched) |

**4. Item review types: default status**
A new item review type is created with the status `In Review` (all but one of the sandbox's item review types have it), 5 resubmittal days and 0 days until due. Is `In Review` the right default for every client?

**5. Review the scripts**
Please read the eight scripts and tell us if anything reads wrong. If you can, open one object of each kind in the Admin UI after we create it, and confirm it behaves like one you made by hand.

## What is not built

These were left out on purpose because the spec has no field for them yet: the inspection checklist, inspection layouts, fee template and default report, review sets, online layouts, and library workflow steps and actions. Only Fixed fees are built.

## What happens next

Each operation stays a draft, and runs only in the sandbox, until you have answered and Nick confirms. Your answers go into the packet and the scripts are re-pinned if anything changes.

## Open items on our side

- Whether the permit type columns the tool copies from an existing type are the right ones (Nick is reviewing `docs/review/permit-type-columns.md`).
