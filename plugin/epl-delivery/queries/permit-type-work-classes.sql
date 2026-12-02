-- The work classes of one permit type, with the workflow and fee templates each pair uses.
-- Links proven by PT-1 and PT-3, names by PT-1, WF-1 and FE-1 (docs/epl-schema-notes.md).
SELECT pt.NAME AS permit_type, wc.NAME AS work_class, wf.NAME AS workflow_template,
       ft.CAFEETEMPLATENAME AS fee_template
FROM dbo.PMPERMITTYPEWORKCLASS AS ptwc
JOIN dbo.PMPERMITTYPE AS pt ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
JOIN dbo.PMPERMITWORKCLASS AS wc ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
LEFT JOIN dbo.WFTEMPLATE AS wf ON wf.WFTEMPLATEID = ptwc.WFTEMPLATEID
LEFT JOIN dbo.CAFEETEMPLATE AS ft ON ft.CAFEETEMPLATEID = ptwc.CAFEETEMPLATEID
WHERE pt.NAME = @PermitType
ORDER BY wc.NAME;
