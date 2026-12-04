# Runtime: Business & Site Management

*How staff manage business/site records after creation. Distilled for A&D relevance from the
2025.1 EH "Manage Business, Manage Site" User Guide. Cite as `[GUIDE: Manage Business/Site]`.*

---

## What the record holds (tabs)

Summary, Details, Location, Industry Classification, Additional Info, Linked Records, Holds,
Contacts, Fees, Files, Print Documents, Bonds, Tasks, Internal Notes, Object Cases (if
configured), Hazardous Materials (if configured), Inspection Cases, Communication, History. Tabs
display **based on configuration**.

Behaviors that matter for A&D:

- **Business/Site Type cannot be changed** after creation. *(Reinforces the "primary process /
  type locks" theme in `../gotchas.md` — get the type right at intake.)*
- **Last Audit Date has no automation** — manually entered; usable in reports/searches only.
- **Holds** set the record status to *on hold*; depending on configuration a user may have to
  **manually reset status** after removing a hold. Jurisdictions use holds to suspend/cease
  operation for outstanding violations.
- **Additional Info** is where risk-assessment questions often live (e.g., serves raw/sushi,
  shared kitchen) — though risk is more often captured on the operational permit itself.
- **Site Main** contact type is site-specific; the Summary shows the Site Main contact.

## Creating downstream records (Overflow Actions)

From a business/site, staff can **Link** (Business/Site, Code Case, Building Permit) and
**Create**: Business License*, Code Case, Tax Remittance Account*, Inspection, Operational Permit.
(*business-only — not available on site records.) Also **Email Contacts**, **Print all
Operational Permits**, and **Delete** (blocked if the record is in use).

- **Create Operational Permit** here is the recommended intake path (pre-fills Step 1) — see
  `operational-permit-intake.md`.
- **Print all Operational Permits** prints only the *renewed* permits linked to that one
  business/site, and the report must be configured first.

## Inspection Cases vs. one-off inspections

- **Inspection Cases** automatically schedule **recurring** inspections (e.g., annual). Most EH
  jurisdictions attach inspections to the **operational permit**, not the business/site — but
  both are possible.
- One-off inspections can be created directly from a business/site (Create Inspection), but this
  is the exception.

## Object Cases

Objects (grease trap, walk-in cooler, underground tank, water-park features, waste rail cars,
propane tank) attach more often to **sites** than businesses. Requires the Object Association
toggle on the company type. An **EH inspection created for an object case shows on the object's
Linked Records, NOT on the business/site Linked Records.**

## A&D takeaways

- Ask which downstream records the client creates from a business/site — it reveals module scope
  (business licensing, tax, code) beyond EH.
- Confirm the client's **hold** workflow and whether status auto-resets.
- Clarify whether inspections attach to permits (typical) or to business/site/objects.
