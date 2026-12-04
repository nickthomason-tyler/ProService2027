# GIS & GeoRules

*How EPL integrates with the jurisdiction's GIS and automates location-based data/decisions.
Distilled from the GIS Setup Guide (2022) and Geo Rules Setup Guide (2022). Cite as
`[GUIDE: GIS Setup]`, `[GUIDE: Geo Rules]`. Grounds the location-model discovery items
(#11.2 features, #47.2 GeoRules) and the risk/district/zone behaviors referenced in `runtime/`.*

---

## GIS integration model (what to scope, not how to deploy)

EPL consumes the jurisdiction's **ArcGIS** services. Two service types:
- **Feature Service** — editable; EPL can **write back** to layers.
- **Map Service** — read-only; EPL consumes the map but does not write to it.

Setup order (`[GIS Setup]`): GIS Settings → GIS Map → Mobile Settings → **Live Link** → Feature
Classes → GIS Feature Settings → search/geocode → Map Layers → Civic Access → GeoQueries/
GeoRules → Mailing Templates → Address Setup → **Zone Settings (optional)**.

Deep ArcGIS deployment (layer schemas, ESRI compatibility, Live Link) is the **GIS Deployment
Guidelines** — a specialist/prereq task, usually owned by the client's GIS team. *(A&D: confirm
GIS exists and who owns it; if there's no GIS service, features/districts/zones/parcel-owner
linking are not available.)*

## What GIS enables in EH (the A&D-relevant capabilities)

- **Addresses / Parcels / Features** on the Location step (see `runtime/operational-permit-
  intake.md`). Parcel owner can auto-link as a contact.
- **Districts** auto-populated on a case (via a District Mapping GeoRule).
- **Zones** auto-populated on the Zones tab (Zone Mapping GeoRule).
- **Inspection Zones / Zone Inspector Mapping** — route inspections to the inspector for a
  geographic area. **Zone Reviewer Mapping** assigns reviews by zone (used by Review
  Management's GIS assignment — not for OPs).
- **GIS Mailing Templates** — location-based mailings (e.g., notify property owners within a
  buffer).

## GeoRules — location-based automation

GeoRules run **after a parcel/address is added** to a case and can: populate standard/required
fields (district, zone), insert data into **custom fields** (e.g., acreage), display an **alert**,
**block** a case, or **insert a workflow step/action**. Built from three pieces plus an IO:

1. **GeoQuery** — the spatial query: a source **Feature Class** (usually parcel) + attribute, a
   **Returned Feature Class**, and a **Query Type** (usually *Intersects*; *Within*/*Contains*
   for containment). Optional **buffering** to absorb GIS misalignment (negative shape buffer,
   e.g. -1 to -2 esriFeet, to shrink a parcel).
2. **GeoRule** — wizard offers **District Mapping**, **Zone Mapping**, or **Custom**. A rule is
   **specific to one module** (create one per module). Creating a *district* rule auto-creates it
   for every district-using module. Custom rules define **Process Type** + **Field Mapping**
   (with optional **Translations** when GIS values aren't 1:1 with EPL values).
3. **Intelligent Object (IO)** — **required to fire any GeoRule** (see `../integrations/io-
   automation.md`). Evaluated only when Work Class, Parcel, Address, or a GIS Feature changes.

### Process Types (what a GeoRule does when the query returns data)

| Process Type | Effect |
|---|---|
| **Alert** | Popup message to the user (flood zone, noise abatement, etc.) |
| **Block** | Prevents progress — no status change, no payment, no workflow (Block with Override: override non-functional) |
| **Field Mapping** | Populates a standard or custom field with GIS data |
| **Zone Mapping** | Populates the Zones tab (uses Zone code from Zone Setup) |
| **Required Step / Required Action** | Inserts a hidden step/action into the workflow (must be autofill+hidden; pair on same rule, step lower priority than action) |
| Add Item Review / Associate Impact Case | Reviews / impact areas (not EH-OP relevant) |

Operators: `= <> < <= > >= anything buffer-has-data buffer-is-empty`. Multi-Return options:
Blank (user picks), Contains, True/False, MultiSelect, Combine.

### ⚠ GeoRule gotchas for A&D

- **An IO must be configured or the GeoRule cannot fire.** No IO = no automation.
- **Client-side GeoRules do NOT run on Civic Access (online) submissions** — only back-office.
  *(If online apply is in scope, plan server/post-process IOs for anything that must fire online.)*
- Keep ≤ 5 GeoRules per IO (troubleshooting).
- If a Post-Process IO affects workflow, **Workflow Post Processing must be enabled in Windows
  Service Task Settings** (ties to the recurrence/service-task theme in `../gotchas.md`).

## A&D takeaways

- Confirm the client has a GIS service and which team owns it; scope GIS as a prerequisite.
- Decide what should auto-populate from GIS: **districts, zones, risk-adjacent custom fields,
  parcel owner**. Each is a GeoRule (+IO) to build.
- If risk or inspection routing depends on geography, plan **Inspection Zones / Zone Inspector
  Mapping**.
- Flag the **online (Civic Access) client-side GeoRule limitation** whenever online apply is in
  scope.
