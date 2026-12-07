-- inspection-type-create rollback: removes the inspection type, its action and its role security rows (module record
-- type 4). Refuses once a workflow template uses the action or an inspection uses the type.
-- The tool owns the transaction, XACT_ABORT and the cache queue.
IF EXISTS (SELECT 1 FROM WFTEMPLATESTEPACTION WHERE WFACTIONID = @ActionId)
    THROW 52901, 'A workflow template uses this inspection type action', 1;
IF EXISTS (SELECT 1 FROM IMINSPECTION WHERE IMINSPECTIONTYPEID = @InspectionTypeId)
    THROW 52902, 'An inspection uses this inspection type', 1;
DELETE FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = @InspectionTypeId AND MODULERECORDTYPEID = 4;
DELETE FROM WFACTION WHERE WFACTIONID = @ActionId;
DELETE FROM IMINSPECTIONTYPE WHERE IMINSPECTIONTYPEID = @InspectionTypeId;
