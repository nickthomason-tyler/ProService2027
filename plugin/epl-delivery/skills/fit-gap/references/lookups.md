# Reuse lookups in the client's bound environment

Name lookups for fit-gap, section 4. Each table and column below is on the `epl-read` allowlist and is the same one the baseline export reads (`docs/evidence/phase-9/baseline-export.md`), proven against a clean sandbox. They are configuration tables: no resident or applicant data.

Run each with `tyl_epl_db_query_search`, one SELECT, with a name pattern from the item (for example `'%fence%'`). A match is a candidate, not a decision: compare its attributes with the item before you mark it `have`.

| Item kind | Query |
| --- | --- |
| Permit type | `SELECT PMPERMITTYPEID, NAME, PERMITPREFIX FROM PMPERMITTYPE WHERE NAME LIKE '%<name>%'` |
| Work class | `SELECT PMPERMITWORKCLASSID, NAME FROM PMPERMITWORKCLASS WHERE NAME LIKE '%<name>%'` |
| Workflow | `SELECT WFTEMPLATEID, NAME FROM WFTEMPLATE WHERE NAME LIKE '%<name>%'` |
| Fee template | `SELECT CAFEETEMPLATEID, CAFEETEMPLATENAME FROM CAFEETEMPLATE WHERE CAFEETEMPLATENAME LIKE '%<name>%'` |
| Custom field layout | `SELECT GCUSTOMFIELDLAYOUTS, SNAME FROM CUSTOMFIELDLAYOUT WHERE SNAME LIKE '%<name>%'` |
| Inspection type | `SELECT IMINSPECTIONTYPEID, NAME FROM IMINSPECTIONTYPE WHERE NAME LIKE '%<name>%'` |
| Review type | `SELECT PLSUBMITTALTYPEID, TYPENAME FROM PLSUBMITTALTYPE WHERE TYPENAME LIKE '%<name>%'` |

For anything else, `tyl_epl_db_table_get` describes a table, and `tyl_epl_db_named_query_search` lists the reviewed library queries. A column you have not seen in this file or in a describe is not one you may name.

What a lookup shows is the client's configuration today. Record it on the item as evidence from the environment (`source.type` `epl`, with the environment id in `reference`), and never as the baseline.
