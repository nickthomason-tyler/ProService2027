# Pools, Spas, and Recreational Water

## Regulatory framework

- **No federal regulation of pool operation.** The **CDC Model Aquatic Health Code (MAHC)** is voluntary model guidance, updated on a roughly three-year cycle (4th edition released 2023). Jurisdictions adopt it wholesale, partially, or not at all; many states have long-standing pool codes predating MAHC.
- The one significant federal law: the **Virginia Graeme Baker Pool and Spa Safety Act (VGB Act)**, mandating anti-entrapment drain covers and related safety systems for public pools and spas. Compliance documentation (cover certifications, installation dates, replacement cycles since covers have rated lifespans) shows up in inspection checklists.
- "Public pool" typically means any pool not serving a single-family residence: hotel/motel, apartment/HOA, health club, municipal, waterpark, school. Definitions and exemptions (e.g., small HOA pools in some states) vary by state.

## Facility and permit types

- Swimming pools (year-round vs **seasonal permits**, a major workflow: seasonal pools require pre-opening inspections each season)
- Spas / hot tubs (higher temperature, higher sanitizer demand, distinct parameters)
- Wading pools, splash pads / interactive water features (splash pads have distinct recirculation and treatment concerns; Wisconsin and others strengthened rules after cryptosporidiosis outbreaks)
- Waterparks, slides, wave pools, lazy rivers (features often permitted individually)
- Therapy pools, swim schools
- Natural bathing beaches (often a separate sampling-based program: E. coli/enterococci monitoring, advisories and closures)

A single facility (hotel, waterpark) commonly holds multiple permitted "bodies of water," each inspected separately. That facility-to-multiple-pools structure is a core data model consideration.

## Core domain concepts

- **Water chemistry parameters** (typical ranges, always verify against local code):
  - Free chlorine: commonly minimum 1 ppm pools / 3 ppm spas, with upper bounds around 10 ppm (MAHC-influenced codes); bromine alternatives with their own ranges
  - pH: 7.2 to 7.8 typical range
  - **Cyanuric acid (CYA)**: stabilizer limits (often max 100 ppm or lower; some codes prohibit stabilized chlorine in spas/indoor pools); the chlorine/CYA relationship matters for disinfection efficacy
  - Combined chlorine/chloramines, alkalinity, calcium hardness, ORP where automated controllers are used
- **Imminent closure conditions** (typical): no or inadequate disinfectant residual, pH grossly out of range, main drain cover missing or broken (VGB), water clarity failure (main drain not visible), broken glass, sewage contamination, no lifeguard where required, electrical hazards. Pools are unusual in that immediate closure is a routine inspection outcome, so closure/reopening workflow volume is high compared to food.
- **Fecal incident and contamination response**: formed-stool vs diarrheal incident protocols (hyperchlorination with CT values); **Cryptosporidium** is chlorine-tolerant and drives the strictest response protocols and secondary disinfection (UV, ozone) requirements for increased-risk venues in MAHC-adopting jurisdictions.
- **RWI (recreational water illness)** surveillance and outbreak coordination with epidemiology.
- **Certified operator requirements**: many codes require a certified pool operator (CPO/AFO or MAHC "qualified operator") per facility, with certificate tracking.
- **Recordkeeping**: daily water chemistry logs, flow meter readings/turnover rates, incident logs; inspectors review logs as a checklist category.
- **Plan review**: new construction and remodels of public pools go through EH plan review (recirculation, turnover rates, chemical feed, barriers/fencing, depth markings, VGB compliance) before construction, plus pre-opening inspection.
- **Barriers and safety equipment**: fencing/self-latching gates, life rings, shepherd's crooks, first aid, emergency phones, depth markers, "no diving" markings, suction entrapment prevention.
- **Lifeguard vs "swim at your own risk"**: staffing requirements depend on venue class and jurisdiction.

## Inspection workflow specifics

- Pre-opening/seasonal opening inspections (compressed spring workload for agencies with seasonal pools; scheduling surge matters operationally)
- Routine inspections (frequency varies: 1 to 3+ per season or year)
- Reopening inspections after closure (fast turnaround expected by operators; often same-day or next-day re-check when a closure item is corrected)
- Complaint inspections
- Sampling: some programs collect bacteriological samples routinely, others rely on chemistry readings

## Discovery and configuration questions (implementer mode)

1. Which pool code applies: MAHC-based, state code (which version), local amendments?
2. Facility vs body-of-water data model: how many permits per facility, and are fees per body of water?
3. Seasonal vs annual permits: what fraction is seasonal, and what does the pre-opening inspection surge look like (drives scheduling/routing requirements)?
4. Immediate closure authority and reopening workflow: placarding, re-inspection SLA, fees?
5. Operator certification tracking: required certifications, expiration-driven notices?
6. VGB documentation captured as structured data (cover model, install date, expiration)?
7. Chemistry parameters and pass/fail thresholds per venue type (these become checklist validation rules)?
8. Beach monitoring program: sampling schedules, lab integration, advisory/closure publication?
9. Plan review workflow for new pools/remodels, and coordination with building departments?
10. Public disclosure: are pool inspections posted publicly like food inspections?
