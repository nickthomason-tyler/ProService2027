# Config: Custom Fields & Layouts

*How custom data capture is configured. Distilled from the Custom Fields Setup Guide (2022). Cite
as `[GUIDE: Custom Fields]`. Grounds discovery items #37 (custom fields internal/online) and #38
(required renewal fields); custom fields also feed fees (`fees.md`) and automation
(`../integrations/io-automation.md`).*

---

## What custom fields do

Custom fields collect data not captured by standard fields. Users see them on the **Additional
Info** tab of a case (also on business, site, contact, inspection, inspection case, project, tax
account, parcel; and on activities/hearings/meetings). They are:
- **Searchable** in Advanced Search.
- **Reusable** across more than one layout.
- Usable on **documents and reports**.
- Able to **trigger fees** — **but only** custom fields on the **Additional Info tab of cases**,
  not those on activities/hearings/meetings.
- Usable in **IO/IAA automation** — again only Additional Info-tab case fields.

*(A&D: this is why "where is risk captured?" matters — a risk custom field on the OP Additional
Info tab can drive both fees and automation; the same field on an activity cannot.)*

## Configuration model

1. **Create a Custom Field Layout** — Name (match the case type), Module, canvas Width/Height.
2. **Add Tab Controls** — 2–8 tabs per layout (best practice ≥2); tabs group fields and carry to
   Civic Access. Add tabs before fields.
3. **Add fields** to tabs — field types include Text Box, Combo Box (dropdown, template-backed),
   etc. Prefer dropdown-backed fields where values feed fees/automation (free-text is fragile).
4. **Attach the layout** to a module type (e.g., in the work class: Custom Field Layout + Online
   Custom Field Layout — see `../data-model.md`).

## Internal vs. online layouts

A work class carries both an internal **Custom Field Layout** and an **Online Custom Field
Layout** (Civic Access). *(A&D #37: decide which fields are internal-only vs. shown to online
applicants; tab grouping affects the online UX.)*

## Required renewal fields (#38)

Custom fields can be flagged to **carry to renewal and require update** (Required Renewal Fields
on the permit — see `../data-model.md`). *(A&D: identify which captured data must be re-confirmed
each renewal cycle.)*

## A&D takeaways

- Inventory custom fields per program and split internal vs. online.
- Flag which fields **drive fees or automation** — those must live on the Additional Info tab as
  dropdown-backed fields.
- Identify **required-at-renewal** fields.
