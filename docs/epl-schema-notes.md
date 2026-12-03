# EPL schema notes

Facts about the EPL database that this repo relies on. A fact goes here only with the query that proved it and the date it was proven. Phase 12 replays these queries as a schema drift check. Server names, login names, passwords and setting values that hold addresses are never recorded here.

All facts below were proven on 2026-12-01 against the Echo sandbox, through the read-only query path (`docs/evidence/phase-0/query-log.md`). Query ids refer to the files in `docs/evidence/phase-0/proving-queries/`:

| File | Query ids |
| --- | --- |
| `00-environment.sql` | ENV-1 to ENV-3 |
| `01-permit-type.sql` | PT-1 to PT-4 |
| `02-custom-field.sql` | CF-1 to CF-5 |
| `03-workflow.sql` | WF-1 to WF-5 |
| `04-fee.sql` | FE-1 to FE-4 |
| `05-inspection-type.sql` | IN-1 to IN-4 |
| `06-review-type.sql` | RV-1 to RV-4 |
| `07-procedures.sql` | PR-1 to PR-3 |
| `08-follow-ups.sql` | FU-1 to FU-7 |
| `09-release.sql` | REL-1, REL-2 |
| `phase-9/proving-queries/10-setup-rules.sql` | SR-1 to SR-9 (Phase 9, baseline sandbox) |

In each object kind file, query 1 lists columns, 2 primary keys, 3 declared foreign keys and 4 triggers.

## Environment

- Database engine: SQL Server 15.0.4470.1, RTM, Developer Edition (64-bit), that is SQL Server 2019. Database name `energov_prod`. [ENV-1]
- EnerGov release: 2026.1.1.17, applied 2026-07-21. The previous release was 2025.3.1.18, applied 2026-01-09. [REL-1, REL-2]
- The release is recorded in two places that agree: `RELEASEHISTORY` (`VERSIONCHANGEDTO`, `CHANGEDATE`, one row per upgrade since 2011) and the setting `EnerGovEnterpriseServerBuild`. [FU-1, REL-1, REL-2]
- Settings live in `SETTINGS` (`NAME`, `STRINGVALUE`, `INTVALUE`, `BITVALUE`, `IMAGEVALUE`), described by `SETTINGSMETADATA` (`SETTINGNAME`, `FRIENDLYNAME`, `ISPASSWORDBASED`, `ISENCRYPTED`). [ENV-3]
- Fingerprint candidates, both populated: `ApplicationURL` ("Application URL") and `EnerGovSilverUrl` ("Main EnerGov Url"). [FU-3]
- **`SETTINGS` holds credentials.** Password-type settings such as `ExchangeServerUserPassword` are populated, and the metadata marks password-based and encrypted settings. `MIGRATIONSETTINGS`, `CLIENTCREDENTIALSETTINGS` and `CCAPISETTINGS` have the same value columns. The read tools must never return these tables' values; the fingerprint reads one named setting through fixed server-side code. [ENV-3, FU-3]

Proposed EPL fingerprint, for R1: database name, the `ApplicationURL` value and the `EnerGovEnterpriseServerBuild` value. The registry stores the expected values; this file does not.

## Permit type and work class

- Tables, each keyed by one `char(36)` id: `PMPERMITTYPE` (`PMPERMITTYPEID`), `PMPERMITWORKCLASS` (`PMPERMITWORKCLASSID`), `PMPERMITTYPEWORKCLASS` (`PMPERMITTYPEWORKCLASSID`), `PMCONTACTTYPEREF` (`CONTACTTYPEEXTID`), `ROLERECORDTYPEXREF` (`ROLERECORDTYPEXREFID`), `PMPERMITSTATUS` (`PMPERMITSTATUSID`). [PT-1, PT-2]
- `PMPERMITTYPEWORKCLASS` links a type to a work class: `PMPERMITTYPEID` and `PMPERMITWORKCLASSID` are NOT NULL foreign keys. [PT-1, PT-3]
- `PMPERMITTYPEWORKCLASS.WFTEMPLATEID` is NOT NULL and references `WFTEMPLATE`. `CAFEETEMPLATEID` and `RENEWALFEETEMPLATEID` reference `CAFEETEMPLATE`. `CUSTOMFIELDLAYOUTID` and `ONLINECUSTOMFIELDLAYOUTID` reference `CUSTOMFIELDLAYOUT.GCUSTOMFIELDLAYOUTS`. `FILESETID` references `FILESET`. [PT-1, PT-3]
- Name limits: `PMPERMITTYPE.NAME` and `PMPERMITWORKCLASS.NAME` are `nvarchar(50)` NOT NULL. `PMPERMITTYPE.PERMITPREFIX` is `nvarchar(20)`. [PT-1]
- `PMPERMITTYPE.DEFAULTPMPERMITSTATUSID` and `DEFAULTWEBPMPERMITSTATUSID` reference `PMPERMITSTATUS`. [PT-3]
- `PMCONTACTTYPEREF.OBJTYPEID` and `OBJCLASSID` are nullable `char(36)` with no declared foreign key. Its only foreign key is `LANDMANAGEMENTCONTACTTYPEID` to `LANDMANAGEMENTCONTACTTYPE`. `OBJMODULEID` is an int, NOT NULL. [PT-1, PT-3]
- `ROLERECORDTYPEXREF`: `ROLEID` references `ROLES.SROLEGUID`, `MODULERECORDTYPEID` references `MODULERECORDTYPE`, `RECORDTYPEID` is the type id, and `VISIBLE`, `ALLOWADD`, `ALLOWUPDATE`, `ALLOWDELETE` are NOT NULL bits. Module record type 1 is Permit Types and 30 is Permit Renewal Case Type. [PT-1, PT-3, FU-4]
- `LASTCHANGEDBY` references `USERS.SUSERGUID` on `PMPERMITWORKCLASS` and `PMPERMITSTATUS`. On `PMPERMITTYPE` it has no declared foreign key. [PT-3]
- Triggers: insert, update and delete triggers on every table above, except `ROLERECORDTYPEXREF`, which has insert and update triggers only. [PT-4]

## Custom field

- Tables: `CUSTOMFIELDLAYOUT` (`GCUSTOMFIELDLAYOUTS`), `CUSTOMFIELDOBJECT` (`GCUSTOMFIELD`), `CUSTOMFIELD` (`GCUSTOMFIELD`), `CUSTOMFIELDPICKLIST` (`GCUSTOMFIELDPICKLIST`), `CUSTOMFIELDPICKLISTITEM` (`GCUSTOMFIELDPICKLISTITEM`), with lookups `CUSTOMFIELDTYPE` and `CUSTOMFIELDLAYOUTCONTROLTYPE`. [CF-1, CF-2]
- `CUSTOMFIELDOBJECT` is a control on a layout: `FKGCUSTOMFIELDLAYOUT` references the layout, `FKGCUSTOMFIELD` the field definition, `FKGPARENTCONTROL` its parent control (itself a `CUSTOMFIELDOBJECT`), and `FKCUSTOMFIELDLAYOUTCONTROLTYPE` the control type. `TABINDEX`, `LABELDATA`, `BISREQUIRED`, `ISACTIVE`, `ISSYNCTOHUB`, `NUMBEROFCOLUMNS` and `FIELDLENGTH` are NOT NULL. [CF-1, CF-3]
- `CUSTOMFIELD.SFIELDNAME` and `SCUSTOMFIELD` are `nvarchar(50)` NOT NULL. `FKICUSTOMFIELDTYPE` references `CUSTOMFIELDTYPE`. [CF-1, CF-3]
- Pick lists: `CUSTOMFIELDPICKLIST.FKGCUSTOMFIELD` references the field, and `CUSTOMFIELDPICKLISTITEM.FKGCUSTOMFIELDPICKLIST` the pick list. `CUSTOMFIELDPICKLISTITEM.SVALUE` is `varchar(50)` NOT NULL. [CF-1, CF-3]
- `CUSTOMFIELDLAYOUT.CUSTOMFIELDMODULEID` references `CUSTOMFIELDMODULES`. Module 2 is Permit Management. [CF-3, FU-4]
- Field types: 1 Number, 2 Currency, 3 Date, 4 Whole Number, 5 Text, 6 Memo. [FU-4]
- Control types, with whether they hold data: 0 GroupBox (no), 1 TextBox (yes), 2 ComboBox (yes), 3 CheckBox (yes), 4 TabControl (no), 5 TabItem (no), 6 Label (no), 7 Image (no), 8 Hyperlink (yes), 9 Worksheet (yes), 10 Table (yes). [FU-4]
- Triggers on `CUSTOMFIELDLAYOUT`, `CUSTOMFIELDOBJECT`, `CUSTOMFIELD` and `CUSTOMFIELDPICKLISTITEM`. `CUSTOMFIELDPICKLIST` has none. [CF-4]
- **Values are spread across nine tables:** `CUSTOMSAVERPERMITMANAGEMENT` (419 columns) and `CUSTOMSAVERPERMITMANAGEMENT2` to `7` (270, 395, 378, 278, 348, 42 columns), plus `...MS` (3) and `...WS` (4). [CF-5]
- Of 5,334 data controls on permit layouts, 5,166 have a value column named after `CUSTOMFIELD.SFIELDNAME`. [FU-6] The matched columns sit in all seven numbered tables (411, 256, 372, 367, 264, 334, 34). [FU-7] How the application chooses a table for a new field is not proven. The fence POC added its columns to the first table.

## Workflow

- Tables: `WFTEMPLATE`, `WFTEMPLATESTEP`, `WFTEMPLATESTEPACTION`, and the shared library tables `WFSTEP` and `WFACTION`, each keyed by one `char(36)` id. [WF-1, WF-2]
- `WFTEMPLATESTEP` references `WFTEMPLATE` and `WFSTEP`. `WFTEMPLATESTEPACTION` references `WFTEMPLATESTEP` and `WFACTION`. Ordering columns `PRIORITYORDER` and `SORTORDER` are NOT NULL on both. [WF-1, WF-3]
- `WFTEMPLATE.NAME` is `nvarchar(50)`. `WFSTEP.NAME` and `WFACTION.NAME` are `nvarchar(100)`. [WF-1]
- `WFTEMPLATE.WFENTITYID` references `WFENTITY`. Entity 1 is Permit Management. [WF-3, FU-4]
- `WFACTION.WFACTIONTYPEID` references `WFACTIONTYPE`: 1 Receive Submittal, 2 Hold Meeting, 3 Hold Hearing, 4 Stop Workflow, 5 Generic Action, 6 Inspection, 7 Create Plan Case, 8 Create Sub Permit, 9 Violation, 10 Plan Activity, 11 Permit Activity, 12 Code Activity, 13 Create Report, 14 License Activity, 15 Task, 17 Professional License Activity, 18 Exam Request, 19 Exam Sitting, 20 Assess Fees, 21 Create Object Case, 22 Create Code Case, 23 Create Work Order, 24 Create Business License. [WF-3, FU-4]
- The action's sub-record has its own foreign key, for example `WFACTION.IMINSPECTIONTYPEID` to `IMINSPECTIONTYPE`, `PLSUBMITTALTYPEID` to `PLSUBMITTALTYPE`, `PMPERMITTYPEID` and `PMPERMITWORKCLASSID` for sub-permits, and `CAFEETEMPLATEID` to `CAFEETEMPLATE`. [WF-3]
- `WFSTEP.WFSTEPTYPEID` references `WFSTEPTYPE` (1 Submittal through 17 Object Case). [WF-3, FU-4]
- Action types in use: 17 distinct types, the most frequent being 6 Inspection (128 actions), 1 Receive Submittal (50) and 5 Generic Action (44). [WF-5]
- Triggers on all five tables. `WFACTION` also has `TG_WFACTION_INSERT_FK_BLLICENSE_TYPE_CLASS`. [WF-4]

## Fee

- Tables: `CAFEETEMPLATE`, `CAFEETEMPLATEFEE` (bridge from template to fee), `CAFEETEMPLATEFEEINPUT`, `CAFEE` (shared fee), `CAFEESETUP`, `CASCHEDULE`, `CACONDITIONGROUP`, `CACONDITION`, `CAFEEGLACCOUNTXREF`, `CAPAYMENTMETHOD`, each keyed by one `char(36)` id. [FE-1, FE-2]
- Name limits: `CAFEETEMPLATE.CAFEETEMPLATENAME` is `nvarchar(30)` NOT NULL. `CAFEE.NAME` and `CAFEETEMPLATEFEE.FEENAME` are `nvarchar(50)` NOT NULL. [FE-1]
- `LASTCHANGEDBY` is NOT NULL and references `USERS.SUSERGUID` on `CAFEETEMPLATE` and `CAFEESETUP`. On `CAFEE` it is nullable with the same reference. A catalog write therefore needs a real user id as a parameter. [FE-1, FE-3]
- `CAFEETEMPLATE.CAENTITYID` references `CAENTITY`. Entity 1 is Permit. [FE-3, FU-4]
- `CAFEETEMPLATEFEE` references `CAFEETEMPLATE`, `CAFEE`, `CACONDITIONGROUP` (nullable) and `CAEXPRESSION` (nullable). [FE-3]
- `CAFEE.CACOMPUTATIONTYPEID` references `CACOMPUTATIONTYPE`: 1 Calculated, 2 Percentage, 3 Fixed, 4 Adjustable, 5 Late Fee. [FE-3, FU-4]
- `CAFEESETUP` holds `AMOUNT`, `MINIMUMAMOUNT`, `MAXIMUMAMOUNT` (money, NOT NULL), `COMPUTATIONVALUE` and `COMPUTATIONVALUENAME`, and references `CAFEE` and an optional `CASCHEDULE`. [FE-1, FE-3]
- `CAFEETEMPLATEFEEINPUT.CAFEETEMPLATEINPUTTYPEID` references `CAFEETEMPLATEINPUTTYPE`: 1 Property, 2 CustomField, 3 Fee, 4 Total, 5 FeeVariable. [FE-3, FU-4]
- Conditions: `CACONDITION.CACONDITIONGROUPID` references `CACONDITIONGROUP`. Groups nest through `PARENTCONDITIONGROUPID`. `CACONDITION.OPERATORID` is an int with no lookup table. [FE-1, FE-3]
- GL distribution: `CAFEEGLACCOUNTXREF` references `CAFEE`, `CAPAYMENTMETHOD`, `CAPAYMENTTYPE` and `GLACCOUNT` (debit and credit). [FE-3]
- Triggers on all ten tables. `CAPAYMENTMETHOD` also has `TG_CAPAYMENTMETHOD_ROLEPAYMENTMETHODXREF_INSERT`. [FE-4]

## Inspection type

- `IMINSPECTIONTYPE` (54 columns), keyed by `IMINSPECTIONTYPEID`. `NAME` is `nvarchar(50)` NOT NULL. [IN-1, IN-2]
- NOT NULL references: `IMINSPECTIONSCHEDULETYPEID`, `IMINSPECTIONGISASSIGNMENTID` and `IMINSPECTIONLINKID`. Optional references include its fee template, custom field layouts (internal and online), department, status, calendar and default inspector (`USERS`). [IN-1, IN-3]
- Inspections attach to a permit's workflow through `WFACTION.IMINSPECTIONTYPEID` on action type 6. [WF-3, FU-4]
- Insert, update and delete triggers. [IN-4]

## Review type

- `PLSUBMITTALTYPE` (`TYPENAME` `nvarchar(50)`), `PLITEMREVIEWTYPE` (`NAME` `nvarchar(100)`) and the bridge `PLSUBMITTALTYPEITEMREVIEWTYPEX` (`PLSUBMITTALTYPEID`, `PLITEMREVIEWTYPEID`, both NOT NULL). [RV-1, RV-3]
- Reviews attach to a permit's workflow through `WFACTION.PLSUBMITTALTYPEID` on action type 1, then the bridge to item review types. [WF-3, RV-3, FU-4]
- Insert, update and delete triggers on all three. [RV-4]

## Procedures the fence POC calls

- `USP_OBJECTCACHESTAGING_INSERT_BULK` takes a table-valued parameter of type `LONG_NAMES` and writes only `OBJECTCACHESTAGING.CLASSNAME` (`nvarchar(250)` NOT NULL, the table's only column), skipping names already queued. [PR-1, PR-2, PR-3, FU-5]
- `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE @MODULERECORDTYPEID int, @RECORDTYPEID char(36)` writes only `ROLERECORDTYPEXREF`. It reads `ROLEFORMSXREF` and `ROLES`. [PR-1, PR-2, PR-3]
- `OBJECTCACHESTAGING` and `OBJECTCACHESTAGE` are different tables. The procedure writes the first. [PR-2, ENV-2]

## Differences from the CSProServices knowledge pack

- `CUSTOMSAVERPERMITMANAGEMENT` now has 419 columns, not the 318 recorded on 2026-11-02, and values span nine tables, not one. [CF-5]
- `CAFEETEMPLATENAME` is limited to 30 characters. The pack does not record this limit. [FE-1]
- `PMPERMITTYPE.LASTCHANGEDBY` has no declared foreign key. [PT-3]
- Hyperlink controls hold data (`BHASDATA` 1). [FU-4]
- The EnerGov release, which the pack does not record, is 2026.1.1.17. [REL-1]

## Baseline export (Phase 9)

Columns the baseline export reads, listed with `describe` against the clean baseline sandbox on 2026-12-02 (release 2026.1.1.17); no table below is new to the allowlist. Types are as `describe` reported them.

- `PMPERMITTYPE`: `PERMITPREFIX` nvarchar(20) nullable, `DAYSUNTILEXPIRE` int NOT NULL, `UNLIMITED` bit NOT NULL, `DAYSUNTILEXPIREFROMLASTINSPECT` int NOT NULL, `ALLOWINTERNETSUBMISSION` bit NOT NULL. There is no description column.
- `PMPERMITTYPEWORKCLASS`: `INTERNETFLAG` bit, `ISCAPADDRESSREQUIRED` bit NOT NULL, `ISACTIVE` bit NOT NULL, `PMPERMITCAPAPPLICATIONTYPEID` and `PLREVIEWITEMCAPVISIBILITYID` int NOT NULL (meaning not proven, so not mapped).
- `PMPERMITWORKCLASS`: `NAME` nvarchar(50), `DESCRIPTION`.
- `WFTEMPLATESTEP`: `PRIORITYORDER`, `SORTORDER`, `AUTOFILL`. `WFTEMPLATESTEPACTION`: `PRIORITYORDER`, `SORTORDER`, `AUTORECEIVE`, `AUTOFILL`. `WFACTION` carries `IMINSPECTIONTYPEID`, `PLSUBMITTALTYPEID`, `PMPERMITTYPEID` and `PMPERMITWORKCLASSID` as nullable references.
- `CAFEETEMPLATEFEE`: `FEEORDER`, `FEENAME`, `ISHIDDEN`, `ISONLINE`. `CAFEE`: `NAME`, `CACOMPUTATIONTYPEID`. `CAFEESETUP`: `AMOUNT`, `MINIMUMAMOUNT`, `MAXIMUMAMOUNT` (money NOT NULL). In this build every fee has exactly one `CAFEESETUP` row.
- `CUSTOMFIELDOBJECT`: `SLABEL` nvarchar(50), `IPOSITION`, `TABINDEX`, `BISREQUIRED`, `SDEFAULTVALUE`, `SFIELDTIP`, `BISINTABCONTROL`, `FKGPARENTCONTROL`. Control type names carry no spaces (`TextBox`, `ComboBox`, `CheckBox`, `TabItem`). Tab names are the `SLABEL` of the parent `TabItem` control. `CUSTOMFIELD.SFIELDNAME` is the database name; `CUSTOMFIELDPICKLISTITEM`: `SVALUE`, `IORDER`, `ISRETIRE`.
- `PLSUBMITTALTYPEITEMREVIEWTYPEX`: `PRIORITY` int, `AUTOADD` bit.
- Content of the clean sandbox: 33 permit types, 122 type and work class pairs (79 work classes), 101 workflow templates (42 of Permit Management), 125 fee templates, 414 library fees, 558 custom field layouts (43 used by permit work classes), 93 inspection types, 37 review types.

## Setup-guide rules in a clean baseline

Proven on 2026-12-02 against the clean baseline sandbox `epl-baseline`, through the read-only path (`scripts/evidence/setup_rule_proofs.py`, queries `docs/evidence/phase-9/proving-queries/10-setup-rules.sql`, output `docs/evidence/phase-9/setup-rules-proof.md`). Counts only. They show what Tyler's own configuration does, which matters before a rule is reviewed into an error.

- `PMPERMITTYPE.ALLOWINTERNETSUBMISSION` (bit, NOT NULL) marks a type open to online submission. `DEFAULTPMPERMITSTATUSID` and `DEFAULTWEBPMPERMITSTATUSID` are nullable. Of 33 permit types, 1 has no default status. Of the 32 open to online submission, none lacks a default online status. [SR-1, SR-2]
- All 122 type and work class links name a fee template, a custom field layout and a workflow. The spec model leaves the fee template and layout optional, which is the conflict in design section 6, not a conflict with the database. [SR-3]
- Every permit type has at least one work class. [SR-4]
- The baseline itself does not meet every guide rule: 5 of 101 workflow templates have no step, 1 of 429 template steps has no action, 11 of 125 fee templates have no fee, 5 of 214 permit management layouts have no control, and 20 of 102 tabbed permit layouts have exactly one tab. A rule reviewed into an error would reject configuration Tyler ships. [SR-5 to SR-9]

## Open

- How the application chooses which `CUSTOMSAVERPERMITMANAGEMENT*` table receives a new field's column. Phase 4 decodes it before the column DDL becomes a catalog operation (create one field in the Admin UI and compare snapshots).
- The meaning of `CACONDITION.OPERATORID` values. No lookup table exists.
- Where, if anywhere, conditions from `CONDITIONLIBRARY` bind to a case type (open in the knowledge pack too).
