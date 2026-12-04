# Retail Food Safety Program

## Regulatory framework

- **FDA Food Code**: The foundational model code for retail food safety in the US. Published by FDA roughly every four years (major editions: 2013, 2017, 2022) with interim supplements. It is guidance, not federal law. It becomes enforceable only when a state or local jurisdiction adopts it, and adoption is messy: states adopt different editions, adopt with amendments, or maintain their own codes. Always determine which edition (and which amendments) the jurisdiction has adopted before citing specific provisions.
- **State variation examples of the pattern (verify current status per state)**: many states adopt a recent edition largely intact; others lag several editions behind; a few maintain independently drafted codes. County and city amendments layer on top in home-rule states.
- **FDA Voluntary National Retail Food Regulatory Program Standards (Retail Program Standards)**: A nine-standard framework for regulatory program quality (regulatory foundation, trained staff, HACCP-based inspections, uniform inspection program, foodborne illness response, compliance/enforcement, industry/community relations, program support/resources, program assessment). Agencies enroll voluntarily; enrollment status is a useful discovery signal about program maturity.
- **USDA FSIS vs FDA jurisdiction**: Meat/poultry processing is USDA territory; retail food service is state/local under Food Code frameworks. Local EH programs generally do not inspect federally inspected processing plants.

## Violation taxonomy

Under the 2013 Food Code and later, violations are classified as:

- **Priority (P)**: Provisions whose violation directly contributes to foodborne illness or injury (e.g., cooking temperatures, cooling, hand contact with ready-to-eat food, employee health restrictions). These typically require correction at the time of inspection or within a short mandated window (commonly cited as 72 hours, but verify locally).
- **Priority Foundation (Pf)**: Provisions that support priority items (e.g., having a thermometer, certified food protection manager, handwashing supplies). Correction windows are typically longer (commonly 10 days, verify locally).
- **Core (C)**: Sanitation, maintenance, and general operations items (floors, walls, ceilings, equipment condition). Longest correction windows (often 90 days or by next routine inspection).

Older frameworks and some current state codes still use **critical / non-critical** classification. Jurisdictions that have not adopted a 2013+ edition may use that language. When configuring violation libraries, the classification scheme drives reinspection triggers and enforcement escalation, so pinning down which taxonomy the client uses is essential.

## Core domain concepts and terminology

- **TCS food** (Time/Temperature Control for Safety): the current term for what older codes called "potentially hazardous food (PHF)." Both terms appear in the field.
- **Person in Charge (PIC)**: must be present during operation and demonstrate food safety knowledge.
- **Certified Food Protection Manager (CFPM)**: accredited certification (ServSafe and similar); 2013+ Food Code makes having a CFPM a Pf requirement, and many jurisdictions require one on premises at all times.
- **Employee health policy**: the "Big 6" pathogens (Norovirus, Hepatitis A, Salmonella Typhi, nontyphoidal Salmonella, Shigella, E. coli O157:H7/STEC) trigger exclusion or restriction of ill employees.
- **Date marking**: ready-to-eat TCS food held over 24 hours must be date marked; 7-day rule at 41°F or below under recent editions.
- **HACCP plan and variance**: specialized processes (reduced oxygen packaging, curing, fermentation, sous vide in some jurisdictions) require a variance from the regulatory authority and/or a HACCP plan.
- **Imminent health hazard**: conditions justifying immediate closure (no water, no power, sewage backup, fire, flood, ongoing foodborne illness outbreak, gross insanitary conditions). Closure and reopening authority is a key enforcement workflow.
- **Embargo / condemnation**: authority to tag and hold, or order destruction of, adulterated or unsafe food.
- **Risk categories**: establishments are commonly tiered (frequently 1 through 4, sometimes low/medium/high) by menu complexity and population served. Risk category drives inspection frequency (e.g., risk 4 inspected 3 to 4 times per year, risk 1 once per year or less) and often drives permit fees. Category definitions and frequencies vary by jurisdiction.

## Establishment and permit types commonly configured

- Fixed food service establishments (restaurants, institutional kitchens, schools, care facilities)
- Retail food stores / grocery (sometimes a separate program or shared with a state agriculture department; a major jurisdictional split to verify in discovery: agriculture vs health department authority over grocery and manufacturing)
- Mobile food units (trucks, carts, trailers), often with commissary requirements and multi-jurisdiction reciprocity questions
- Temporary food establishments (fairs, festivals, events), usually short-duration permits with simplified inspections
- Caterers, shared/commissary kitchens, ghost kitchens
- Cottage food operations: home-based producers of low-risk foods, often exempt from permitting or under a lighter registration regime defined by state law; a frequent source of "is this regulated" questions
- Farmers market vendors, seasonal permits
- Bed and breakfasts, daycares, and other establishments that straddle program boundaries

## Inspection workflow specifics

- **Routine inspection**: unannounced, risk-based frequency, full checklist.
- **Reinspection / follow-up**: verifies correction of priority/priority foundation items; many agencies charge reinspection fees after the first follow-up.
- **Complaint inspection**: triggered by public complaint; foodborne illness complaints follow a distinct protocol (often coordinated with epidemiology, may involve stool kits, invoice/menu review, and outbreak investigation).
- **Pre-operational / opening inspection**: after plan review approval, before permit issuance.
- **Plan review**: new construction and remodels submit plans (equipment schedules, finish schedules, menu, plumbing) for approval before building; a distinct sub-workflow with its own fees and timelines.
- **Risk-control-based inspection**: modern practice focuses inspection time on active managerial control of CDC risk factors rather than checklist walk-throughs; relevant when clients ask why inspection forms emphasize risk factor assessment.

## Grading and disclosure

Scoring models vary dramatically and are a major configuration decision:

- Letter grades posted at entrance (Los Angeles County, New York City style)
- Numeric scores (100-point demerit systems, common in the Southeast; Georgia posts numeric scores with letter equivalents)
- Pass / fail / conditional pass with placard colors (some West Coast jurisdictions)
- No public posting, inspection reports available on request or via portal

Public-facing inspection portals are increasingly expected; disclosure rules (what is published, how fast, redactions) vary.

## Discovery and configuration questions (implementer mode)

1. Which Food Code edition (or state code) is adopted, and what local amendments exist?
2. Violation taxonomy: P/Pf/C or critical/non-critical? What are the correction windows per class?
3. Risk categorization scheme and inspection frequency per category?
4. Scoring/grading model, and is there public posting or a public portal?
5. Establishment/permit type list, including mobiles, temporaries, cottage food handling, and any agriculture-department split for retail/grocery?
6. Plan review workflow: fees, submission requirements, review SLAs, who signs off?
7. Reinspection fee triggers and enforcement escalation ladder (notice of violation, office conference/administrative hearing, suspension, revocation)?
8. Permit cycle: annual renewal date (fixed fiscal-year date vs anniversary), proration, transferability on ownership change (permits are typically non-transferable, triggering a new application and inspection)?
9. Temporary event workflow: per-event vs seasonal/annual permits, coordinator responsibilities?
10. Foodborne illness complaint intake and outbreak investigation workflow, and any epi system integration?
11. State reporting obligations (upload of inspection data to a state system, Retail Program Standards enrollment)?
