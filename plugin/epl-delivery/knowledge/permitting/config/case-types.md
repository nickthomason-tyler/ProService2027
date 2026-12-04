# Config: Case Types (Permit Type, Work Class, and Case-Type-Specific Settings)

*Owned by the `permit-casetype` specialist. Tables and columns: `../data-model.md` §1–2, §6.
Read query (named query in the library): `permit-casetype`; audit: `audit-casetype`.*

---

## The model

- **Permit type** = the case type (e.g. *Building (Residential)*). Holds numbering, expiry,
  status defaults, issuance rules, certificate type, valuation flags and CSS switches.
- **Work class** = the kind of work within a type (e.g. *New*, *Addition*, *Repair*). The work
  class row is just a name; the behaviour is on the **type–work class row**, which links one
  workflow template, a main + renewal fee template, internal + online custom field layouts, a
  file set (required documents), online application settings, contact types, cert/license
  requirements and system tasks.

## Settings and where they live

| Setting | Level | Column(s) |
|---|---|---|
| Case number prefix / auto-number | type | `PMPERMITTYPE.PERMITPREFIX`, `PMPERMITTYPE.AUTONUMBER`, `PMPERMITTYPE.USEPREFIXASSUFFIX`, `PMPERMITTYPE.USECASETYPENUMBERING` |
| Expiration | type | `PMPERMITTYPE.DAYSUNTILEXPIRE` (from issue), `PMPERMITTYPE.DAYSUNTILEXPIREFROMLASTINSPECT`, `PMPERMITTYPE.UNLIMITED` |
| Default status (back office / online) | type | `PMPERMITTYPE.DEFAULTPMPERMITSTATUSID`, `PMPERMITTYPE.DEFAULTWEBPMPERMITSTATUSID` |
| Can issue with open invoice / unmet condition | type | `PMPERMITTYPE.ALLOWISSUEOPENINVOICE`, `PMPERMITTYPE.ALLOWISSUEUNSATISFIEDCONDITION` |
| Inspect before issue / with open invoice | type | `PMPERMITTYPE.SCHEDULEINSPECTWITHOUTISSUED`, `PMPERMITTYPE.SCHEDULEINSPECTWITHOPENINVOICE` |
| Certificate (CO / Completion) | type | `PMPERMITTYPE.PMPERMITCERTIFICATETYPEID` |
| Required plan case | type | `PMPERMITTYPE.REQUIREDPLPLANTYPEID`, `PMPERMITTYPE.PLANCOMPLETIONBEFOREISSUE` |
| Valuation / square footage | type | `PMPERMITTYPE.VALUATION`, `PMPERMITTYPE.REQUIREVALUATION`, `PMPERMITTYPE.SQUAREFEET` |
| Apply online (type switch) | type | `PMPERMITTYPE.ALLOWINTERNETSUBMISSION` |
| CSS file uploads / resubmission | type | `PMPERMITTYPE.PMPERMITTYPECSSUPLOADSETTINGTYPEID`, `PMPERMITTYPE.PMPERMITTYPEFILESRESUBMITTYPEID` |
| Apply online (work class) | type–WC | `PMPERMITTYPEWORKCLASS.INTERNETFLAG`, `PMPERMITTYPEWORKCLASS.PMPERMITCAPAPPLICATIONTYPEID` |
| Online review visibility | type–WC | `PMPERMITTYPEWORKCLASS.PLREVIEWITEMCAPVISIBILITYID` |
| Default assignee | type / type–WC | `PMPERMITTYPE.ASSIGNEDUSER`; override `PMPERMITTYPEWORKCLASS.DEFAULTCASEASSIGNEDTO` |
| Required documents | type–WC | `PMPERMITTYPEWORKCLASS.FILESETID` → file set categories |
| Contact types (required / default online) | type–WC | `PMCONTACTTYPEREF` |
| Required certifications / licenses | type + WC | `PMPERMITTYPELICENSETYPE`, `PMPERMITTYPEWORKCLASS.REQUIREALLCERTTYPE` |
| Active | both | `PMPERMITTYPE.ACTIVE`, `PMPERMITTYPEWORKCLASS.ISACTIVE` |

**Online needs both switches:** the permit type's `ALLOWINTERNETSUBMISSION` *and* the work
class's `INTERNETFLAG`, plus an apply type (Review First / Pay First / Simple) and normally an
online custom field layout.

## Inspections, reviews, conditions

- Inspections and plan reviews are **workflow actions** (see `workflow.md`), not case-type
  settings.
- Conditions: no case-type binding found in the schema ⚠ verify in the Admin UI before promising
  condition automation.

## Sandbox examples (energov_prod, 2026-11-02)

- Building/construction: *Building (Residential)* (BLDR, 13 work classes, 57 permits),
  *Building (Non-Residential)* (BLDC, 9), *Demolition*, *Grading*, *Pool (Residential /
  Non-Residential)*, *Sign*, *Certificate of Occupancy*.
- Trade: *Electrical*, *Mechanical*, *Plumbing* — each split Residential / Non-Residential (5–6
  work classes each), spawned as sub-permits by the Building workflows (Create Sub Permit).
- Right-of-way / engineering: *Right-of-Way* (ROW), *\*Public Right-Of-Way* (PROW-),
  *Utility Connection*, *Stormwater*, *Transportation*.
- Run the `permit-inventory` query for the live list.
