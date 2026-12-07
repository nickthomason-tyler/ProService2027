-- review-type-create rollback: removes the review type, its action, system task rows and links, and the item review
-- types it created (never the ones it only linked).
-- Refuses once a workflow template uses the action, or once anything else uses an item review type it created. The tool owns the transaction, XACT_ABORT and the cache queue.
IF EXISTS (SELECT 1 FROM WFTEMPLATESTEPACTION WHERE WFACTIONID = @ActionId)
    THROW 52881, 'A workflow template uses this review type action', 1;
IF EXISTS (SELECT 1 FROM PLITEMREVIEW WHERE PLITEMREVIEWTYPEID IN
               (SELECT n.Id FROM OPENJSON(@NewItemReviews) WITH (Id char(36) '$.id') n))
   OR EXISTS (SELECT 1 FROM PLSUBMITTALTYPEITEMREVIEWTYPEX WHERE PLSUBMITTALTYPEID <> @ReviewTypeId AND
              PLITEMREVIEWTYPEID IN (SELECT n.Id FROM OPENJSON(@NewItemReviews) WITH (Id char(36) '$.id') n))
    THROW 52883, 'A review or another review type uses an item review type this operation created', 1;
DELETE FROM PLSUBMITTALTYPEITEMREVIEWTYPEX WHERE PLSUBMITTALTYPEID = @ReviewTypeId;
DELETE FROM SYSTEMTASKTYPESUBMITTALTYPE WHERE PLSUBMITTALTYPEID = @ReviewTypeId;
DELETE FROM WFACTION WHERE WFACTIONID = @ActionId;
DELETE FROM PLSUBMITTALTYPE WHERE PLSUBMITTALTYPEID = @ReviewTypeId;
DELETE FROM PLITEMREVIEWTYPE WHERE PLITEMREVIEWTYPEID IN
    (SELECT n.Id FROM OPENJSON(@NewItemReviews) WITH (Id char(36) '$.id') n);
