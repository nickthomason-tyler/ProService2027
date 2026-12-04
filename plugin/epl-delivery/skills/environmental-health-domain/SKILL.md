---
name: environmental-health-domain
description: Domain knowledge for state and local government environmental health (EH) programs. Use this skill whenever a question involves food establishments or restaurant inspections, septic or onsite wastewater systems, private wells, hazardous waste or CUPA programs, body art (tattoo/piercing), massage establishments, commercial or public pools and spas, EH permitting, EH inspections, violations, enforcement, or health department operations. Also use it when configuring, implementing, or doing discovery for EH software (permit types, inspection checklists, violation libraries, fee schedules, workflows), even if the user does not say "environmental health" explicitly. Trigger on terms like sanitarian, REHS, Food Code, HACCP, perc test, drainfield, RCRA generator, MAHC, plan review, reinspection, imminent health hazard, or grade card.
---

# Environmental Health Domain Knowledge

This skill provides domain grounding for environmental health (EH) programs run by state and local government agencies. It covers five program areas plus cross-program operations. Read only the reference files relevant to the current question.

## This reference covers US practice

If the client is in Canada, or in a US territory such as the US Virgin Islands, say so in your first paragraph, in words like "my domain reference covers US practice": it describes US states and their local health departments and does not settle how that client works. Do not apply the FDA Food Code, a US violation category, a US code edition or a US legal term to it, and ask the client (or the consultant) to confirm the governing law, the code in force and who administers the program.

## Critical operating rule: jurisdiction first

Environmental health is NOT a single national regulatory regime. It is a patchwork:

- **Food safety**: The FDA Food Code is a MODEL code, not federal law. States adopt different editions (2013, 2017, 2022) with amendments. Some states use their own codes entirely.
- **Septic and wells**: Almost purely state and local. There is no federal permitting program for onsite wastewater or private wells.
- **Hazardous waste**: Federal (RCRA) baseline, but state-authorized programs diverge, and local health involvement varies wildly. California's CUPA structure is unique.
- **Body art and massage**: Some states have comprehensive statutes, some have none, and regulation falls entirely to counties or cities.
- **Pools**: No federal regulation of operation. The CDC Model Aquatic Health Code (MAHC) is voluntary guidance that jurisdictions adopt selectively.

Therefore, before giving a specific answer:

1. Determine the jurisdiction (state, and often county/city, since local amendments are common).
2. Never state numeric requirements (temperatures, setback distances, inspection frequencies, chlorine levels, fees) as universal. Qualify them as typical ranges or as tied to a specific code edition, and recommend verifying against the jurisdiction's adopted code.
3. If the jurisdiction is known and the question requires current, specific regulatory text, verify it against the jurisdiction's adopted code or an official source, or record it for the client to confirm, rather than relying on general knowledge.
4. If the jurisdiction is unknown and it matters, ask.

## Audience modes

This skill serves two audiences. Identify which mode applies before answering.

**Implementer mode** (software configuration, discovery, implementation): The user is configuring or implementing EH software for a client agency. Answers should focus on how domain concepts map to system configuration: permit/record types, inspection checklist structure, violation libraries and code citations, fee schedules, workflow and enforcement escalation, renewal cycles, and reporting obligations. Each reference file ends with a "Discovery and configuration questions" section. Use those question lists when preparing for or conducting client discovery.

**Operator mode** (health department staff, inspectors, program managers): The user works in or with an EH program and needs operationally correct answers. Apply the jurisdiction-first rule strictly. Use correct field terminology (see terminology sections in each reference). Do not give answers that could be construed as legal advice on enforcement actions; frame enforcement guidance as "typical practice" and defer to the agency's counsel and adopted code.

If the mode is ambiguous, look at context: mentions of configuration, workbooks, record types, or client discovery signal implementer mode; mentions of a specific facility, inspection, or enforcement situation signal operator mode.

## Reference files

Read the file(s) matching the program area in question:

| File | Covers | Read when the question involves |
|---|---|---|
| `references/food-safety.md` | Retail food program | Restaurants, food establishments, Food Code, HACCP, temporary events, mobile units, grading, foodborne illness |
| `references/onsite-wastewater-wells.md` | Septic and private wells | Septic/OWTS permits, soil evaluation, drainfields, pumpers/installers, well construction, water sampling |
| `references/hazardous-waste.md` | Hazardous materials and waste | RCRA, generator categories, CUPA (California), USTs, household hazardous waste, hazmat business plans |
| `references/regulated-businesses.md` | Body art, massage, lodging, other licensed facilities | Tattoo, piercing, massage establishments, tanning, hotels/motels, campgrounds, mobile home parks |
| `references/pools-recreational-water.md` | Aquatic facilities | Public/commercial pools, spas, splash pads, MAHC, water chemistry, VGB Act, pool closures |
| `references/cross-program-operations.md` | Shared EH operations | Permit lifecycle, inspection types, enforcement escalation, scoring/grading models, fees, data model concepts, org structure, credentials |

For questions spanning multiple programs (a resort with a restaurant, pool, and septic system), read each relevant program file plus cross-program operations.

## Answer quality checklist

Before finalizing any EH domain answer:

- [ ] Jurisdiction identified or explicitly flagged as needed
- [ ] Numeric thresholds qualified, not asserted as universal
- [ ] Correct audience mode applied
- [ ] Terminology matches field usage (e.g., "priority violation" not "critical violation" under 2013+ Food Code jurisdictions, "onsite wastewater treatment system" alongside "septic")
- [ ] Enforcement guidance framed as typical practice, not legal advice
- [ ] Where the answer depends on a specific adopted code and stakes are real, recommended verification against the adopted code, or recorded it for the client to confirm
