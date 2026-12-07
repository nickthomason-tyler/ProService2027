-- review-type-create rollback: removes the review type, its action, system task rows and links. The item review types
-- it linked are never touched.
-- Refuses once a workflow template uses the action. The tool owns the transaction, XACT_ABORT and the cache queue.
IF EXISTS (SELECT 1 FROM WFTEMPLATESTEPACTION WHERE WFACTIONID = @ActionId)
    THROW 52881, 'A workflow template uses this review type action', 1;
DELETE FROM PLSUBMITTALTYPEITEMREVIEWTYPEX WHERE PLSUBMITTALTYPEID = @ReviewTypeId;
DELETE FROM SYSTEMTASKTYPESUBMITTALTYPE WHERE PLSUBMITTALTYPEID = @ReviewTypeId;
DELETE FROM WFACTION WHERE WFACTIONID = @ActionId;
DELETE FROM PLSUBMITTALTYPE WHERE PLSUBMITTALTYPEID = @ReviewTypeId;
