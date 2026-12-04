# permit-type-create: what is copied, what is set

Written for Development, 2026-12-04. Source: `plugin/epl-delivery/catalog/sql/permit-type-create.apply.sql` (the packet `catalog-v0.md` prints the full script). The operation inserts one `PMPERMITTYPE` row by copying an existing permit type (named by `CloneFrom`) and overriding the values the spec holds. Please mark any copied column that must not be copied from another type, and any constant that is wrong for a new type.

## PMPERMITTYPE: set from the spec or the tool

| Column | Value |
| --- | --- |
| `PMPERMITTYPEID` | new id derived by the tool |
| `NAME`, `PERMITPREFIX` | spec |
| `DAYSUNTILEXPIRE`, `UNLIMITED` | spec (no expiry: 0 and 1) |
| `DAYSUNTILEXPIREFROMLASTINSPECT` | spec, 0 when absent |
| `ALLOWINTERNETSUBMISSION` | spec (available online) |
| `FRIENDLYNAME` | spec description, else copied |
| `DEFAULTPMPERMITSTATUSID`, `DEFAULTWEBPMPERMITSTATUSID` | the named status when the spec names one, else `Submitted` and `Submitted - Online` |
| `LASTNUMBER` | 0 |
| `ROWVERSION` | 1 |
| `LASTCHANGEDBY`, `LASTCHANGEDON` | the author, now |

## PMPERMITTYPE: copied unchanged from the source type

`PMPERMITTYPEGROUPID`, `PMPERMITGROUPID`, `ACTIVE`, `AUTONUMBER`, `REPORTNAME`, `COREPORTNAME`, `COCREPORTNAME`, `PERMITCARDREPORTNAME`, `COPREFIX`, `REQUIREDPLPLANTYPEID`, `PLANCOMPLETIONBEFOREISSUE`, `PLANCOMPLETIONBEFORECO`, `COMMERCIAL`, `RESIDENTIAL`, `ALLOWISSUEOPENINVOICE`, `ALLOWISSUEUNSATISFIEDCONDITION`, `SCHEDULEINSPECTWITHOUTISSUED`, `SCHEDULEINSPECTWITHOPENINVOICE`, `NOTIFYUSERPERMITONPARCEL`, `TABLENAME`, `VALUATION`, `SQUAREFEET`, `USEPREFIXASSUFFIX`, `VALIDATESAGSTCERT`, `VALIDATESAGSTPROFILE`, `ALLOWOBJECTASSOCIATION`, `USECASETYPENUMBERING`, `PMPERMITCERTIFICATETYPEID`, `PMPERMITTYPECSSUPLOADSETTINGTYPEID`, `ASSIGNEDUSER`, `PMPERMITTYPEFILESRESUBMITTYPEID`, `ALLOWRESUBMISSIONADDITIONALFILES`, `REQUIREVALUATION`, `AUTOCREATEFOWHENCOISSUED`.

## PMPERMITTYPEWORKCLASS (one row per work class): constants

| Column | Value |
| --- | --- |
| `WFTEMPLATEID`, `CAFEETEMPLATEID`, `CUSTOMFIELDLAYOUTID`, `ONLINECUSTOMFIELDLAYOUTID` | the ids of the workflow, fee template and layouts the spec links (layouts null when none) |
| `INTERNETFLAG`, `ISCAPADDRESSREQUIRED` | spec (allow online, online address required) |
| `PMPERMITCAPAPPLICATIONTYPEID` | 2 on an online link, 0 on an offline one (see Answers) |
| `PLREVIEWITEMCAPVISIBILITYID` | 1 |
| `RENEWALFEETEMPLATEID`, `FILESETID`, `DEFAULTCASEASSIGNEDTO` | null |
| `REQUIREALLCERTTYPE`, `VALIDATECERTIFICATIONSFORALLCONTACTS`, `VALIDATEPROFLICENSESFORALLCONTACTS` | 0 |
| `ISACTIVE` | 1 |

## Other tables

- `PMPERMITWORKCLASS` (only for a work class name that does not exist yet): `DESCRIPTION` null, author, now, `ROWVERSION` 1.
- `PMCONTACTTYPEREF` (one row per work class and contact type): `CONTACTTYPEGROUP` 0, `ISREQUIRED` 0, `OBJMODULEID` 0, `ISDEFAULTONLINECONTACTTYPE` 0. `OBJTYPEID` is the type and work class link, `OBJCLASSID` the work class.
- `ROLERECORDTYPEXREF`: added by `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE` (module record type 1, the new type), not by the script.

## Answers (Nick, 2026-12-04)

| Setting | Answer | State |
| --- | --- | --- |
| `DEFAULTPMPERMITSTATUSID` | `Submitted` when the spec names none | Built |
| `DEFAULTWEBPMPERMITSTATUSID` | "Submitted Online" when the spec names none. The status is named `Submitted - Online` (39 permit types use it), so that is the name used | Built |
| `PMPERMITCAPAPPLICATIONTYPEID` | 2 when the spec does not define it. Used on online links only: all 41 links holding 2 are online and all 11 offline links hold 0 | Built |
| `DAYSUNTILEXPIRE` | 180 unless the spec says otherwise | Built (spec change approved) |
| `ALLOWINTERNETSUBMISSION` | 1 unless the spec says 0 | Built (spec change approved) |
| `INTERNETFLAG` | 1 unless the spec says otherwise | Built (spec change approved) |
| `PMPERMITWORKCLASS.DESCRIPTION` | A concise narrative of the permit type in industry language | Built: spec field `description` on the work class; the agent drafts it |

The last four needed a spec change, made on 2026-12-04: `days_until_expire`, `available_online` and `allow_online` now keep "not stated" apart from a stated value, `no_expiry` says an unlimited permit type, and a work class has an optional `description` (at most 500 characters). A work class description is written only when the operation creates the work class. Proving queries: `docs/evidence/phase-4/proving-queries/pt-1-default-statuses.sql` and `pt-2-capapplicationtype.sql`.

Copied columns: nothing further is needed. Columns copied unchanged from the source type may carry the copied values, and the settings that matter come from the documentation (Nick, 2026-12-04).
