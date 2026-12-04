-- workflow-create: a workflow template on the Permit entity that places existing library steps and actions.
-- Shape: the proven fence permit workflow (CSProServices changes/2026-11-03-fence-4), with the ids, the author and the
-- step and action lists as parameters. Library steps and actions are found by name (and, for an action, its type);
-- none is created or edited here. A name that is missing or matches more than one library row is refused.
-- The tool owns the transaction, XACT_ABORT and the cache queue; this file holds guards and writes only.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy)
    THROW 52811, 'The author user was not found', 1;
IF EXISTS (SELECT 1 FROM WFTEMPLATE WHERE WFTEMPLATEID = @WorkflowId OR NAME = @Name)
    THROW 52812, 'A workflow template with this id or name already exists - nothing applied', 1;
IF EXISTS (
    SELECT 1
    FROM OPENJSON(@Steps) WITH (Step nvarchar(100) '$.step') j
    LEFT JOIN WFSTEP s ON s.NAME = j.Step
    GROUP BY j.Step
    HAVING COUNT(DISTINCT s.WFSTEPID) <> 1)
    THROW 52813, 'A library step named in the list is missing or ambiguous', 1;
IF EXISTS (
    SELECT 1
    FROM OPENJSON(@Actions) WITH (Action nvarchar(100) '$.action', ActionType nvarchar(100) '$.action_type') j
    LEFT JOIN WFACTION a ON a.NAME = j.Action
        AND a.WFACTIONTYPEID IN (SELECT t.WFACTIONTYPEID FROM WFACTIONTYPE t WHERE t.NAME = j.ActionType)
    GROUP BY j.Action, j.ActionType
    HAVING COUNT(DISTINCT a.WFACTIONID) <> 1)
    THROW 52814, 'A library action named in the list is missing or ambiguous for its type', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Actions) WITH (StepId char(36) '$.step_id') j
           WHERE j.StepId NOT IN (SELECT k.Id FROM OPENJSON(@Steps) WITH (Id char(36) '$.id') k))
    THROW 52815, 'An action names a step that is not in the step list', 1;
IF EXISTS (SELECT 1 FROM WFTEMPLATESTEP WHERE WFTEMPLATESTEPID IN
               (SELECT j.Id FROM OPENJSON(@Steps) WITH (Id char(36) '$.id') j))
   OR EXISTS (SELECT 1 FROM WFTEMPLATESTEPACTION WHERE WFTEMPLATESTEPACTIONID IN
               (SELECT j.Id FROM OPENJSON(@Actions) WITH (Id char(36) '$.id') j))
    THROW 52816, 'A new step or action id is already in use', 1;

-- 1. Template (entity 1 = Permit; the description is left empty)
INSERT INTO WFTEMPLATE (WFTEMPLATEID, NAME, DESCRIPTION, WFENTITYID, LASTCHANGEDBY, LASTCHANGEDON, ROWVERSION)
VALUES (@WorkflowId, @Name, NULL, 1, @ChangedBy, GETDATE(), 1);

-- 2. Steps, each on its library step
INSERT INTO WFTEMPLATESTEP (WFTEMPLATESTEPID, WFTEMPLATEID, WFSTEPID, PRIORITYORDER, SORTORDER, AUTOFILL, NOPRIORITY)
SELECT j.Id, @WorkflowId, s.WFSTEPID, 0, j.Sort, 1, 0
FROM OPENJSON(@Steps) WITH (Id char(36) '$.id', Step nvarchar(100) '$.step', Sort int '$.sort') j
JOIN WFSTEP s ON s.NAME = j.Step;

-- 3. Actions, each on its library action and its step
INSERT INTO WFTEMPLATESTEPACTION (WFTEMPLATESTEPACTIONID, WFTEMPLATESTEPID, WFACTIONID, PRIORITYORDER, SORTORDER,
    AUTORECEIVE, AUTOFILL, NOPRIORITY, ISCAPOPTIONALINSPECTION, INSPECTIONSET, ISAUTOSCHEDULENEXTINSPECTION)
SELECT j.Id, j.StepId, a.WFACTIONID, 0, j.Sort, j.AutoReceive, j.AutoFill, 0, 0, 0, 0
FROM OPENJSON(@Actions) WITH (Id char(36) '$.id', StepId char(36) '$.step_id', Action nvarchar(100) '$.action',
                              ActionType nvarchar(100) '$.action_type', Sort int '$.sort',
                              AutoReceive int '$.auto_receive', AutoFill int '$.auto_fill') j
JOIN WFACTION a ON a.NAME = j.Action
    AND a.WFACTIONTYPEID IN (SELECT t.WFACTIONTYPEID FROM WFACTIONTYPE t WHERE t.NAME = j.ActionType);
