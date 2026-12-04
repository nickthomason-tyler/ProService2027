-- workflow-create rollback: removes the template with the steps and actions this operation placed. Library steps and
-- actions are never touched. Refuses once a permit's workflow was built from the template, a work class or another
-- setup object uses it, or the template was changed after it was created.
-- (The proof of concept guarded work class use with `NOT IN (NULL)`, which is never true; this uses a plain test.)
-- The tool owns the transaction, XACT_ABORT and the cache queue.
IF EXISTS (SELECT 1 FROM PMPERMITWFSTEP ps JOIN WFTEMPLATESTEP ts ON ts.WFTEMPLATESTEPID = ps.WFTEMPLATESTEPID
           WHERE ts.WFTEMPLATEID = @WorkflowId)
   OR EXISTS (SELECT 1 FROM PMPERMITWFACTIONSTEP pa
              JOIN WFTEMPLATESTEPACTION tsa ON tsa.WFTEMPLATESTEPACTIONID = pa.WFTEMPLATESTEPACTIONID
              JOIN WFTEMPLATESTEP ts ON ts.WFTEMPLATESTEPID = tsa.WFTEMPLATESTEPID
              WHERE ts.WFTEMPLATEID = @WorkflowId)
    THROW 52851, 'Permits have workflow built from this template; void or delete those permits first', 1;
IF EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS WHERE WFTEMPLATEID = @WorkflowId)
   OR EXISTS (SELECT 1 FROM PLPLANTYPEWORKCLASS WHERE WFTEMPLATEID = @WorkflowId)
   OR EXISTS (SELECT 1 FROM WFCALENDAR WHERE WFTEMPLATEID = @WorkflowId)
   OR EXISTS (SELECT 1 FROM WFTEMPLATEDESIGNER WHERE WFTEMPLATEID = @WorkflowId)
    THROW 52852, 'A work class or another setup object still uses this workflow template', 1;
IF EXISTS (SELECT 1 FROM WFTEMPLATESTEP WHERE WFTEMPLATEID = @WorkflowId AND WFTEMPLATESTEPID NOT IN
               (SELECT j.Id FROM OPENJSON(@Steps) WITH (Id char(36) '$.id') j))
   OR EXISTS (SELECT 1 FROM WFTEMPLATESTEPACTION WHERE WFTEMPLATESTEPID IN
                  (SELECT WFTEMPLATESTEPID FROM WFTEMPLATESTEP WHERE WFTEMPLATEID = @WorkflowId)
              AND WFTEMPLATESTEPACTIONID NOT IN (SELECT j.Id FROM OPENJSON(@Actions) WITH (Id char(36) '$.id') j))
    THROW 52853, 'The workflow template was changed after it was created; undo by hand in the Admin UI', 1;
DELETE FROM WFTEMPLATESTEPACTION WHERE WFTEMPLATESTEPID IN
    (SELECT WFTEMPLATESTEPID FROM WFTEMPLATESTEP WHERE WFTEMPLATEID = @WorkflowId);
DELETE FROM WFTEMPLATESTEP WHERE WFTEMPLATEID = @WorkflowId;
DELETE FROM WFTEMPLATE WHERE WFTEMPLATEID = @WorkflowId;
