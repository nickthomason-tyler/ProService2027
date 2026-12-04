-- The configured state of one workflow template, found by id or exact name: its steps in order and each step's
-- actions in order, with the library action's type. Shaped like the spec's workflow item (db/object_state.py).
-- params: Key = the workflow template id or the exact template name
SELECT w.WFTEMPLATEID AS WorkflowId, w.NAME AS WorkflowName,
       ts.SORTORDER AS StepOrder, s.NAME AS StepName,
       tsa.SORTORDER AS ActionOrder, a.NAME AS ActionName, t.NAME AS ActionType,
       tsa.AUTORECEIVE AS AutoReceive, tsa.AUTOFILL AS AutoFill
FROM WFTEMPLATE w
LEFT JOIN WFTEMPLATESTEP ts ON ts.WFTEMPLATEID = w.WFTEMPLATEID
LEFT JOIN WFSTEP s ON s.WFSTEPID = ts.WFSTEPID
LEFT JOIN WFTEMPLATESTEPACTION tsa ON tsa.WFTEMPLATESTEPID = ts.WFTEMPLATESTEPID
LEFT JOIN WFACTION a ON a.WFACTIONID = tsa.WFACTIONID
LEFT JOIN WFACTIONTYPE t ON t.WFACTIONTYPEID = a.WFACTIONTYPEID
WHERE w.WFTEMPLATEID = @Key OR w.NAME = @Key
ORDER BY w.WFTEMPLATEID, ts.SORTORDER, tsa.SORTORDER;
