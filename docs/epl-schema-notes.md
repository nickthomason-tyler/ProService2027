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
- Of 5,334 data controls on permit layouts, 5,166 have a value column named after `CUSTOMFIELD.SFIELDNAME`. [FU-6] The matched columns sit in all seven numbered tables (411, 256, 372, 367, 264, 334, 34). [FU-7] How the application chooses a table for a new field is not proven (see Permit types and custom field layouts, Phase 4b). The fence POC added its columns to the first table.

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

## Application users (Phase 4)

Proven on 2026-12-03 against the sandbox through the read-only path (`docs/evidence/phase-4/proving-queries/us-1-users-columns.sql`, `us-2-users-id-unique.sql`). Counts only.

- `USERS.SUSERGUID` is `char(36)` NOT NULL, the key every `LASTCHANGEDBY` column references. `USERS.ID` is `nvarchar(254)` NOT NULL and holds the login name. In the sandbox it is unique, also ignoring case (85 users, 85 distinct, 85 distinct lower-case; 73 active via `BACTIVE`). The registry's `changed_by_login` is resolved with `SELECT SUSERGUID FROM USERS WHERE ID = @Login AND BACTIVE = 1`, and the write refuses unless exactly one row comes back. [US-1, US-2]

## Fee template tables and the history triggers (Phase 4)

Proven on 2026-12-03 against the sandbox through the read path (`docs/evidence/phase-4/proving-queries/ft-1-fee-template-columns.sql`, `ft-2-triggers.sql`) and by the live integration tests in `tests/live/test_epl_config_live.py`.

- `CAFEETEMPLATE`: `CAFEETEMPLATEID` char(36), `CAENTITYID` int, `CAFEETEMPLATENAME` nvarchar(30), `ROWVERSION` int, `LASTCHANGEDON` datetime and `LASTCHANGEDBY` char(36) are NOT NULL with no default. `CAFEETEMPLATEDESCRIPTION` and `DAYSBEFOREEXPIRATIONDATE` are nullable. Five bit flags have defaults. `CAFEETEMPLATEFEE`: `CAFEETEMPLATEFEEID`, `CAFEETEMPLATEID`, `CAFEEID`, `ISMANUAL`, `FEEORDER`, `FEENAME` nvarchar(50) are NOT NULL with no default; `FEEDESCRIPTION`, `CACONDITIONGROUPID` and `CAEXPRESSIONID` are nullable. `CACONDITIONGROUP.ISORGROUP` is NOT NULL with a default. [FT-1]
- Each of the three tables has an INSERT, an UPDATE and a DELETE trigger (`TG_<TABLE>_INSERT`, `_UPDATE`, `_DELETE`), all enabled. They write `HISTORYSYSTEMSETUP`, the application's own setup history. [FT-2]
- The DELETE trigger takes `CHANGEDBY` from `dbo.UFN_GET_USERID_FROM_CONTEXT_INFO()`, which reads the session's `CONTEXT_INFO`: the first 36 single-byte characters, or the text before an underscore. Only the application sets it. A DELETE through SQL with `CONTEXT_INFO` empty fails with error 515 (`HISTORYSYSTEMSETUP.CHANGEDBY` NOT NULL). With the user id set as `nvarchar` bytes (two bytes per character) it fails with error 547 (`HistorySystemSetup_Users` foreign key), so the value must come from a `char(36)` variable. The `epl-config` engine therefore sets `CONTEXT_INFO` to the author's `SUSERGUID` inside the transaction and clears it before the commit and on every other way out. The same applies to any catalog operation that deletes or updates a table with such a trigger. [live tests, CSProServices changes/2026-11-16-augusta-4b-text-field-length manifest]
- Every apply and void through the tool therefore adds rows to `HISTORYSYSTEMSETUP` in the target environment, attributed to the registry's `changed_by_login`. They are the application's own history, not removed by a void.
- `OBJECTCACHESTAGING` is drained by the application. A fee template apply queues 18 cache class names, and the void queues the same names again (the proof of concept's fee template rollback queued none).

## Workflow templates (Phase 4b)

Proven on 2026-12-04 against the sandbox through the read path (`docs/evidence/phase-4/proving-queries/wf-4.sql`, `wf-5-template-columns.sql`, `wf-6-action-type.sql`) and by the live tests in `tests/live/test_epl_config_live.py`. Counts and column facts only.

- `WFTEMPLATE`: `WFTEMPLATEID` char(36), `NAME` nvarchar(50), `WFENTITYID` int, `LASTCHANGEDON` datetime and `ROWVERSION` int are NOT NULL; `DESCRIPTION` (nvarchar max) and `LASTCHANGEDBY` are nullable. `WFTEMPLATESTEP` and `WFTEMPLATESTEPACTION`: every column is NOT NULL, including `PRIORITYORDER`, `SORTORDER`, the bit flags and `INSPECTIONSET` (int). [WF-5]
- Library names are not unique. Of 64 `WFSTEP` rows, 2 names are used more than once. Of 371 `WFACTION` rows, 10 (name, type) pairs are used more than once, and 11 names. A workflow script therefore finds a library step by name and a library action by name and type, and refuses a name that matches none or more than one. A spec workflow that names one of the duplicated rows cannot be built until someone says which library row is meant (a spec model change for Nick). [WF-4]
- `WFACTIONTYPE.NAME` holds the action type names the spec uses (1 Receive Submittal through 24 Create Business License, no 16); 4, 17, 18, 19, 22 and 24 have no library action in the sandbox. [WF-6]
- The proof of concept's workflow rollback guarded work class use with `PMPERMITTYPEWORKCLASSID NOT IN (NULL)`, which is never true, so that guard never fired. The catalog rollback tests `WFTEMPLATEID` directly.
- The workflow tables carry the same history triggers as the fee template tables, so the engine's `CONTEXT_INFO` handling applies to a workflow void as well. A workflow apply of 1 template, 2 steps and 3 actions committed with 6 rows changed where 6 were expected, and the void restored every count.

## Permit types and custom field layouts (Phase 4b)

Proven on 2026-12-04 against the sandbox through the read path (`docs/evidence/phase-4/proving-queries/pt-4-columns.sql`, `pt-5-columns-permittype.sql`, `pt-6-uniqueness.sql`, `pt-7-expiry.sql`, `cf-6-saver-table.sql`, `cf-7-saver-distribution.sql`) and by the live tests in `tests/live/test_epl_config_live.py`. Counts and column facts only.

- `PMPERMITTYPE` has no description column. `FRIENDLYNAME` is `nvarchar(150)`, so the spec's `description` maps there (a call for Nick). An unlimited type is stored as `UNLIMITED` 1 with `DAYSUNTILEXPIRE` 0. [PT-5, PT-7]
- Names are unique for permit types, work classes, contact types, permit statuses and fee templates, so a script finds them by name and refuses a missing or ambiguous one. One `WFTEMPLATE` name is used twice, and 39 `CUSTOMFIELDLAYOUT.SNAME` values are used more than once, so a layout name is not a key. [PT-6]
- The application's role security for a new permit type is `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE @MODULERECORDTYPEID = 1, @RECORDTYPEID = <type>`. It added 14 `ROLERECORDTYPEXREF` rows, one per `ROLES` row (14 roles). The count is the environment's, so the catalog bounds it with a minimum and the engine proves every row it added is the call's key. A rollback deletes those rows itself.
- `PMPERMITWORKCLASS` is shared by name across permit types. `permit-type-create` reuses a work class that exists and creates one that does not, and a rollback removes only the work classes it created.
- **`PMPERMITTYPE.TABLENAME` does not choose the custom value table.** It is empty on all 44 permit types, so the hypothesis that it did is wrong. [CF-6, CF-7]
- Each custom field column (2,126 of 2,128 names) is in exactly one of the seven numbered `CUSTOMSAVERPERMITMANAGEMENT` tables, and the tables hold 419, 270, 395, 378, 278, 348 and 42 columns. Table 7 holds 42, so the application does not simply fill the first table. How it picks one stays unproven. The fence proof of concept added its two columns to the first table and the application stored and read values there on a real permit, so `custom-field-layout-create` adds to the first table only and says so. [CF-6, CF-7]
- `CUSTOMFIELDLAYOUT` name column is `SNAME`, not `NAME`. `CAFEETEMPLATE` name column is `CAFEETEMPLATENAME`. [state queries, live]
- A layout apply added 2 columns to the first table, and the void dropped them, with the table back at its column count. A drop is refused while any row holds a value in the column (proven offline; no permit in the sandbox holds a value in a throwaway column, so the refusal is not shown live). That a DDL step rolls back with its transaction when a later step fails is likewise proven offline only. [live tests]

## The application takes locks on setup tables (Phase 4b)

Found on 2026-12-04. While workflow templates were being created and removed in the sandbox, the application's own session (`EnerGovUser`, a .NET query reading `WFTEMPLATE` with its entity id) and the tool's session waited on each other (`LCK_M_S` against `LCK_M_X`) until the driver gave up after about 30 seconds ("TDS server connection timed out"), which left throwaway workflows behind. No open transaction was left by the tool. The engine now sets `SET LOCK_TIMEOUT 8000` before it begins, so a write that cannot get its locks rolls back in 8 seconds with "the application held a lock on these rows for more than 8 seconds; nothing was changed, try again", and the live tests try again. The same can happen to a real run, so the agent is told to try again and a person is told if it keeps happening.

## Open

- How the application chooses which `CUSTOMSAVERPERMITMANAGEMENT*` table receives a new field's column. Development (2026-12-04): it uses two metrics, the table's total number of columns and its data size; the thresholds and tie-break are not yet given. It does not follow `PMPERMITTYPE.TABLENAME` (empty on every type) or fill order (table 7 has 42 columns). Create one field in the Admin UI on a clean layout and compare snapshots; until then `custom-field-layout-create` adds to the first table, which the fence proof of concept showed works.
- The meaning of `CACONDITION.OPERATORID` values. No lookup table exists.
- Where, if anywhere, conditions from `CONDITIONLIBRARY` bind to a case type (open in the knowledge pack too).

## Permit type defaults (Phase 4c, 2026-12-04)

Proven in the sandbox by `docs/evidence/phase-4/proving-queries/pt-1-default-statuses.sql` and `pt-2-capapplicationtype.sql`:

- `PMPERMITSTATUS.NAME` `Submitted` exists once. The online status is named `Submitted - Online`; no status is named `Submitted Online`. 31 permit types default `DEFAULTPMPERMITSTATUSID` to Submitted, 10 to In Review, 2 to Issued. 39 default `DEFAULTWEBPMPERMITSTATUSID` to `Submitted - Online` and 4 to Submitted.
- `PMPERMITTYPEWORKCLASS.PMPERMITCAPAPPLICATIONTYPEID` holds 0, 1, 2 or 3. Every link holding 1, 2 or 3 has `INTERNETFLAG` 1 (55, 41 and 76 links), and all 11 links with `INTERNETFLAG` 0 hold 0. A value other than 0 on an offline link has not been seen.

## Inspection type lookups (Phase 4d, 2026-12-07)

Proven in the sandbox by `docs/evidence/phase-4/proving-queries/lib-2-inspection-type-lookups.sql`:

- `IMINSPECTIONSTATUS` has the name column `STATUSNAME` (not `NAME`) and a set column `IMINSPECTIONSTATUSENTITYID`, which points to `IMINSPECTIONSTATUSENTITY` (`NAME`, for example `Permit Statuses`). Nine statuses are named `Requested`, one per set. The one in `Permit Statuses` is used by 92 inspection types, including the setup API's and the Admin UI's, so `inspection-type-create` finds it by status name and set name.
- `IMINSPECTIONTYPEGROUP.NAME` (12 groups), `DEPARTMENT.NAME` (14) and `IMINSPECTIONSCHEDULETYPE.NAME` (4, including `Date Only`) are each unique. `IMINSPECTIONTYPE.NAME` is not unique (5 names repeat, none of them a fence type), so the operation refuses a name that exists.
- The 28 role security rows of the two inspection types made in 2026-11 and 2026-12 hold `MODULERECORDTYPEID` 4.
- The text of `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE` does not mention `CACHECLEARQUEUE`. The 14 queue rows the Admin UI wrote on saving an inspection type come from the application, not the procedure. Whether they matter is an open question for Development.

## Fee modules and item review type defaults (Phase 4d, 2026-12-07)

Proven in the sandbox by `docs/evidence/phase-4/proving-queries/lib-3-fee-modules-and-item-review-defaults.sql`:

- `CAMODULE` ids and names: 1 Plan, 2 Permit, 3 Code Enforcement, 4 Cashier, 5 Business License, 6 Professional License, 7 Rental Property Management, 8 Tax Remittance, 9 Application, 10 Inspection, 11 Impact Condition, 12 Bond. A library fee gets one `CAMODULEFEEXREF` row per module it applies to (Nick, 2026-12-07: the module of the process being configured; an inspection fee, the parent record's module and Inspection).
- `PLITEMREVIEWSTATUS` holds 5 uniquely named statuses. Every item review type but the Admin UI's test one has the default status `In Review`, `ASSIGNTOOBJECT` 1, 0 days until due, 0 resubmittal days, no reassignment and no team. The Admin UI's test type had 15 days, 5 resubmittal days, reassignment on, `ASSIGNTOOBJECT` 2 and a team, all stated by the person.
- Nick's decision (2026-12-07): a new item review type gets 5 resubmittal days, not the 0 most existing ones have.
- `PLSUBMITTALTYPE.COPYFAILEDITEMREVIEW` is true on 30 review types, false on 3 and NULL on 16. Nick's default for a new one is true.

## Role cache clear queue (Phase 4d, 2026-12-07)

Proven in the sandbox by `docs/evidence/phase-4/proving-queries/lib-2-inspection-type-lookups.sql` and by reading `CACHECLEARQUEUE` and `CACHECLEARAREA` (areas 1 User, 2 GIS, 3 Role, 4 Settings, 5 EReviews, 6 Miscellaneous, 7 SearchSettings) [LB-2]:

- `CACHECLEARQUEUE` has `CACHECLEARQUEUEID` (identity), `CREATEDDATE`, `CREATEDBYBUSINESSOBJECT`, `CACHECLEARAREAID`, `ADDITIONALID` and `SENTTOBUSDATE`, and no trigger. The Admin UI's save of an inspection type wrote 14 rows (area 3, business object `Role`, one per role, the role id in `ADDITIONALID`); the application's service set `SENTTOBUSDATE` about 27 seconds later and leaves the row.
- `CREATEDDATE` is the server's local time, not UTC. A permit type saved in the Admin UI at 21:26:20 UTC (its `HISTORYSYSTEMSETUP` rows) queued 14 role rows stamped 16:26:20 to 16:26:21; the local clock is 5 hours behind UTC [LB-3]. This corrects an earlier note that said UTC. The engine stamps with `GETDATE()`.
- A permit type save also queues the role rows, one per role (14), the same as an inspection type [LB-3]. The role procedure does not write them, so the application does.
- `ROLERECORDTYPEXREF` has `ROLEID` (not `FKROLEID`), `MODULERECORDTYPEID` and `RECORDTYPEID`. The role procedure takes its roles from `ROLEFORMSXREF` and does not write `CACHECLEARQUEUE`.
- Nick's decision (2026-12-07): the queue rows are what let a new configuration show in the UI, so they are included. The engine writes them (`role_cache_clear` in the manifest), one per role, after the role procedure on apply and from the roles read before the delete on a void. In-bounds version 3.

## Cache classes seen when the Admin UI saves a fee, a combo box template and a permit type (2026-12-07) [LB-3]

Read from `OBJECTCACHESTAGING` by a watcher polling every 0.2 s while Nick saved `ZZ CACHE` objects in the sandbox.

- Library fee: the same six classes for a Permit-only fee and for an Inspection plus Permit fee (the list does not change with the modules): `AssetManagement.WorkOrderSecondary`, `ImpactManagement.ReadOnlyImpactCaseSearchSecondaryData`, `ImpactManagement.ReadOnlyImpactCaseSecondaryData`, `PlanManagement.ReadOnlyApplicationSearchSecondaryData`, `PlanManagement.ReadOnlyApplicationSecondaryData`, `ProjectManagement.ReadOnlyProjectSecondaryData`.
- Combo box template: 43 classes, spread across business license, code enforcement, individual license, inspections, objects, permits, plans, projects, system setup and tax remittance search and secondary data. They are listed in the `combo-box-template-create` manifest entry. A template is used by custom fields on any record type, so its clear list is wide.
- Permit type: 14 `CACHECLEARQUEUE` role rows (see the role cache clear section). The permit type's own cache classes were not watched in this round; the six already in `permit-type-create` come from the earlier fence run.
- `CACHECLEARQUEUE.CREATEDDATE` is written in the server's local time by the application.
