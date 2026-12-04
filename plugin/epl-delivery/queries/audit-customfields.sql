-- Audit: custom field layouts used by Permitting. One row per finding.
-- Columns: Severity (ERROR|WARN|INFO) | CheckName | PermitType | WorkClass | Object | Detail
-- params: none
WITH tl AS (
    SELECT pt.NAME AS PermitType, wc.NAME AS WorkClass, roles.LayoutRole, roles.LayoutID, ptwc.ISACTIVE
    FROM PMPERMITTYPEWORKCLASS ptwc
    JOIN PMPERMITTYPE pt      ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
    JOIN PMPERMITWORKCLASS wc ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
    CROSS APPLY (VALUES ('Internal', ptwc.CUSTOMFIELDLAYOUTID), ('Online', ptwc.ONLINECUSTOMFIELDLAYOUTID)) roles(LayoutRole, LayoutID)
    WHERE roles.LayoutID IS NOT NULL
),
usedlayouts AS (SELECT DISTINCT LayoutID FROM tl)
SELECT Severity, CheckName, PermitType, WorkClass, Object, Detail FROM (
    SELECT 'ERROR' AS Severity, 'layout-wrong-module' AS CheckName, tl.PermitType, tl.WorkClass,
           cfl.SNAME AS Object, tl.LayoutRole + N' layout module is ' + m.MODULENAME + N', not Permit Management' AS Detail
    FROM tl JOIN CUSTOMFIELDLAYOUT cfl ON cfl.GCUSTOMFIELDLAYOUTS = tl.LayoutID
    JOIN CUSTOMFIELDMODULES m ON m.CUSTOMFIELDMODULEID = cfl.CUSTOMFIELDMODULEID
    WHERE cfl.CUSTOMFIELDMODULEID <> 2

    UNION ALL
    SELECT 'WARN', 'layout-has-no-tabs', NULL, NULL, cfl.SNAME, N'Layout has no TabItem controls (best practice: 2+ tabs)'
    FROM usedlayouts u JOIN CUSTOMFIELDLAYOUT cfl ON cfl.GCUSTOMFIELDLAYOUTS = u.LayoutID
    WHERE NOT EXISTS (SELECT 1 FROM CUSTOMFIELDOBJECT o WHERE o.FKGCUSTOMFIELDLAYOUT = cfl.GCUSTOMFIELDLAYOUTS AND o.FKCUSTOMFIELDLAYOUTCONTROLTYPE = 5)

    UNION ALL
    SELECT 'WARN', 'required-field-inactive', NULL, NULL, cfl.SNAME + N' / ' + ISNULL(o.SLABEL, cf.SFIELDNAME),
           N'Field is required (BISREQUIRED = 1) but inactive (ISACTIVE = 0)'
    FROM usedlayouts u JOIN CUSTOMFIELDLAYOUT cfl ON cfl.GCUSTOMFIELDLAYOUTS = u.LayoutID
    JOIN CUSTOMFIELDOBJECT o ON o.FKGCUSTOMFIELDLAYOUT = cfl.GCUSTOMFIELDLAYOUTS
    JOIN CUSTOMFIELD cf ON cf.GCUSTOMFIELD = o.FKGCUSTOMFIELD
    WHERE o.BISREQUIRED = 1 AND o.ISACTIVE = 0

    UNION ALL
    SELECT 'WARN', 'picklist-without-items', NULL, NULL, cfl.SNAME + N' / ' + ISNULL(o.SLABEL, cf.SFIELDNAME),
           N'Picklist field (BISPICKLIST = 1) has no picklist items'
    FROM usedlayouts u JOIN CUSTOMFIELDLAYOUT cfl ON cfl.GCUSTOMFIELDLAYOUTS = u.LayoutID
    JOIN CUSTOMFIELDOBJECT o ON o.FKGCUSTOMFIELDLAYOUT = cfl.GCUSTOMFIELDLAYOUTS AND o.ISACTIVE = 1
    JOIN CUSTOMFIELD cf ON cf.GCUSTOMFIELD = o.FKGCUSTOMFIELD
    WHERE cf.BISPICKLIST = 1
      AND NOT EXISTS (SELECT 1 FROM CUSTOMFIELDPICKLIST pl JOIN CUSTOMFIELDPICKLISTITEM pli ON pli.FKGCUSTOMFIELDPICKLIST = pl.GCUSTOMFIELDPICKLIST
                      WHERE pl.FKGCUSTOMFIELD = cf.GCUSTOMFIELD)

    UNION ALL
    SELECT 'INFO', 'online-layout-same-as-internal', tl.PermitType, tl.WorkClass, cfl.SNAME,
           N'Online layout is the internal layout (applicants see every internal field) ⚠ verify intent'
    FROM PMPERMITTYPEWORKCLASS ptwc
    JOIN PMPERMITTYPE pt ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
    JOIN PMPERMITWORKCLASS wc ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
    JOIN CUSTOMFIELDLAYOUT cfl ON cfl.GCUSTOMFIELDLAYOUTS = ptwc.CUSTOMFIELDLAYOUTID
    CROSS APPLY (SELECT pt.NAME AS PermitType, wc.NAME AS WorkClass) tl
    WHERE ptwc.ONLINECUSTOMFIELDLAYOUTID = ptwc.CUSTOMFIELDLAYOUTID

    UNION ALL
    SELECT 'INFO', 'unused-permit-layout', NULL, NULL, cfl.SNAME, N'Permit Management layout not attached to any work class'
    FROM CUSTOMFIELDLAYOUT cfl
    WHERE cfl.CUSTOMFIELDMODULEID = 2 AND cfl.GCUSTOMFIELDLAYOUTS NOT IN (SELECT LayoutID FROM usedlayouts)
) findings
ORDER BY CASE Severity WHEN 'ERROR' THEN 0 WHEN 'WARN' THEN 1 ELSE 2 END, CheckName, Object;
