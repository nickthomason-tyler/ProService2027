-- permit-type-create rollback: removes the permit type, its work class links, contact types and role security rows, and
-- the work classes this operation created (a work class that already existed is never touched).
-- Refuses once a permit of the type exists, a workflow action targets it, another permit type links a work class this
-- operation created, or the type's links changed after it was created.
-- The tool owns the transaction, XACT_ABORT and the cache queue.
IF EXISTS (SELECT 1 FROM PMPERMIT WHERE PMPERMITTYPEID = @PermitTypeId)
    THROW 52861, 'Permits of this type exist; void or delete them first', 1;
IF EXISTS (SELECT 1 FROM WFACTION WHERE PMPERMITTYPEID = @PermitTypeId)
    THROW 52862, 'A workflow action targets this permit type', 1;
IF EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS WHERE PMPERMITTYPEID <> @PermitTypeId AND PMPERMITWORKCLASSID IN
               (SELECT j.Id FROM OPENJSON(@WorkClasses) WITH (Id char(36) '$.id') j))
    THROW 52863, 'Another permit type now uses a work class this operation created', 1;
IF EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS WHERE PMPERMITTYPEID = @PermitTypeId AND PMPERMITTYPEWORKCLASSID NOT IN
               (SELECT j.LinkId FROM OPENJSON(@WorkClasses) WITH (LinkId char(36) '$.link_id') j))
    THROW 52864, 'The permit type was changed after it was created; undo by hand in the Admin UI', 1;
DELETE FROM PMCONTACTTYPEREF WHERE CONTACTTYPEEXTID IN
    (SELECT j.Id FROM OPENJSON(@Contacts) WITH (Id char(36) '$.id') j);
DELETE FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = @PermitTypeId AND MODULERECORDTYPEID = 1;
DELETE FROM PMPERMITTYPEWORKCLASS WHERE PMPERMITTYPEID = @PermitTypeId;
DELETE FROM PMPERMITWORKCLASS WHERE PMPERMITWORKCLASSID IN
    (SELECT j.Id FROM OPENJSON(@WorkClasses) WITH (Id char(36) '$.id') j);
DELETE FROM PMPERMITTYPE WHERE PMPERMITTYPEID = @PermitTypeId;
