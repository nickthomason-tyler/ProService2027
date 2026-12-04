-- Workflow for one permit type (all work classes, or one): template -> steps -> actions,
-- with each action's sub-record decoded by WFACTIONTYPEID.
-- Ported from Sub_WorkflowDetail.rdl; adds priority/autofill/inspection-set columns.
-- Steps (WFSTEP) and actions (WFACTION) are SHARED library rows; the template only
-- references them through WFTEMPLATESTEP / WFTEMPLATESTEPACTION.
-- params: PermitType=Building (Non-Residential); WorkClass=New

SELECT
    wc.NAME AS WorkClassName,
    wft.NAME AS WorkflowTemplate,
    wts.PRIORITYORDER AS StepPriority, wts.SORTORDER AS StepSort, wts.AUTOFILL AS StepAutoFill,
    wst.NAME AS StepName, stype.NAME AS StepType,
    wtsa.PRIORITYORDER AS ActionPriority, wtsa.SORTORDER AS ActionSort,
    wtsa.AUTOFILL AS ActionAutoFill, wtsa.AUTORECEIVE, wtsa.INSPECTIONSET, wtsa.ISCAPOPTIONALINSPECTION,
    wa.NAME AS ActionName, waty.NAME AS ActionType, wa.DAYSTOCOMPLETE,
    complete.NAME AS CompleteType,
    CASE wa.WFACTIONTYPEID
        WHEN 1 THEN submittaltype.TYPENAME
        WHEN 2 THEN meetingtype.NAME
        WHEN 3 THEN hearingtype.NAME
        WHEN 6 THEN insptype.NAME
        WHEN 7 THEN plantype.PLANNAME
        WHEN 8 THEN subpermittype.NAME
        WHEN 10 THEN planactivity.NAME
        WHEN 11 THEN permitactivity.NAME
        WHEN 12 THEN codeactivity.NAME
        WHEN 13 THEN rptreport.REPORTNAME
        WHEN 15 THEN tasktype.NAME
        WHEN 20 THEN assessfeetemplate.CAFEETEMPLATENAME
        WHEN 21 THEN omobjecttype.NAME
        WHEN 22 THEN codecasetype.NAME
        WHEN 23 THEN wa.WKOTYPENAME
    END AS SubRecordType,
    CASE WHEN wts.WFTEMPLATESTEPID IS NULL THEN N'BLANK TEMPLATE (no steps)'
         WHEN wa.WFACTIONTYPEID IN (4, 23) THEN N'⚠ action type documented as non-functional'
    END AS Note,
    CASE wa.WFACTIONTYPEID
        WHEN 7 THEN planworkclass.NAME
        WHEN 8 THEN subpermitworkclass.NAME
        WHEN 23 THEN wa.WKOCLASSNAME
    END AS SubRecordWorkClass,
    computefees.NAME AS ComputeFeesOn,
    (
        SELECT STRING_AGG(t.NAME + CASE WHEN x.AUTOADD = 1 THEN ' (Auto-Add)' ELSE ' (Optional)' END, ', ')
               WITHIN GROUP (ORDER BY x.AUTOADD DESC, x.PRIORITY)
        FROM PLSUBMITTALTYPEITEMREVIEWTYPEX x
        JOIN PLITEMREVIEWTYPE t ON t.PLITEMREVIEWTYPEID = x.PLITEMREVIEWTYPEID
        WHERE x.PLSUBMITTALTYPEID = wa.PLSUBMITTALTYPEID
    ) AS ItemReviews,
    wa.WFACTIONTYPEID, wft.WFTEMPLATEID, wst.WFSTEPID, wa.WFACTIONID,
    wts.WFTEMPLATESTEPID, wtsa.WFTEMPLATESTEPACTIONID
FROM PMPERMITTYPEWORKCLASS ptwc
JOIN PMPERMITTYPE pt                ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
JOIN PMPERMITWORKCLASS wc           ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
JOIN WFTEMPLATE wft                 ON wft.WFTEMPLATEID = ptwc.WFTEMPLATEID
LEFT JOIN WFTEMPLATESTEP wts        ON wts.WFTEMPLATEID = wft.WFTEMPLATEID   -- LEFT: Blank templates still show one row
LEFT JOIN WFSTEP wst                ON wst.WFSTEPID = wts.WFSTEPID
LEFT JOIN WFSTEPTYPE stype          ON stype.WFSTEPTYPEID = wst.WFSTEPTYPEID
LEFT JOIN WFTEMPLATESTEPACTION wtsa ON wtsa.WFTEMPLATESTEPID = wts.WFTEMPLATESTEPID
LEFT JOIN WFACTION wa               ON wa.WFACTIONID = wtsa.WFACTIONID
LEFT JOIN WFACTIONTYPE waty         ON waty.WFACTIONTYPEID = wa.WFACTIONTYPEID
LEFT JOIN WORKFLOWCOMPLETETYPE complete ON complete.WORKFLOWCOMPLETETYPEID = wa.WORKFLOWCOMPLETETYPEID
LEFT JOIN WFACTIONSYSTEMTYPE computefees ON computefees.WFACTIONSYSTEMTYPEID = wa.COMPUTEFEEACTIONTYPEID
LEFT JOIN PLSUBMITTALTYPE submittaltype   ON submittaltype.PLSUBMITTALTYPEID = wa.PLSUBMITTALTYPEID
LEFT JOIN MEETINGTYPE meetingtype         ON meetingtype.MEETINGTYPEID = wa.MEETINGTYPEID
LEFT JOIN HEARINGTYPE hearingtype         ON hearingtype.HEARINGTYPEID = wa.HEARINGTYPEID
LEFT JOIN IMINSPECTIONTYPE insptype       ON insptype.IMINSPECTIONTYPEID = wa.IMINSPECTIONTYPEID
LEFT JOIN PLPLANTYPE plantype             ON plantype.PLPLANTYPEID = wa.PLPLANTYPEID
LEFT JOIN PLPLANWORKCLASS planworkclass   ON planworkclass.PLPLANWORKCLASSID = wa.PLPLANWORKCLASSID
LEFT JOIN PMPERMITTYPE subpermittype      ON subpermittype.PMPERMITTYPEID = wa.PMPERMITTYPEID
LEFT JOIN PMPERMITWORKCLASS subpermitworkclass ON subpermitworkclass.PMPERMITWORKCLASSID = wa.PMPERMITWORKCLASSID
LEFT JOIN PLPLANACTIVITYTYPE planactivity ON planactivity.PLPLANACTIVITYTYPEID = wa.PLPLANACTIVITYTYPEID
LEFT JOIN PMPERMITACTIVITYTYPE permitactivity ON permitactivity.PMPERMITACTIVITYTYPEID = wa.PMPERMITACTIVITYTYPEID
LEFT JOIN CMCODEACTIVITYTYPE codeactivity ON codeactivity.CMCODEACTIVITYTYPEID = wa.CMCODEACTIVITYTYPEID
LEFT JOIN RPTREPORT rptreport             ON rptreport.RPTREPORTID = wa.RPTREPORTID
LEFT JOIN TASKTYPE tasktype               ON tasktype.TASKTYPEID = wa.TASKTYPEID
LEFT JOIN CAFEETEMPLATE assessfeetemplate ON assessfeetemplate.CAFEETEMPLATEID = wa.CAFEETEMPLATEID
LEFT JOIN OMOBJECTTYPE omobjecttype       ON omobjecttype.OMOBJECTTYPEID = wa.OMOBJECTTYPEID
LEFT JOIN CMCASETYPE codecasetype         ON codecasetype.CMCASETYPEID = wa.CMCASETYPEID
WHERE (pt.NAME = @PermitType OR pt.PMPERMITTYPEID = @PermitType)
  AND (@WorkClass = N'' OR wc.NAME = @WorkClass OR wc.PMPERMITWORKCLASSID = @WorkClass)
ORDER BY wc.NAME, wts.PRIORITYORDER, wts.SORTORDER, wtsa.PRIORITYORDER, wtsa.SORTORDER;
