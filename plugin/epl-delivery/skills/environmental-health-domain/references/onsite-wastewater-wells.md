# Onsite Wastewater (Septic) and Private Wells

## Regulatory framework

- **No federal permit program exists for either domain.** EPA publishes voluntary guidance for onsite/decentralized wastewater, and the Safe Drinking Water Act covers only public water systems (15+ connections or 25+ people served). Private wells and septic systems are governed by state statutes and regulations, frequently delegated to county or district health departments, and often further modified by local ordinance.
- Consequence: terminology, permit types, setbacks, soil evaluation methods, and system approval lists differ state to state more than in any other EH program. Never generalize specifics across jurisdictions.
- Common state-level structures: a state health or environmental agency writes minimum rules; local health departments administer permitting and can adopt stricter local rules. Some states directly administer permitting in counties without local capacity.

## Onsite wastewater treatment systems (OWTS)

### Terminology

- **OWTS / onsite sewage system / septic system / individual sewage disposal system**: names vary by state; software configuration should mirror local statutory language.
- **Conventional system**: septic tank plus gravity-fed soil absorption field (drainfield, leach field, absorption trenches, nitrification field depending on region).
- **Alternative / advanced systems**: pressure distribution, mounds, sand filters, drip dispersal, aerobic treatment units (ATUs), constructed wetlands. Typically require design by licensed professionals, product approval on a state list, and ongoing operation and maintenance.
- **Site evaluation methods**: percolation ("perc") test vs soil morphology evaluation (profile pits/borings assessing texture, structure, redoximorphic features indicating seasonal high water table). Many states have moved from perc tests to soil morphology; some accept both. Which method the jurisdiction uses shapes the application data model.
- **Key site constraints**: seasonal high water table separation, depth to bedrock/restrictive layer, slope, setbacks (to wells, property lines, surface water, structures), available area for initial and reserve/repair field.
- **Reserve area / repair area**: land reserved for a replacement drainfield; a permitting requirement in many states.

### Lifecycle and permit workflows

1. **Site evaluation / soil test permit or application**: sometimes a separate record type preceding the construction permit.
2. **Construction permit**: design review (engineer, registered sanitarian, or licensed designer depending on state), issuance, validity period.
3. **Installation inspections**: open-trench/pre-cover inspection is standard; some systems require multiple stage inspections.
4. **Final approval / operating permit**: some states issue a separate operating permit, particularly for advanced systems, with renewal cycles and required maintenance contracts.
5. **Operation and maintenance (O&M) programs**: ATUs and other advanced systems commonly require maintenance contracts with reporting; tracking O&M compliance is a growing program area and a common software pain point.
6. **Repair permits**: failing systems trigger repair permitting, often with relaxed standards ("best fix" provisions) when full compliance is physically impossible on the lot.
7. **Abandonment**: proper decommissioning when connecting to sewer.
8. **Failure/complaint response**: surfacing sewage is typically an imminent health hazard with enforcement timelines.
9. **Property transfer / point-of-sale programs**: some jurisdictions require inspection or records review at sale; others run voluntary evaluation programs. A frequent local ordinance layer.

### Licensed/credentialed parties

- Installers/contractors, septage pumpers/haulers (with land application or treatment plant disposal manifesting in some states), site evaluators, designers/engineers, maintenance providers, inspectors for point-of-sale. Many jurisdictions license or register these parties, which means the software often needs contractor licensing record types linked to permits.

## Private wells

### Concepts

- **Well construction permit**: siting review (setbacks from septic systems, property lines, contamination sources), issuance before drilling.
- **Licensed well drillers / pump installers**: state licensing is near-universal; well construction reports/logs are filed with the state or local agency.
- **Construction standards**: casing depth, grouting/sealing of the annular space, wellhead completion (cap, height above grade), pitless adapters. Standards are state-specific.
- **Water quality sampling**: bacteriological (total coliform / E. coli) and nitrate sampling at completion is commonly required before use approval; some jurisdictions require sampling at property transfer. Ongoing sampling of private wells is generally voluntary, which is why many health departments run outreach/subsidized testing programs.
- **Well abandonment / decommissioning**: unused wells must be sealed to protect the aquifer; permits or notification often required.
- **Non-potable and specialty wells**: irrigation, geothermal, monitoring wells may fall under the same or separate permitting.
- **Public vs private line**: if a well serves a threshold population/connection count it becomes a public water system regulated under SDWA (state drinking water program), leaving local EH jurisdiction. Small systems (transient non-community, e.g., a campground well) sit at this boundary and are a common source of jurisdictional confusion.

## Discovery and configuration questions (implementer mode)

1. What statutory terminology does the state use (OWTS vs sewage disposal system, etc.)? Mirror it in record type names.
2. Site evaluation method: perc, soil morphology, or both? What data does the evaluation form capture?
3. Is there a separate site evaluation record preceding the construction permit, or one combined record?
4. Which system types require state product approval, professional design, or operating permits with renewals?
5. Inspection stages per system type (pre-construction, open trench, final) and who performs them (staff vs licensed private inspectors)?
6. Is there an O&M tracking program? Who reports (homeowner, maintenance provider), on what cycle, and what happens on non-compliance?
7. Contractor/pumper/installer licensing: local, state, or both? Does the agency need those records linked to permits?
8. Point-of-sale or property transfer inspection ordinance?
9. Well permitting scope: construction, abandonment, non-potable, geothermal? Any state database reporting for well logs?
10. Sampling requirements tied to permit approval, and how are lab results received (portal, paper, lab integration)?
11. GIS integration expectations: parcel-based records, setback checking, historic system records on parcels (legacy record digitization is a common project driver here).
