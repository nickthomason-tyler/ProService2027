# EH Data Model — Objects and How They Depend on One Another

*Source of record for how Environmental Health is assembled in Tyler EPL (EnerGov). Grounded in
the EPL 2024 Environmental Health Setup Guide and the live `energov_prod` data model. Cite this
file (`data-model.md`) and the named DB table when answering.*

---

## The mental model

Environmental Health in EPL is assembled from **four record types**, built bottom-up:

```
BUSINESS / SITE            (the regulated entity — who / where)
   └── OPERATIONAL PERMIT  (authorization to operate — configured as a "Business License Type")
          └── WORK CLASS   (sub-variety; carries workflow, fee template, cycle)
                 └── INSPECTION       (recurring compliance check)
                        └── VIOLATION LIBRARY   (what inspectors cite against)
```

## Vocabulary that trips up new consultants

| Term | What it actually is |
|---|---|
| **Operational Permit** | Not its own setup app. It is a **Business License Type** whose *Primary Business Process* = **Operational Permit**. |
| **Work Class** | The sub-type of a permit (e.g., Food → Full Service, Grocery, Food Truck). Carries the workflow, fee template, and cycle. |
| **Business vs. Site** | A *business* is an entity (a restaurant). A *site* is a location not necessarily tied to a business (a septic tank, a public pool on city land). Both can hold operational permits. |
| **Violation Library** | The scored/unscored checklist of citable items an inspector uses. Linked to an inspection type. |
| **Risk Type** | A tier (1–4, or Low/Med/High) that maps to an inspection **frequency**. |

---

## Object reference — the data behind each object

### Operational Permit (Business License Type) — `BLLICENSETYPE`

**Details tab** *(⚠ Primary Business Process locks after first save — see gotchas.md)*
- Name, Prefix, Description
- **Primary Business Process = Operational Permit**
- Default Status / Default Renew Status / Online Apply Status / Online Renew Status
- Default Case Assigned To
- Toggles: Active · Is Renewable · Allow Online Application · Allow Online Renewal · Allow
  Renewal for Inactive Type/Class · Allow Object Association · Hazardous Materials
  *(California-only functionality today)*

Key columns: `NAME`, `PREFIX`, `ACTIVE`, `ISRENEWABLE`, `ALLOWINTERNETSUBMISSION`,
`CANRENEWONLINE`, `ISENABLERISK`, `DEFAULTSTATUSID`, `DEFAULTRENEWSTATUSID`,
`DEFAULTCASEASSIGNEDTO`, `ALLOWHAZARDOUSMATERIALS`.

**Work Classes tab** — `BLLICENSETYPECLASS` (at least one required)
- Work Class name, Active
- Default Assigned To
- **Cycle Name** (recurrence) — `LICENSECYCLEID`
- **Initial Workflow (required)** — `WFTEMPLATEID` (NOT NULL), Renewal Workflow —
  `WFTEMPLATERENEWALID`
- Custom Field Layout — `CUSTOMFIELDLAYOUTID` (+ online layout)
- **Fee Template** — `CAFEETEMPLATEID`
- Apply Online (`INTERNETFLAG`) + Online Apply Type; Renew Online (`CANRENEWONLINE`) + Online
  Renew Type
- CAP Address Required
- Early Renewal Buffer Days (`RENEWALDAYSPRIORTOEXPIRE`); Post-Expiration Renewal Buffer Days
  (`POSTEXPIRATIONRENEWALBUFFERDAYS`)

The work class NAME lives on the joined `BLLICENSECLASS` table, not on `BLLICENSETYPECLASS`.

**Other tabs**
- **Allowed Activity Types** — actions users can log on the case
- **Contact Types** — per work class; Required / Default Online toggles
- **Professional License Types** — validates a contact holds a required active license
- **License Rules** — Enable Risk + Risk Types; retain license number; renewal date behavior;
  auto-invoice; skip payment *(note: Receipts/Business Type Code settings are non-functional for
  operational permits)*
- **Required Renewal Fields** — custom fields carried to renewal, update-required flags
- **Online File Types** — attachments required in Civic Access

### Violation Library — `HIVIOLATIONLIBRARY`
- `NAME`, Description
- **Scoring Method** — `HISCORINGMETHODID`, resolved via `HISCORINGMETHOD`:
  `1 = Code Reference` · `2 = Demerit` · `3 = No Scoring` · `4 = Violation Item`
- `INITIALSCORE` (for scored libraries)
- Color ratings / hide ratings
- **Violation Items** (`HIVIOLATIONITEM`): item text, code reference, **point value**,
  **critical flag**, correct-by days, severity, category
- **Ratings** (`HIVIOLATIONLIBRARYRATING`): score bands → rating labels (A/B/C, Pass/Fail,
  colors)
- Enforcement actions, corrective actions, predefined comments (xref tables)

### Inspection Type — `IMINSPECTIONTYPE`
- `NAME`, `PREFIX`, Department, Estimated Minutes, Priority
- **Enable Risk** (`ISENABLERISK`) — must match permit risk values for scheduling to fire
- **Recurrence** (`RECURRENCEID`) — frequency
- **Violation Library** link (`HIVIOLATIONLIBRARYID`)
- Checklist, scoring config (average scoring, critical-flag rating, score override)
- Reinspection wait time, default inspector, default report
- Custom field layouts (internal + online), mobile report, GIS zone

### Business Company Type
- Primary Business Process = **Business** or **Site** *(locks after save — see gotchas.md)*
- Contact Types, Online File Types, Object Association, Hazardous Materials

### Fees & Fee Templates — `FEFEE`, `CAFEETEMPLATE`
- Individual fees: amount, calc method (flat / formula / quantity / valuation / sq-ft / unit),
  GL account
- Templates bundle fees per permit/work class; discounts; prorate dates; fee inputs
- Template columns: `CAFEETEMPLATENAME`, `CAFEETEMPLATEDESCRIPTION`

### Recurrences — `RECURRENCE` / `LICENSECYCLE`
For **operational permits**, choose Recurrence Type:
- **Renewal Cycle** — how long the permit is valid / when it expires *(the functional one)*
- **Invoice Deadline** — stores a date only; no auto-population (use for automation/reports)
- **Renewal Deadline** — stores a date only; no auto-population

Frequency: Daily / Weekly / Monthly / Yearly, with "every N from [Actual Renewal / Renewal
Deadline / License Expiration] date".
