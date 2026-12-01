# Research playbook

Distilled from the AssessDefine2026 research playbook and the Process Discovery playbook (`docs/source-inventory.md`).

## Source order

1. Client-provided files (through `document-ingest`)
2. The official website and departmental pages
3. The official code of ordinances or code library
4. Official forms, packets, checklists and fee schedules
5. Official portals' public pages, FAQs, agendas, staff reports and published guides
6. Named contextual sources, only to find gaps; they never confirm

## Taxonomy

- **Business process**: a distinct workflow with its own intake and outcome, such as a residential building permit, a site plan review, a business tax receipt or a code complaint investigation.
- **Case type**: a variant within a process, such as a residential addition or a temporary use permit. Record it as a `case_types` finding.
- **Workflow variant**: a materially different path (expedited review, appeal, revision, renewal, extension, reinspection). Record it as a `workflow_steps` finding, or a separate process if it has its own intake.
- **Submittal or form**: a supporting application, checklist, study or affidavit. A `requirements` finding.
- **Fee item**: a charge, deposit, escrow, formula-based fee or hearing fee. A `fees` finding.
- **Inspection type** and **review discipline**: `inspections` and `reviews` findings.
- **System field**: a data element needed for intake, routing, review, fees, inspections or outcomes. A `fields` finding.

A department, a fee line, a form or a landing page is not a business process unless the sources show an independent workflow.

## Process ids

Two runs over the same sources must name the same processes the same way, so build every `process_id` by rule, never by taste.

1. **One process per independent intake.** Split processes only where the sources show a separate application, form or permit with its own approval. Variants that share an intake are `case_types` findings of one process: residential additions, roofing, pools and fences are case types of `building-residential` unless the sources show each has its own application.
2. **Prefix from the family**, one of: `building` (Building Permits), `trade` (Trade Permits), `planning` (Planning and Zoning), `engineering` (Engineering and Public Works), `row` (Right-of-Way), `fire` (Fire Prevention and Fire Review), `business` (Business Licensing), `code` (Code Enforcement), `inspection` (Inspections and Plan Review), `service` (Service Requests and Operational Cases), `other` (Other).
3. **Subject from the source's own name** for the process: at most three words, singular, in the source's order, without the words permit, application, review, program, process, request, and, of or the. "Residential Building Permit" is `building-residential`; "Commercial Building Permit" is `building-commercial`; "Site Plan Review" is `planning-site-plan`; "Driveway Access Connection Permit" is `row-driveway-access-connection`.
4. When no subject words remain, the prefix alone is the id: "Trade Permits" is `trade`.

The process item's id is `proc-` plus the process id, and its `name` is the source's own name for it.

## Finding granularity

- `fees`: one finding per fee line of the source schedule that applies to the process, named with the line's own text. Never group lines, never split one.
- `case_types`: one finding per type of work the source names: each fee line that defines a type of work, or each purpose checkbox on the application.
- `contacts`: one finding per contact role on the application form.
- `fields`: one finding per section of the application form, with the section's field names in `values`.
- `requirements`, `reviews`, `inspections`, `documents`, `workflow_steps`: one finding per item the source lists.
- `open_question`: one per unanswered subject, never one per field.

## Municipal families

Use one of these for a process's `family`: Building Permits, Trade Permits, Planning and Zoning, Engineering and Public Works, Right-of-Way, Fire Prevention and Fire Review, Business Licensing, Code Enforcement, Inspections and Plan Review, Service Requests and Operational Cases, Other.

## EPL modules and shared domains

Core modules: permit, plan, code, business-licensing, professional-licensing, environmental-health, project-management.

Shared domains: workflow, reviews, inspections, fees, cashiering, contacts, custom-fields, online, gis, georules, integrations, reporting, security, migration, bonds, system.

## Detailed pass checklist

For each in-scope process, look for: purpose and ownership, variants, intake requirements, contacts, submittals, reviews, workflow, inspections, fees, documents issued, fields, online behavior, automations, integrations, exceptions, renewals and closeout.

## Locators

Give the narrowest locator: a page number, a worksheet and range, a heading, a table, a paragraph, a code section, or the line numbers `tyl_epl_intake_source_get` returned. Record both sides of a conflict. Never turn a target, an example or a proposed future state into a current requirement.
