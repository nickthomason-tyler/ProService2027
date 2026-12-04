-- fee-template-create rollback: removes the template, its template fees and their condition groups.
-- Refuses once a work class uses the template or fees were computed from it. The library fees are not touched.
-- The tool owns the transaction, XACT_ABORT and the cache queue.
IF EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS WHERE CAFEETEMPLATEID = @TemplateId OR RENEWALFEETEMPLATEID = @TemplateId)
    THROW 52851, 'A work class still uses this fee template', 1;
IF EXISTS (SELECT 1 FROM CACOMPUTEDFEE WHERE CAFEETEMPLATEFEEID IN
               (SELECT j.Id FROM OPENJSON(@Fees) WITH (Id char(36) '$.id') j))
    THROW 52852, 'Fees were computed from this template', 1;
DELETE FROM CAFEETEMPLATEFEE WHERE CAFEETEMPLATEID = @TemplateId;
DELETE FROM CACONDITIONGROUP WHERE CACONDITIONGROUPID IN
    (SELECT j.GroupId FROM OPENJSON(@Fees) WITH (GroupId char(36) '$.group_id') j);
DELETE FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;
