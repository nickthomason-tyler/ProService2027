# Runtime: Operational Permit Intake (Add Business / Site / Operational Permit)

*How EH records are created at runtime. Distilled for A&D relevance from the 2025.1 EH "Add
Operational Permit" User Guide. Cite as `[GUIDE: Add Operational Permit]`. This is runtime usage,
not configuration — for the config side see `../data-model.md` and `../build-sequence.md`.*

---

## The four components and the one-to-many rule

EH is built on: **Business record**, **Site record**, **Operational Permit**, and **EH
Inspections**. An operational permit **must be attached to a business or a site**. It is a
**one-to-many** relationship — a single business/site can hold many operational permits
(restaurant, bar, pool, elevator, septic, etc.). *(A&D impact: when scoping, ask how many
permits a typical business/site holds — it shapes how the client works day to day.)*

## Business vs. Site — the runtime distinction

- **Business** = an entity (restaurant, hotel, rec center). Can create operational permits, code
  cases, tax remittance accounts, business licenses, inspections.
- **Site** = a location not necessarily tied to a business (septic tank, underground storage
  tank, severe-weather shelter, hazmat container, dog kennels). Can create operational permits,
  code cases, inspections — **not** business licenses or tax remittance accounts.
- **Site Main** is a contact system type specific to sites, configured in the Business License
  Contact Types app. *(A&D: confirm whether the client regulates location-based things that
  should be Sites rather than Businesses — pools on public land, septic, storage tanks.)*

## The intake flow (same step pattern for Business, Site, and Operational Permit)

Steps: **Business/Site → Location → Additional Info → Contacts → Files → Fees → Confirm**. The
operational permit adds a **Business/Site** copy step first and an **Operational Permit** detail
step.

Discovery-relevant behaviors in each step:

- **Business/Site details:** Business Type (Corporation/LLC/etc.) and Site Type drive downstream
  behavior and are jurisdiction-configured. Status may auto-populate from the type. District,
  DBA, TIN, Industry Classification (often required for business, rarely used for sites).
- **Location:** address / parcel / **feature (spatial collection)** searches against the GIS map.
  Features let you base a record on a route/area with no address (food-cart route, parade route).
  **⚠ Features do NOT copy from a business/site onto an operational permit** — they must be
  re-added on the permit. Parcel owner can be linked as a contact.
- **Additional Info:** jurisdiction-configured custom-field tabs (e.g., License Info, Operational
  Risk, Food Facility, Hood & Exhaust). Used to compute fees, drive reports/searches, and
  **assess risk** (which determines inspection frequency). *(A&D: this is where risk-assessment
  questions live — capture which tab and which fields feed risk.)*
- **Contacts:** contact types are configurable and can be **required** (red-bordered card). At
  least one billing contact is required if the record has fees. Professional-license-validated
  contacts (e.g., Certified Food Manager) are searched here.
- **Files:** standard **Attachments** vs. **Review Files (eReviews)**. eReviews for operational
  permits is available **2024.1+**; if Bluebeam is used, eReview files must be PDF. "Available
  Online" attachment group controls Civic Access visibility.
- **Fees:** populate from the permit type/work class and Additional Info inputs; can be adjusted
  (with reason), deleted (with reason), or manually added based on configuration.

## Operational Permit detail step — key fields

- **Operational Permit Type** (locked after creation) and **Classification** (= work class;
  changeable in Manage OP *only before the workflow starts*, if the role allows).
- **Risk rating** — displays if configured. Drives how many inspections per year and works with
  inspection-case recurrence: **the next inspection is scheduled when the inspection type's
  recurrence risk matches the permit's risk.** *(Ties directly to the risk-alignment gotcha in
  `../gotchas.md`.)*
- **Assigned To / Issued By**, District (may come from GeoRules), Status, Application Date,
  Operational Permit Year.
- **Account / Linked Account Balance fields are NOT currently in use for operational permits.**

## Object association & hazardous materials

Object Cases and Hazardous Materials tabs appear only if an administrator toggles **Allow Object
Association** and **Hazardous Materials** on the Business Company Type. *(A&D: if the client has
grease traps, tanks, walk-in coolers, water-park features, etc., they likely need Object
Association turned on.)*

## A&D takeaways

- Confirm the Business vs. Site split early — it drives company-type configuration.
- Capture where **risk** is assessed (which Additional Info tab/fields) because it feeds
  inspection frequency.
- Note the **feature-not-copied-to-permit** behavior if the client uses spatial collections.
- eReviews / Object Association / Hazmat are opt-in toggles — scope them explicitly.
