# Permitting Data Model (EPL / EnerGov)

*Verified against the `energov_prod` demo sandbox (SQL Server 2019) on 2026-11-02 from
`sys.foreign_keys`, `INFORMATION_SCHEMA` and the `PermitModuleConfiguration` SSRS report joins.
Tag facts from here as `[KB: data-model.md]`; re-verify columns with
`INFORMATION_SCHEMA.COLUMNS` before relying on anything not listed.*

---

## 1. The spine: permit type × work class

```
PMPERMITTYPE ──< PMPERMITTYPEWORKCLASS >── PMPERMITWORKCLASS
                    │  (surrogate key PMPERMITTYPEWORKCLASSID)
                    ├── WFTEMPLATEID ............ WFTEMPLATE          (NOT NULL)
                    ├── CAFEETEMPLATEID ......... CAFEETEMPLATE       (main fees)
                    ├── RENEWALFEETEMPLATEID .... CAFEETEMPLATE       (renewal fees)
                    ├── CUSTOMFIELDLAYOUTID ..... CUSTOMFIELDLAYOUT   (internal)
                    ├── ONLINECUSTOMFIELDLAYOUTID CUSTOMFIELDLAYOUT   (Civic Access)
                    ├── FILESETID ............... FILESET → FILESETFILECATEGORY → ERPROJECTFILECATEGORY
                    ├── PMPERMITCAPAPPLICATIONTYPEID, PLREVIEWITEMCAPVISIBILITYID, DEFAULTCASEASSIGNEDTO
                    └──< PMCONTACTTYPEREF (OBJTYPEID = PMPERMITTYPEWORKCLASSID) , SYSTEMTASKTYPEWORKCLASS
```

- A **work class** (`PMPERMITWORKCLASS`) is just a name; everything that makes it behave lives on
  the **type–work class row** (`PMPERMITTYPEWORKCLASS`). The same work class (e.g. "New") is
  reused by many permit types.
- `PMPERMITTYPEWORKCLASS.WFTEMPLATEID` is NOT NULL — every work class carries a workflow
  template, even if it is a step-less "Blank" template.
- Templates and layouts are routinely **shared** across type–work classes (sandbox: 25 workflow
  templates, 21 fee templates and 25 custom field layouts are each used by more than one row).
  Changing a shared template changes every case type that uses it.

### Key-mismatch traps

| Table | Keys on | Note |
|---|---|---|
| `PMCONTACTTYPEREF` | `PMCONTACTTYPEREF.OBJTYPEID` = `PMPERMITTYPEWORKCLASS.PMPERMITTYPEWORKCLASSID`; `PMCONTACTTYPEREF.OBJCLASSID` = work class id | No FK; generic object columns |
| `PMPERMITTYPELICENSETYPE` | `PMPERMITTYPELICENSETYPE.PMPERMITTYPEID` + `PMPERMITTYPELICENSETYPE.PMPERMITWORKCLASSID` | **Not** the surrogate key |
| `SYSTEMTASKTYPEWORKCLASS` | `SYSTEMTASKTYPEWORKCLASS.PMPERMITTYPEWORKCLASSID` | FK enforced |
| `PMPERMITTYPEILLICTYPE` | all three ids | FK enforced |

## 2. Permit type header (`PMPERMITTYPE`)

| Concern | Columns |
|---|---|
| Identity / grouping | `PMPERMITTYPE.NAME`, `PMPERMITTYPE.ACTIVE`, `PMPERMITTYPE.PMPERMITGROUPID`, `PMPERMITTYPE.PMPERMITTYPEGROUPID`, `PMPERMITTYPE.COMMERCIAL`, `PMPERMITTYPE.RESIDENTIAL` |
| Numbering | `PMPERMITTYPE.AUTONUMBER`, `PMPERMITTYPE.PERMITPREFIX`, `PMPERMITTYPE.USEPREFIXASSUFFIX`, `PMPERMITTYPE.USECASETYPENUMBERING`, `PMPERMITTYPE.LASTNUMBER`, `PMPERMITTYPE.COPREFIX` |
| Expiry | `PMPERMITTYPE.DAYSUNTILEXPIRE`, `PMPERMITTYPE.UNLIMITED`, `PMPERMITTYPE.DAYSUNTILEXPIREFROMLASTINSPECT` |
| Status defaults | `PMPERMITTYPE.DEFAULTPMPERMITSTATUSID`, `PMPERMITTYPE.DEFAULTWEBPMPERMITSTATUSID` → `PMPERMITSTATUS` |
| Issuance rules | `PMPERMITTYPE.ALLOWISSUEOPENINVOICE`, `PMPERMITTYPE.ALLOWISSUEUNSATISFIEDCONDITION`, `PMPERMITTYPE.SCHEDULEINSPECTWITHOUTISSUED`, `PMPERMITTYPE.SCHEDULEINSPECTWITHOPENINVOICE`, `PMPERMITTYPE.REQUIREDPLPLANTYPEID`, `PMPERMITTYPE.PLANCOMPLETIONBEFOREISSUE` |
| Certificates | `PMPERMITTYPE.PMPERMITCERTIFICATETYPEID` (1 None, 2 CO, 3 Completion), `PMPERMITTYPE.AUTOCREATEFOWHENCOISSUED` |
| Valuation | `PMPERMITTYPE.VALUATION`, `PMPERMITTYPE.REQUIREVALUATION`, `PMPERMITTYPE.SQUAREFEET` |
| Citizen Self Service | `PMPERMITTYPE.ALLOWINTERNETSUBMISSION`, `PMPERMITTYPE.PMPERMITTYPECSSUPLOADSETTINGTYPEID`, `PMPERMITTYPE.PMPERMITTYPEFILESRESUBMITTYPEID`, `PMPERMITTYPE.ALLOWRESUBMISSIONADDITIONALFILES` |
| Reports | `PMPERMITTYPE.REPORTNAME`, `PMPERMITTYPE.PERMITCARDREPORTNAME`, `PMPERMITTYPE.COREPORTNAME`, `PMPERMITTYPE.COCREPORTNAME` |
| App-maintained | `PMPERMITTYPE.LASTCHANGEDBY` (→ `USERS.SUSERGUID`), `PMPERMITTYPE.LASTCHANGEDON`, `PMPERMITTYPE.ROWVERSION` (an **int** counter, not a SQL `rowversion`) |

Online (CSS) per work class: `PMPERMITTYPEWORKCLASS.INTERNETFLAG`,
`PMPERMITTYPEWORKCLASS.PMPERMITCAPAPPLICATIONTYPEID` (1 Review First, 2 Pay First, 3 Simple,
0 none), `PMPERMITTYPEWORKCLASS.ONLINECUSTOMFIELDLAYOUTID`,
`PMPERMITTYPEWORKCLASS.ISCAPADDRESSREQUIRED`, `PMPERMITTYPEWORKCLASS.PLREVIEWITEMCAPVISIBILITYID`.

## 3. Workflow (shared library + template references)

```
WFTEMPLATE (WFENTITYID 1 = Permit Management)
  └──< WFTEMPLATESTEP (PRIORITYORDER, SORTORDER, AUTOFILL) >── WFSTEP     (shared library row)
          └──< WFTEMPLATESTEPACTION (PRIORITYORDER, SORTORDER, AUTOFILL, AUTORECEIVE, INSPECTIONSET)
                   >── WFACTION (shared library row; WFACTIONTYPEID + one sub-record FK)
```

- `WFSTEP` and `WFACTION` are **library rows reused across templates** (sandbox: 38 steps and
  169 actions are used more than once). A template "owns" only its `WFTEMPLATESTEP` /
  `WFTEMPLATESTEPACTION` rows. **Editing a step or action edits it everywhere.**
- The action's sub-record is chosen by `WFACTION.WFACTIONTYPEID`:

| Id | Action type | Sub-record column |
|---|---|---|
| 1 | Receive Submittal | `WFACTION.PLSUBMITTALTYPEID` → `PLSUBMITTALTYPEITEMREVIEWTYPEX` → `PLITEMREVIEWTYPE` (the reviews) |
| 2 / 3 | Hold Meeting / Hearing | `WFACTION.MEETINGTYPEID` / `WFACTION.HEARINGTYPEID` |
| 5 | Generic Action | — |
| 6 | Inspection | `WFACTION.IMINSPECTIONTYPEID` → `IMINSPECTIONTYPE` |
| 7 | Create Plan Case | `WFACTION.PLPLANTYPEID`, `WFACTION.PLPLANWORKCLASSID` |
| 8 | Create Sub Permit | `WFACTION.PMPERMITTYPEID`, `WFACTION.PMPERMITWORKCLASSID` |
| 11 | Permit Activity | `WFACTION.PMPERMITACTIVITYTYPEID` |
| 13 | Create Report | `WFACTION.RPTREPORTID` → `RPTREPORT.REPORTNAME` |
| 15 | Task | `WFACTION.TASKTYPEID` |
| 20 | Assess Fees | `WFACTION.CAFEETEMPLATEID` (NULL = use the work class template), `WFACTION.COMPUTEFEEACTIONTYPEID` → `WFACTIONSYSTEMTYPE` (Compute Fees On) |
| 21 / 22 / 23 / 24 | Object / Code case, Work Order, Business License | `WFACTION.OMOBJECTTYPEID` / `WFACTION.CMCASETYPEID` / `WFACTION.WKOTYPENAME` (stored text) / `WFACTION.BLLICENSETYPEID` |

Others: 4 Stop Workflow, 9 Violation, 10 Plan Activity, 12 Code Activity, 14 License Activity,
17 Professional License Activity, 18/19 Exam. Completion: `WFACTION.WORKFLOWCOMPLETETYPEID`
(1 Manual, 2 Automatic, 3 Both). Step types: `WFSTEP.WFSTEPTYPEID` → `WFSTEPTYPE`.

**Inspections and reviews are attached to a case type through workflow actions** (types 6 and 1),
not through a direct type → inspection table.

## 4. Fees (shared library + template references)

```
CAFEETEMPLATE (CAENTITYID 1 = Permit)
  └──< CAFEETEMPLATEFEE (FEEORDER, FEEPRIORITY, FEENAME, ISMANUAL, ISHIDDEN, ISONLINE, ISDISABLE, CAEXPRESSIONID, CACONDITIONGROUPID)
          ├──< CAFEETEMPLATEFEEINPUT (CAFEETEMPLATEINPUTTYPEID: 1 Property, 2 CustomField, 3 Fee, 4 Total, 5 FeeVariable)
          └──> CAFEE (shared; CACOMPUTATIONTYPEID: 1 Calculated, 2 Percentage, 3 Fixed, 4 Adjustable, 5 Late)
                 ├──< CAFEESETUP (AMOUNT, COMPUTATIONVALUE, MIN/MAX, rounding, proration; CASCHEDULEID → CASCHEDULE date window)
                 └──< CAFEEGLACCOUNTXREF (per CAPAYMENTMETHODID: DEBIT/CREDIT GLACCOUNTID, PERCENTAGE)
```

- `CAFEE` rows are shared (sandbox: 55 fees sit on more than one template). The template-level
  name `CAFEETEMPLATEFEE.FEENAME` can differ from `CAFEE.NAME`.
- Current amount = the `CAFEESETUP` row whose `CASCHEDULE` window covers today, else the
  unscheduled row (`CAFEESETUP.CASCHEDULEID` NULL).
- **The rate is in `CAFEESETUP.AMOUNT` for every fee type** (Fixed = the amount, Percentage = the
  percent, Calculated = the per-unit rate). `CAFEESETUP.COMPUTATIONVALUE` is the **"per N"
  divisor** (1 on 22 of 23 Percentage setups; e.g. $15 per 10 units), labelled by
  `CAFEESETUP.COMPUTATIONVALUENAME` ("Per Hour"). Bounds: `CAFEESETUP.MINIMUMAMOUNT` /
  `CAFEESETUP.MAXIMUMAMOUNT`. Derived fees read other fees via `CAFEETEMPLATEFEEINPUT` (input type 3).
- **Whether a template fee fires** can depend on `CAFEETEMPLATEFEE.CACONDITIONGROUPID` →
  `CACONDITIONGROUP` (`CACONDITIONGROUP.ISORGROUP`, nested via `CACONDITIONGROUP.PARENTCONDITIONGROUPID`) →
  `CACONDITION` (`CACONDITION.OPERANDVALUE`, `CACONDITION.OPERATORID`, `CACONDITION.COMPAREEXPRESSIONID`).
  Shared templates use this to split e.g. Residential vs Non-Residential fees. No operator lookup
  table was found — `OPERATORID` 1 appears to mean "equals" ⚠ verify.
- `CAFEE.ARDEBITACCOUNTID` / `CAFEE.ARCREDITACCOUNTID` are AR accounts, separate from the
  per-payment-method GL distribution.

## 5. Custom fields (layout-owned controls + one value column per field)

```
CUSTOMFIELDLAYOUT (CUSTOMFIELDMODULEID 2 = Permit Management)
  └──< CUSTOMFIELDOBJECT (control on the canvas: FKCUSTOMFIELDLAYOUTCONTROLTYPE, FKGPARENTCONTROL, IPOSITION, SLABEL, BISREQUIRED, ISACTIVE)
          └──> CUSTOMFIELD (FKICUSTOMFIELDTYPE, SFIELDNAME, SCUSTOMFIELD, BISPICKLIST)
                  └──< CUSTOMFIELDPICKLIST ──< CUSTOMFIELDPICKLISTITEM
```

- Control types (`CUSTOMFIELDLAYOUTCONTROLTYPE`): 0 GroupBox, 1 TextBox, 2 ComboBox, 3 CheckBox,
  4 TabControl, **5 TabItem**, 6 Label, 7 Image, 8 Hyperlink, 9 Worksheet, 10 Table. Tabs,
  labels and group boxes are also `CUSTOMFIELD` rows; only data controls hold values.
- A field's owning tab is found by walking `CUSTOMFIELDOBJECT.FKGPARENTCONTROL` up to a TabItem.
- Field data types (`CUSTOMFIELDTYPE`): 1 Number, 2 Currency, 3 Date, 4 Whole Number, 5 Text,
  6 Memo.
- **Every field is placed on exactly one layout** (sandbox: 0 fields shared).
- **Values are stored one column per field** in `CUSTOMSAVERPERMITMANAGEMENT*` tables (318
  columns in the base table). The column is named after **`CUSTOMFIELD.SFIELDNAME`** (the
  storage code, e.g. `NumberofGallons`; 4,992 of 5,158 permit data fields match) — **not**
  `CUSTOMFIELD.SCUSTOMFIELD`, which is the display name ("Number of Gallons"). The application
  adds that column (DDL) when a field is created — see `gotchas.md`.
- `SFIELDNAME` is **not unique** across layouts: fields on different layouts that share a name
  share the storage column. Fee inputs of type 2 reference a field by
  `CAFEETEMPLATEFEEINPUT.INPUTVALUE` = `CUSTOMFIELD.SFIELDNAME`.

## 6. Required documents, contacts, licenses, statuses

- **Documents:** `PMPERMITTYPEWORKCLASS.FILESETID` → `FILESETFILECATEGORY` (`FILESETFILECATEGORY.ISREQUIRED`,
  `FILESETFILECATEGORY.NUMBEROFFILESALLOWED`, `FILESETFILECATEGORY.REQUIREDIGITALSIGNATURE`) →
  `ERPROJECTFILECATEGORY` (`ERPROJECTFILECATEGORY.ALLOWEDFILETYPES`). `ATTACHMENTREQFILEREF` is
  **not** keyed to permit types in this instance.
- **Contacts:** `PMCONTACTTYPEREF` (`PMCONTACTTYPEREF.ISREQUIRED`, `PMCONTACTTYPEREF.ISDEFAULTONLINECONTACTTYPE`) → `LANDMANAGEMENTCONTACTTYPE`.
- **Certifications / licenses:** `PMPERMITTYPELICENSETYPE` → `COLICENSECERTIFICATIONTYPE` — one
  list; nothing distinguishes a "certification" from a "professional license".
- **Statuses:** `PMPERMITSTATUS` with behaviour flags `PMPERMITSTATUS.ISSUEDFLAG`,
  `PMPERMITSTATUS.COMPLETEDFLAG`, `PMPERMITSTATUS.HOLDFLAG`, `PMPERMITSTATUS.CANCELLEDFLAG`, `PMPERMITSTATUS.FAILUREFLAG`, `PMPERMITSTATUS.ISACTIVE`.
- **Conditions:** `CONDITIONLIBRARY` / `CONDITIONCATEGORY` hold the library; no permit-type link was
  found in the schema ⚠ verify where (if anywhere) conditions are bound to a case type.

## 7. Triggers and constraints (matters for writes)

- 286 foreign keys and 181 triggers exist on the PM/WF/CA/CUSTOMFIELD tables. Every core
  configuration table has `TG_<TABLE>_INSERT/UPDATE/DELETE` audit/history triggers;
  `WFACTION` also has `TG_WFACTION_INSERT_FK_BLLICENSE_TYPE_CLASS`.
- `LASTCHANGEDBY` is FK'd to `USERS.SUSERGUID` on several tables and NOT NULL on some
  (`CAFEETEMPLATE.LASTCHANGEDBY`, `CAFEESETUP.LASTCHANGEDBY`).
