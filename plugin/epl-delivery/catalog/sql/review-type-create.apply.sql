-- review-type-create: a review (submittal) type with the rows the application writes when it saves one: its Receive
-- Submittal workflow action (WFACTION type 1), two system task rows, the item review types it links and the links.
-- A linked item review type must exist exactly once, unless it is listed in @NewItemReviews: those are created here
-- (department by name, default status In Review, 5 resubmittal days on Nick's instruction of 2026-12-07) and must not exist.
-- Shape: a review type made in the Admin UI on 2026-12-07 and one the setup API made (docs/evidence/phase-4/
-- library-objects-scan.md); 42 of the action's 48 columns are the same in both. Blank text is an empty string, as the
-- application saves it. No review set is created (it is optional).
-- The tool owns the transaction, XACT_ABORT and the cache queue; this file holds guards and writes only.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy)
    THROW 52871, 'The author user was not found', 1;
IF EXISTS (SELECT 1 FROM PLSUBMITTALTYPE WHERE PLSUBMITTALTYPEID = @ReviewTypeId OR TYPENAME = @Name)
    THROW 52872, 'A review type with this id or name already exists - nothing applied', 1;
IF @DaysUntilDue <> '' AND (TRY_CAST(@DaysUntilDue AS int) IS NULL OR TRY_CAST(@DaysUntilDue AS int) < 0)
    THROW 52873, 'Days until due must be a whole number from 0', 1;
IF EXISTS (SELECT 1 FROM WFACTION WHERE WFACTIONID = @ActionId)
   OR EXISTS (SELECT 1 FROM SYSTEMTASKTYPESUBMITTALTYPE WHERE SYSTEMTASKTYPESUBMITTALTYPEID IN
                  (SELECT j.Id FROM OPENJSON(@SystemTasks) WITH (Id char(36) '$.id') j))
   OR EXISTS (SELECT 1 FROM PLSUBMITTALTYPEITEMREVIEWTYPEX WHERE PLSUBMITTALTYPEITEMREVWTYPXID IN
                  (SELECT j.BridgeId FROM OPENJSON(@ItemReviews) WITH (BridgeId char(36) '$.bridge_id') j))
    THROW 52874, 'A new id is already in use', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@NewItemReviews) WITH (Id char(36) '$.id', Name nvarchar(100) '$.name') n
           WHERE EXISTS (SELECT 1 FROM PLITEMREVIEWTYPE r WHERE r.PLITEMREVIEWTYPEID = n.Id OR r.NAME = n.Name))
    THROW 52876, 'A new item review type already exists by id or name - nothing applied', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@NewItemReviews) WITH (Department nvarchar(100) '$.department') n
           WHERE (SELECT COUNT(*) FROM DEPARTMENT d WHERE d.NAME = n.Department) <> 1)
    THROW 52877, 'The department of a new item review type is missing or matches more than one - nothing applied', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@NewItemReviews)) AND (SELECT COUNT(*) FROM PLITEMREVIEWSTATUS WHERE NAME = 'In Review') <> 1
    THROW 52878, 'The default item review status In Review is missing or ambiguous', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@ItemReviews) WITH (Name nvarchar(100) '$.name') j
           WHERE j.Name NOT IN (SELECT n.Name FROM OPENJSON(@NewItemReviews) WITH (Name nvarchar(100) '$.name') n)
             AND (SELECT COUNT(*) FROM PLITEMREVIEWTYPE r WHERE r.NAME = j.Name) <> 1)
    THROW 52875, 'An item review type named in the list is missing or matches more than one - nothing applied', 1;

-- 0. The item review types that do not exist yet, as the Admin UI's defaults leave the unstated settings
INSERT INTO PLITEMREVIEWTYPE (PLITEMREVIEWTYPEID, NAME, DESCRIPTION, DEPARTMENTID, PLITEMREVIEWSTATUSID,
    DAYSUNTILDUE, RESUMITALDAYSUNTILDUE, INHERITSUBMITALDUE, CODENAME, CODEURL, REASSIGNTOWHOCOMPLETEDREVIEW,
    HIDERECOMMENDATIONS, HIDECORRECTIONS, HIDECONDITIONS, ASSIGNTOOBJECT, LASTCHANGEDBY)
SELECT n.Id, n.Name, '', (SELECT d.DEPARTMENTID FROM DEPARTMENT d WHERE d.NAME = n.Department),
       (SELECT s.PLITEMREVIEWSTATUSID FROM PLITEMREVIEWSTATUS s WHERE s.NAME = 'In Review'),
       n.Days, 5, 0, '', '', 0, 0, 0, 0, 1, @ChangedBy
FROM OPENJSON(@NewItemReviews) WITH (Id char(36) '$.id', Name nvarchar(100) '$.name',
                                      Department nvarchar(100) '$.department', Days int '$.days') n;

-- 1. The review type (copy failed item reviews on, as the Admin UI saves it)
INSERT INTO PLSUBMITTALTYPE (PLSUBMITTALTYPEID, TYPENAME, DESCRIPTION, DAYSUNTILDUE, COPYFAILEDITEMREVIEW,
    LASTCHANGEDBY)
VALUES (@ReviewTypeId, @Name, @Description, TRY_CAST(NULLIF(@DaysUntilDue, '') AS int), 1, @ChangedBy);

-- 2. Its Receive Submittal action, as the application creates it
INSERT INTO WFACTION (WFACTIONID, NAME, DESCRIPTION, WFACTIONTYPEID, PASSDESCRIPTION, FAILDESCRIPTION, ALLOWREDO,
    REDODESCRIPTION, DAYSTOCOMPLETE, PLSUBMITTALTYPEID, WORKFLOWCOMPLETETYPEID, COMPUTEFEEACTIONTYPEID, LASTCHANGEDBY)
VALUES (@ActionId, @Name, @Description, 1, 'Approved', 'Denied; No Re-submit', 1, 'Requires Re-submit',
        TRY_CAST(NULLIF(@DaysUntilDue, '') AS int), @ReviewTypeId, 3, 0, @ChangedBy);

-- 3. Its two system task rows (system task types 2 and 3), inactive
INSERT INTO SYSTEMTASKTYPESUBMITTALTYPE (SYSTEMTASKTYPESUBMITTALTYPEID, SYSTEMTASKTYPEID, PLSUBMITTALTYPEID, ACTIVE,
    PROCESSTYPE, DAYSUNTILDUE, AUTOCLOSESESSION)
SELECT j.Id, j.TaskType, @ReviewTypeId, 0, 0, 0, 0
FROM OPENJSON(@SystemTasks) WITH (Id char(36) '$.id', TaskType int '$.task_type') j;

-- 4. The links, in the stated order
INSERT INTO PLSUBMITTALTYPEITEMREVIEWTYPEX (PLSUBMITTALTYPEITEMREVWTYPXID, PLSUBMITTALTYPEID, PLITEMREVIEWTYPEID,
    PRIORITY, AUTOADD)
SELECT j.BridgeId, @ReviewTypeId, (SELECT r.PLITEMREVIEWTYPEID FROM PLITEMREVIEWTYPE r WHERE r.NAME = j.Name),
       j.Priority, j.AutoAdd
FROM OPENJSON(@ItemReviews) WITH (BridgeId char(36) '$.bridge_id', Name nvarchar(100) '$.name',
                                   Priority int '$.priority', AutoAdd int '$.auto_add') j;
