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
| `DEFAULTPMPERMITSTATUSID`, `DEFAULTWEBPMPERMITSTATUSID` | the named status when the spec names one, else copied |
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
| `PMPERMITCAPAPPLICATIONTYPEID` | 0 |
| `PLREVIEWITEMCAPVISIBILITYID` | 1 |
| `RENEWALFEETEMPLATEID`, `FILESETID`, `DEFAULTCASEASSIGNEDTO` | null |
| `REQUIREALLCERTTYPE`, `VALIDATECERTIFICATIONSFORALLCONTACTS`, `VALIDATEPROFLICENSESFORALLCONTACTS` | 0 |
| `ISACTIVE` | 1 |

## Other tables

- `PMPERMITWORKCLASS` (only for a work class name that does not exist yet): `DESCRIPTION` null, author, now, `ROWVERSION` 1.
- `PMCONTACTTYPEREF` (one row per work class and contact type): `CONTACTTYPEGROUP` 0, `ISREQUIRED` 0, `OBJMODULEID` 0, `ISDEFAULTONLINECONTACTTYPE` 0. `OBJTYPEID` is the type and work class link, `OBJCLASSID` the work class.
- `ROLERECORDTYPEXREF`: added by `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE` (module record type 1, the new type), not by the script.
