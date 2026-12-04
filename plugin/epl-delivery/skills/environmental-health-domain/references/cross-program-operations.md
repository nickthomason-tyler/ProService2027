# Cross-Program Environmental Health Operations

Concepts shared across all EH program areas. Read this alongside the relevant program file.

## Organizational landscape

- **Local health departments** come in several structures: county, city, city-county, multi-county district, and (in centralized states) state-run local offices. Governance affects who sets fees and rules: a county board of health may adopt local regulations stricter than state minimums, or the agency may only administer state rules.
- **Delegation agreements**: states commonly delegate program authority (food, septic) to local agencies meeting standards, with state audits and reporting obligations attached. Delegation status shapes what the agency can change locally, which matters in discovery when a client says "we can't modify that; it's state."
- **Environmental health within public health**: EH divisions sit inside health departments alongside epidemiology, nursing, and preparedness. Foodborne illness and RWI investigations are joint EH-epi workflows.
- **Credentials**: **REHS/RS** (Registered Environmental Health Specialist / Registered Sanitarian, via NEHA or state boards) is the field's core credential; "sanitarian" remains common in statute and job titles. FDA **Standardization** certifies food inspectors to a national benchmark. Workforce shortage and inspector retention are chronic sector issues, which is why efficiency arguments (less windshield time, faster report writing) resonate with these buyers.
- **Accreditation**: PHAB public health accreditation and FDA Retail Program Standards enrollment signal program maturity and create documentation/reporting demands.

## Permit and license lifecycle (the universal spine)

1. **Application** (new, renewal, change of ownership, change of operation)
2. **Plan review** (construction-triggered programs: food, pools, septic, body art facilities)
3. **Pre-operational inspection**
4. **Permit issuance** (permit vs license vs certificate: terminology varies; the legal instrument is usually annual and **non-transferable**, so ownership change means a new application, often with inspection)
5. **Routine inspections** on program-defined frequency
6. **Renewal** (fixed date fiscal-year cycles vs anniversary-based; proration rules; late fees; lapsed-permit enforcement)
7. **Closure/inactivation** (voluntary closure, revocation, abandonment)

Cross-program facility reality: one physical site can hold permits across programs (a resort: food service, pool, lodging, septic, well). Whether the client thinks in terms of a shared "facility" entity with multiple program records, or fully siloed program records, is a foundational data model discovery question. Ownership entities (corporate operator vs location) and responsible parties layer on top.

## Inspection operations

- **Inspection types**: routine, follow-up/reinspection, complaint, pre-operational/opening, plan-review-related site visits, enforcement-driven, sampling visits, joint inspections (with fire, epi, law enforcement).
- **Checklist architecture**: inspection forms map observations to code citations. The violation library (item text, code citation, classification, correction window) is the single most labor-intensive configuration artifact in EH software projects, and it must match the jurisdiction's adopted code edition exactly. When codes update (new Food Code adoption), the violation library migration is a major event.
- **Field workflow**: offline-capable mobile inspection, photos, signatures on site, printed or emailed reports at exit. Inspectors expect to complete the report on site; report turnaround expectations are often codified.
- **Sampling**: environmental samples (water, food) with lab chain-of-custody and result-driven follow-up actions.
- **Scheduling and routing**: risk-based frequency compliance ("inspection completion rate" against mandated frequency is the KPI agencies are audited on), geographic routing, seasonal surges (temporary events, pool openings).

## Enforcement escalation (typical ladder; specifics are jurisdictional)

1. Correction during inspection / education
2. Documented violations with correction windows on the inspection report
3. Follow-up/reinspection (fees often attach at second follow-up)
4. Notice of Violation / official warning letter
5. Office conference / administrative meeting / compliance conference
6. Administrative hearing
7. Permit suspension (with reinstatement conditions)
8. Permit revocation
9. **Imminent health hazard**: immediate closure authority bypassing the ladder (sewage, no water, outbreak, gross conditions); reopening requires inspection
10. Embargo/condemnation of food or products
11. Civil penalties / injunctions / criminal referral (rare, jurisdiction-dependent)

Enforcement records need legal defensibility: timestamps, service of notice, evidence (photos), hearing outcomes. Discovery should map who has authority at each rung (inspector, supervisor, health officer, board of health) because approval workflows mirror that authority chain.

## Fees and finance

- Fee structures: annual permit fees (flat, by risk category, by size/seats/square footage), plan review fees, reinspection fees, late penalties, temporary event fees, per-body-of-water pool fees, ownership change fees.
- Fee schedules are adopted by ordinance or board action and change on their own cycle; effective-dated fee schedules are a configuration requirement.
- Some agencies bill via the permit system, others through separate finance systems (integration question). State surcharges sometimes ride on local fees.

## Data, reporting, and transparency

- **State reporting**: delegated programs commonly upload inspection/permit data to state systems on mandated schedules and formats.
- **Public records**: inspection reports are public records subject to FOIA/state equivalents; increasingly agencies run public inspection portals (search by establishment, view scores/reports). Redaction rules (complainant identity) apply.
- **Complaint management**: intake (phone, web, 311 integration), triage, routing to programs, anonymous complaints, mandated response timelines for certain complaint classes (sewage).
- **Program KPIs**: inspection completion rate vs mandated frequency, time-to-permit, complaint response time, reinspection rates, enforcement outcomes. These drive management dashboards and state audit responses.
- **Epi linkage**: foodborne/waterborne illness complaints connect to epidemiology systems; outbreak investigations pull inspection and facility history.

## Terminology quick reference

- **Sanitarian / EHS / REHS**: the inspector
- **Regulatory authority**: Food Code term for the agency
- **Establishment / facility / premise**: the regulated site (usage varies; mirror the client's language)
- **Permit holder / operator / responsible party**: legal accountability terms
- **Variance**: formal approval to deviate from code with equivalent protection
- **Placard / grade card**: posted inspection result
- **Standardization**: FDA process certifying inspector consistency
- **Consumer advisory**: required menu warning for raw/undercooked items
- **Approved source**: food/water must come from regulated suppliers

## Discovery and configuration questions (implementer mode)

1. Governance: which programs are state-delegated vs local-ordinance-based, and what can the agency change locally?
2. Facility model: shared facility entity across programs, or siloed program records? How are multi-permit sites and corporate owners represented?
3. Full program census with active permit counts, inspection frequencies, and staff assignments (sizes the configuration and migration effort).
4. Violation libraries: current source (state-provided, homegrown), code citations, classification scheme, correction windows per class, and any pending code edition adoption that would force a library rebuild.
5. Enforcement ladder as actually practiced, with authority levels and document templates (NOVs, suspension orders, hearing notices).
6. Fee schedule with effective dates, proration, surcharges, and billing/finance system boundaries.
7. State reporting formats and schedules per program.
8. Public portal requirements and disclosure/redaction rules.
9. Complaint intake channels, triage rules, and response-time mandates.
10. Legacy data: paper records, prior system exports, parcel-linked historical septic records (frequently the hardest migration).
11. Mobile/offline field requirements and report-at-exit expectations.
12. KPI and audit reporting the agency must produce (inspection completion rates, state program evaluations).
