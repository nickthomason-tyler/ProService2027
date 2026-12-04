-- Audit: workflow templates, steps and actions used by Permitting. One row per finding.
-- Columns: Severity (ERROR|WARN|INFO) | CheckName | PermitType | WorkClass | Object | Detail
-- params: none
WITH tw AS (
    SELECT pt.NAME AS PermitType, wc.NAME AS WorkClass, ptwc.WFTEMPLATEID, ptwc.ISACTIVE, pt.ACTIVE AS TypeActive
    FROM PMPERMITTYPEWORKCLASS ptwc
    JOIN PMPERMITTYPE pt      ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
    JOIN PMPERMITWORKCLASS wc ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
),
used AS (SELECT DISTINCT WFTEMPLATEID FROM PMPERMITTYPEWORKCLASS),
usedactions AS (
    SELECT DISTINCT wft.NAME AS Template, wa.*
    FROM used u
    JOIN WFTEMPLATE wft             ON wft.WFTEMPLATEID = u.WFTEMPLATEID
    JOIN WFTEMPLATESTEP wts         ON wts.WFTEMPLATEID = wft.WFTEMPLATEID
    JOIN WFTEMPLATESTEPACTION wtsa  ON wtsa.WFTEMPLATESTEPID = wts.WFTEMPLATESTEPID
    JOIN WFACTION wa                ON wa.WFACTIONID = wtsa.WFACTIONID
)
SELECT Severity, CheckName, PermitType, WorkClass, Object, Detail FROM (
    SELECT 'ERROR' AS Severity, 'template-wrong-module' AS CheckName, tw.PermitType, tw.WorkClass,
           wft.NAME AS Object, N'Workflow template module is ' + ent.NAME + N', not Permit Management' AS Detail
    FROM tw JOIN WFTEMPLATE wft ON wft.WFTEMPLATEID = tw.WFTEMPLATEID JOIN WFENTITY ent ON ent.WFENTITYID = wft.WFENTITYID
    WHERE wft.WFENTITYID <> 1

    UNION ALL
    SELECT 'INFO', 'blank-workflow-template', tw.PermitType, tw.WorkClass, wft.NAME,
           N'Template has no steps. WFTEMPLATEID is NOT NULL, so a step-less "Blank" template is the usual way to '
           + N'configure no workflow ⚠ verify this case type really needs none'
    FROM tw JOIN WFTEMPLATE wft ON wft.WFTEMPLATEID = tw.WFTEMPLATEID
    WHERE tw.ISACTIVE = 1 AND NOT EXISTS (SELECT 1 FROM WFTEMPLATESTEP s WHERE s.WFTEMPLATEID = wft.WFTEMPLATEID)

    UNION ALL
    SELECT 'WARN', 'step-has-no-actions', NULL, NULL, wft.NAME + N' / ' + wst.NAME, N'Template step has no actions'
    FROM used u JOIN WFTEMPLATE wft ON wft.WFTEMPLATEID = u.WFTEMPLATEID
    JOIN WFTEMPLATESTEP wts ON wts.WFTEMPLATEID = wft.WFTEMPLATEID
    JOIN WFSTEP wst ON wst.WFSTEPID = wts.WFSTEPID
    WHERE NOT EXISTS (SELECT 1 FROM WFTEMPLATESTEPACTION a WHERE a.WFTEMPLATESTEPID = wts.WFTEMPLATESTEPID)

    UNION ALL
    SELECT 'ERROR', 'inspection-action-no-type', NULL, NULL, ua.Template + N' / ' + ua.NAME, N'Inspection action has no IMINSPECTIONTYPEID'
    FROM usedactions ua WHERE ua.WFACTIONTYPEID = 6 AND ua.IMINSPECTIONTYPEID IS NULL

    UNION ALL
    SELECT 'ERROR', 'submittal-action-no-type', NULL, NULL, ua.Template + N' / ' + ua.NAME, N'Receive Submittal action has no PLSUBMITTALTYPEID'
    FROM usedactions ua WHERE ua.WFACTIONTYPEID = 1 AND ua.PLSUBMITTALTYPEID IS NULL

    UNION ALL
    SELECT 'WARN', 'submittal-without-reviews', NULL, NULL, ua.Template + N' / ' + st.TYPENAME,
           N'Submittal type has no item review types (nothing to review)'
    FROM usedactions ua JOIN PLSUBMITTALTYPE st ON st.PLSUBMITTALTYPEID = ua.PLSUBMITTALTYPEID
    WHERE ua.WFACTIONTYPEID = 1
      AND NOT EXISTS (SELECT 1 FROM PLSUBMITTALTYPEITEMREVIEWTYPEX x WHERE x.PLSUBMITTALTYPEID = st.PLSUBMITTALTYPEID)

    UNION ALL
    SELECT 'INFO', 'assess-fees-uses-main-template', NULL, NULL, ua.Template + N' / ' + ua.NAME,
           N'Assess Fees action has no CAFEETEMPLATEID (relies on the work class fee template) ⚠ verify intent'
    FROM usedactions ua WHERE ua.WFACTIONTYPEID = 20 AND ua.CAFEETEMPLATEID IS NULL

    UNION ALL
    SELECT 'ERROR', 'sub-permit-target-missing', NULL, NULL, ua.Template + N' / ' + ua.NAME,
           N'Create Sub Permit targets a permit type + work class pair that does not exist'
    FROM usedactions ua
    WHERE ua.WFACTIONTYPEID = 8
      AND NOT EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS x WHERE x.PMPERMITTYPEID = ua.PMPERMITTYPEID AND x.PMPERMITWORKCLASSID = ua.PMPERMITWORKCLASSID)

    UNION ALL
    SELECT 'INFO', 'unused-permit-template', NULL, NULL, wft.NAME,
           N'Permit Management workflow template not attached to any work class'
    FROM WFTEMPLATE wft
    WHERE wft.WFENTITYID = 1 AND NOT EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS x WHERE x.WFTEMPLATEID = wft.WFTEMPLATEID)
) findings
ORDER BY CASE Severity WHEN 'ERROR' THEN 0 WHEN 'WARN' THEN 1 ELSE 2 END, CheckName, Object;
