-- combo-box-template-create rollback: removes the template and its values.
-- Refuses once a custom field uses the template. The tool owns the transaction, XACT_ABORT and the cache queue.
IF EXISTS (SELECT 1 FROM CUSTOMFIELD WHERE FKGCUSTOMFIELDTEMPLATE = @TemplateId)
    THROW 52851, 'A custom field still uses this combo box template', 1;
DELETE FROM CUSTOMFIELDTEMPLATEITEM WHERE FKGCUSTOMFIELDTEMPLATE = @TemplateId;
DELETE FROM CUSTOMFIELDTEMPLATE WHERE GCUSTOMFIELDTEMPLATE = @TemplateId;
