# Hazardous Waste and Hazardous Materials Programs

## Critical jurisdictional note

In most states, hazardous waste regulation is administered by the **state environmental agency** (DEQ, DEP, DNR equivalents) under EPA-authorized RCRA programs, NOT by local health departments. Local environmental health involvement varies from none, to household hazardous waste collection, to full inspection authority. **California is the major exception**: its CUPA structure puts consolidated hazmat regulation at the local level, often in EH departments. Establish early whether the client agency actually runs a hazardous waste program and under what authority, because this determines whether this program area is even in scope.

## Federal framework (RCRA)

- **RCRA Subtitle C** governs hazardous waste cradle-to-grave. EPA authorizes states to run their programs; authorized state rules must be at least as stringent as federal and are frequently stricter (California's waste definitions are notably broader).
- **Generator categories** (federal, post-2016 Generator Improvements Rule):
  - **VSQG** (Very Small Quantity Generator): ≤100 kg/month hazardous waste. Formerly CESQG; the old term still appears in state rules and legacy data.
  - **SQG** (Small Quantity Generator): >100 to <1,000 kg/month.
  - **LQG** (Large Quantity Generator): ≥1,000 kg/month (or >1 kg acute hazardous waste).
  - Category drives accumulation time limits, storage requirements, training, contingency planning, and reporting. Some authorized states retain different category names or thresholds; verify.
- **EPA ID numbers**, **uniform hazardous waste manifest** and the **e-Manifest** system for shipment tracking.
- **Waste identification**: listed wastes (F, K, P, U lists) and characteristic wastes (ignitability, corrosivity, reactivity, toxicity via TCLP).
- **Universal waste**: streamlined rules for common wastes (batteries, lamps, mercury devices, pesticides; aerosols added federally in 2019). States vary on which categories they include.
- **Episodic generation** provisions allow temporary category exceedance without reclassification (post-2016 rule; state adoption varies).
- **RCRA Subtitle I**: underground storage tanks (USTs) for petroleum and hazardous substances; state UST programs handle registration, leak detection, financial responsibility, and release response.

## California CUPA (the big local-government case)

- **CUPA**: Certified Unified Program Agency. California consolidated six hazmat programs under a single local agency (often county EH, sometimes fire departments):
  1. Hazardous waste generator and onsite treatment (tiered permitting)
  2. Underground storage tanks (UST)
  3. Aboveground petroleum storage (APSA / SPCC-related)
  4. Hazardous Materials Business Plans (HMBP): chemical inventories, emergency response plans, filed through the **CERS** state portal (California Environmental Reporting System)
  5. California Accidental Release Prevention (CalARP, the state analog to federal RMP)
  6. (Historically counted with the above; program element lists are sometimes presented as five or six depending on how tiered permitting is grouped)
- CUPA inspections run on mandated frequencies (commonly every three years per program element, annually for some UST activities; verify current requirements), with single-fee consolidated billing.
- For software: a single facility commonly holds multiple program elements, each with its own inspection cadence, checklist, and violation library, plus CERS data exchange. This multi-element facility model is the defining configuration challenge for CUPA clients.

## What local EH programs outside California typically do

- **Household hazardous waste (HHW)** collection events and facilities.
- **VSQG/small generator assistance or inspection programs** under delegation or local ordinance in some counties.
- **Medical/infectious waste** oversight for generators (tattoo shops, clinics) in some states.
- **Complaint response**: illegal dumping, abandoned drums, meth lab cleanup coordination (state programs govern remediation standards).
- **Emergency response coordination** with LEPC (Local Emergency Planning Committee) under EPCRA; Tier II chemical inventory reports go to state and local bodies.

## Terminology

- Cradle-to-grave, generator status/category, accumulation start date, satellite accumulation area, central accumulation area, contingency plan, TSDF (treatment/storage/disposal facility), manifest discrepancy, land disposal restrictions (LDR), waste determination, SPCC (Spill Prevention, Control, and Countermeasure), Tier II report, CAS number, EHS (extremely hazardous substance).

## Discovery and configuration questions (implementer mode)

1. Does this agency actually administer hazardous waste/materials programs, and under what authority (state delegation, local ordinance, CUPA certification)?
2. If California: which program elements does the CUPA administer, are there PAs (participating agencies) handling elements, and what CERS integration is expected?
3. Facility model: single facility with multiple program elements and independent inspection cycles? Consolidated billing?
4. Inspection frequencies mandated per element, and state audit/reporting obligations (California CUPAs undergo state evaluation)?
5. Generator category data: where does it come from (self-reported, verified), and does category drive checklist selection and fees?
6. UST program scope: registrations, operator training tracking, leak detection monitoring records, release cases?
7. HHW: events vs permanent facility, participant tracking, waste stream reporting?
8. Violation and enforcement structure: class I/II violations (California uses this taxonomy), return-to-compliance tracking, referral to district attorney or state?
9. Any interfaces with state systems (CERS, state e-Manifest data, UST databases)?
