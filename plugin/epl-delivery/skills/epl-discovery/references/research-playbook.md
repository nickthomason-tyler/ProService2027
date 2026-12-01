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

## Municipal families

Use one of these for a process's `family`: Building Permits, Trade Permits, Planning and Zoning, Engineering and Public Works, Right-of-Way, Fire Prevention and Fire Review, Business Licensing, Code Enforcement, Inspections and Plan Review, Service Requests and Operational Cases, Other.

## EPL modules and shared domains

Core modules: permit, plan, code, business-licensing, professional-licensing, environmental-health, project-management.

Shared domains: workflow, reviews, inspections, fees, cashiering, contacts, custom-fields, online, gis, georules, integrations, reporting, security, migration, bonds, system.

## Detailed pass checklist

For each in-scope process, look for: purpose and ownership, variants, intake requirements, contacts, submittals, reviews, workflow, inspections, fees, documents issued, fields, online behavior, automations, integrations, exceptions, renewals and closeout.

## Locators

Give the narrowest locator: a page number, a worksheet and range, a heading, a table, a paragraph, a code section, or the line numbers `tyl_epl_intake_source_get` returned. Record both sides of a conflict. Never turn a target, an example or a proposed future state into a current requirement.
