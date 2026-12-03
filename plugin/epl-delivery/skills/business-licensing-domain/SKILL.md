---
name: business-licensing-domain
description: Domain knowledge for city and county business licensing in the United States, written for consultants who implement or support local government agencies. Use this skill whenever a question involves business licenses, business tax receipts (BTR), occupation tax, occupational license, privilege license, BPOL, business privilege license, gross receipts tax at the local level, NAICS-based license schedules, certificates of use or occupancy tied to business operation, home-based business rules, short-term rental licensing, peddler or solicitor permits, or how a specific state or region structures local business licensing. Also use it when preparing for discovery with a licensing client, comparing licensing models across states, or explaining why two jurisdictions run completely different "business license" programs.
---

# Business Licensing Domain (City and County)

Domain grounding for local government business licensing in the US. Written for consultants: the goal is to understand the client's world, not to specify software. Read only the reference files relevant to the question.

## The single most important concept

"Business license" is one label covering **three fundamentally different instruments**, and most confusion in this domain comes from not identifying which one a jurisdiction runs:

1. **Revenue instrument**: a local tax on the privilege of doing business, calculated from gross receipts, employee count, or flat schedules, often keyed to business classification (NAICS or statutory classes). The "license" is proof of tax payment. Dominant in the Southeast (FL, GA, AL, SC, LA, VA) and in West Coast cities (CA city business taxes, WA city B&O).
2. **Regulatory instrument**: permission to operate contingent on meeting standards, with inspection and revocation as real levers. General regulatory licensing of all businesses is rare; regulatory licensing of specific activity types (alcohol, food, contractors, vehicles for hire, short-term rentals) is universal.
3. **Land-use compliance instrument**: the license (or a companion certificate of use/occupancy or zoning approval) exists chiefly to verify the business location complies with zoning and building codes before operation. In states with no general license, the certificate of occupancy quietly performs this role.

Most real programs blend these, but one purpose dominates and shapes everything: who administers it (finance/tax collector vs clerk vs community development), what data is collected (gross receipts vs floor plans), what enforcement looks like (penalties and liens vs closure), and what the political sensitivities are (taxation vs public safety).

## Second most important concept: authority varies by state

Local licensing power flows from state enabling statutes (or home rule authority), and states differ on whether locals may license at all, what they may charge, and whether the state has preempted the field. North Carolina abolished municipal privilege license taxes in 2015; Arizona centralized transaction privilege tax licensing at the state in 2017; Florida preempted local regulation of home-based businesses in 2021. Never assume a licensing power exists; identify the enabling statute. When advising on a specific jurisdiction and the stakes are real, verify the current statute against an official source, or record it for the client to confirm, since preemption legislation is an active trend.

## Reference files

| File | Covers | Read when |
|---|---|---|
| `references/foundations.md` | Instrument taxonomy in depth, legal authority (home rule vs Dillon's Rule), classification systems (NAICS, statutory classes), terminology | Any foundational or "why is it done this way" question |
| `references/regional-models.md` | State-by-state and regional survey: FL BTR, GA occupation tax, AL, TN, SC, LA, VA BPOL, CA, WA, AZ, NV, TX, Northeast/Midwest, notable cities | Any question naming a state, region, or comparing jurisdictions. This is the centerpiece file |
| `references/lifecycle-operations.md` | Application through renewal, gross receipts reporting, proration, delinquency, enforcement, compliance discovery, who administers the program | Questions about how programs operate day to day |
| `references/related-instruments.md` | Certificates of use/occupancy, DBA/fictitious names, state registrations, regulated-activity licenses, short-term rentals, contractors, mobile vendors, special events | Questions about the broader licensing ecosystem around the general license |

## Answering rules

1. **Identify the state first.** Almost nothing in this domain generalizes nationally. If the state is unknown and matters, ask.
2. **Never assert dollar amounts, rates, thresholds, or deadlines as current** without qualification. License taxes and thresholds change legislatively (Tennessee raised its filing threshold substantially in 2023, for example). Present them as "as of" knowledge and recommend verifying the current statute or ordinance against an official source when the jurisdiction and question warrant it.
3. **Distinguish state vs county vs municipal layers.** Many businesses hold licenses at two or three levels simultaneously (a Florida business may hold both a county and a city BTR; an Alabama business may hold state, county, and municipal licenses).
4. **Watch the terminology trap.** "Occupational license" means a local business tax in historical Florida usage but means professional licensing (cosmetologists, electricians) almost everywhere else. "Privilege license" is a tax in the Southeast. Mirror the jurisdiction's own vocabulary and clarify when ambiguity could mislead.
5. **This reference covers US practice.** If the client is in Canada, or in a US territory such as the US Virgin Islands, say so in your first paragraph, in words like "my domain reference covers US practice": it describes US states and their local governments and does not settle how that client works. Do not apply a US state's rule, a US code edition or a US legal term to it, and ask the client (or the consultant) to confirm the governing law, the code or ordinance in force and who administers the program.
6. This skill is domain knowledge for consultants. Do not turn answers into software configuration specifications unless asked; explain the client's world in the client's terms.
