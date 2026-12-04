-- Audit: permit type / work class setup. One row per finding.
-- Columns: Severity (ERROR|WARN|INFO) | CheckName | PermitType | WorkClass | Object | Detail
-- params: none
WITH tw AS (
    SELECT pt.PMPERMITTYPEID, pt.NAME AS PermitType, pt.ACTIVE AS TypeActive,
           wc.PMPERMITWORKCLASSID, wc.NAME AS WorkClass,
           ptwc.PMPERMITTYPEWORKCLASSID, ptwc.ISACTIVE, ptwc.INTERNETFLAG,
           ptwc.ONLINECUSTOMFIELDLAYOUTID, ptwc.PMPERMITCAPAPPLICATIONTYPEID
    FROM PMPERMITTYPEWORKCLASS ptwc
    JOIN PMPERMITTYPE pt      ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
    JOIN PMPERMITWORKCLASS wc ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
)
SELECT Severity, CheckName, PermitType, WorkClass, Object, Detail FROM (
    SELECT 'WARN' AS Severity, 'active-type-without-workclass' AS CheckName, pt.NAME AS PermitType,
           CAST(NULL AS nvarchar(200)) AS WorkClass, pt.NAME AS Object,
           N'Active permit type has no work classes; it cannot be applied for' AS Detail
    FROM PMPERMITTYPE pt
    WHERE pt.ACTIVE = 1 AND NOT EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS x WHERE x.PMPERMITTYPEID = pt.PMPERMITTYPEID)

    UNION ALL
    SELECT 'WARN', 'duplicate-type-name', pt.NAME, NULL, pt.NAME,
           N'Permit type name used ' + CAST(COUNT(*) AS nvarchar(10)) + N' times; name lookups are ambiguous'
    FROM PMPERMITTYPE pt GROUP BY pt.NAME HAVING COUNT(*) > 1

    UNION ALL
    SELECT 'WARN', 'autonumber-without-prefix', pt.NAME, NULL, pt.NAME,
           N'AUTONUMBER = 1 but PERMITPREFIX is blank (case numbers will have no prefix)'
    FROM PMPERMITTYPE pt
    WHERE pt.ACTIVE = 1 AND pt.AUTONUMBER = 1 AND pt.USECASETYPENUMBERING = 0 AND NULLIF(LTRIM(RTRIM(pt.PERMITPREFIX)), '') IS NULL

    UNION ALL
    SELECT 'WARN', 'no-default-status', pt.NAME, NULL, pt.NAME, N'DEFAULTPMPERMITSTATUSID is NULL'
    FROM PMPERMITTYPE pt WHERE pt.ACTIVE = 1 AND pt.DEFAULTPMPERMITSTATUSID IS NULL

    UNION ALL
    SELECT 'WARN', 'default-status-inactive', pt.NAME, NULL, st.NAME, N'Default status is inactive'
    FROM PMPERMITTYPE pt JOIN PMPERMITSTATUS st ON st.PMPERMITSTATUSID = pt.DEFAULTPMPERMITSTATUSID
    WHERE pt.ACTIVE = 1 AND st.ISACTIVE = 0

    UNION ALL
    SELECT 'WARN', 'online-type-without-online-workclass', pt.NAME, NULL, pt.NAME,
           N'ALLOWINTERNETSUBMISSION = 1 but no active work class has INTERNETFLAG = 1'
    FROM PMPERMITTYPE pt
    WHERE pt.ACTIVE = 1 AND pt.ALLOWINTERNETSUBMISSION = 1
      AND NOT EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS x WHERE x.PMPERMITTYPEID = pt.PMPERMITTYPEID AND x.INTERNETFLAG = 1 AND x.ISACTIVE = 1)

    UNION ALL
    SELECT 'INFO', 'online-workclass-type-not-online', tw.PermitType, tw.WorkClass, tw.WorkClass,
           N'Work class INTERNETFLAG = 1 but the permit type has ALLOWINTERNETSUBMISSION = 0'
    FROM tw JOIN PMPERMITTYPE pt ON pt.PMPERMITTYPEID = tw.PMPERMITTYPEID
    WHERE tw.INTERNETFLAG = 1 AND tw.ISACTIVE = 1 AND pt.ALLOWINTERNETSUBMISSION = 0 AND tw.TypeActive = 1

    UNION ALL
    SELECT 'WARN', 'online-workclass-no-online-layout', tw.PermitType, tw.WorkClass, tw.WorkClass,
           N'Allowed online but ONLINECUSTOMFIELDLAYOUTID is NULL (applicants see no custom fields)'
    FROM tw WHERE tw.INTERNETFLAG = 1 AND tw.ISACTIVE = 1 AND tw.TypeActive = 1 AND tw.ONLINECUSTOMFIELDLAYOUTID IS NULL

    UNION ALL
    SELECT 'WARN', 'online-workclass-no-apply-type', tw.PermitType, tw.WorkClass, tw.WorkClass,
           N'Allowed online but PMPERMITCAPAPPLICATIONTYPEID = 0 (no Review First / Pay First / Simple)'
    FROM tw WHERE tw.INTERNETFLAG = 1 AND tw.ISACTIVE = 1 AND tw.TypeActive = 1 AND tw.PMPERMITCAPAPPLICATIONTYPEID = 0

    UNION ALL
    SELECT 'INFO', 'workclass-active-type-inactive', tw.PermitType, tw.WorkClass, tw.WorkClass,
           N'Work class row is active under an inactive permit type'
    FROM tw WHERE tw.ISACTIVE = 1 AND tw.TypeActive = 0

    UNION ALL
    SELECT 'INFO', 'no-required-contact-type', tw.PermitType, tw.WorkClass, tw.WorkClass,
           N'No contact type is marked required (PMCONTACTTYPEREF.ISREQUIRED)'
    FROM tw WHERE tw.ISACTIVE = 1 AND tw.TypeActive = 1
      AND NOT EXISTS (SELECT 1 FROM PMCONTACTTYPEREF c WHERE c.OBJTYPEID = tw.PMPERMITTYPEWORKCLASSID AND c.ISREQUIRED = 1)

    UNION ALL
    SELECT 'WARN', 'license-req-without-workclass-link', pt.NAME, wc.NAME, clct.NAME,
           N'PMPERMITTYPELICENSETYPE row whose type + work class pair is not in PMPERMITTYPEWORKCLASS'
    FROM PMPERMITTYPELICENSETYPE l
    JOIN PMPERMITTYPE pt ON pt.PMPERMITTYPEID = l.PMPERMITTYPEID
    JOIN PMPERMITWORKCLASS wc ON wc.PMPERMITWORKCLASSID = l.PMPERMITWORKCLASSID
    JOIN COLICENSECERTIFICATIONTYPE clct ON clct.COSIMPLELICCERTTYPEID = l.COSIMPLELICCERTTYPEID
    WHERE NOT EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS x WHERE x.PMPERMITTYPEID = l.PMPERMITTYPEID AND x.PMPERMITWORKCLASSID = l.PMPERMITWORKCLASSID)

    UNION ALL
    SELECT 'INFO', 'orphan-contact-type-ref', NULL, NULL, lct.NAME,
           N'PMCONTACTTYPEREF.OBJTYPEID matches no PMPERMITTYPEWORKCLASS row'
    FROM PMCONTACTTYPEREF c JOIN LANDMANAGEMENTCONTACTTYPE lct ON lct.LANDMANAGEMENTCONTACTTYPEID = c.LANDMANAGEMENTCONTACTTYPEID
    WHERE NOT EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS x WHERE x.PMPERMITTYPEWORKCLASSID = c.OBJTYPEID)

    UNION ALL
    SELECT 'INFO', 'unused-workclass', NULL, wc.NAME, wc.NAME, N'Work class is not attached to any permit type'
    FROM PMPERMITWORKCLASS wc
    WHERE NOT EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS x WHERE x.PMPERMITWORKCLASSID = wc.PMPERMITWORKCLASSID)
) findings
ORDER BY CASE Severity WHEN 'ERROR' THEN 0 WHEN 'WARN' THEN 1 ELSE 2 END, CheckName, PermitType, WorkClass;
