-- combo-box-template-create: a combo box template (the library list of values a combo box field uses) with its values.
-- Shape: the fence-1 template the setup API made, and one made in the Admin UI on 2026-12-07 (docs/evidence/phase-4/
-- library-objects-scan.md): one CUSTOMFIELDTEMPLATE row and one CUSTOMFIELDTEMPLATEITEM row per value. Every column
-- not named here is the application's default; blank text is an empty string, as the application saves it.
-- The tool owns the transaction, XACT_ABORT and the cache queue; this file holds guards and writes only.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy)
    THROW 52841, 'The author user was not found', 1;
IF EXISTS (SELECT 1 FROM CUSTOMFIELDTEMPLATE WHERE GCUSTOMFIELDTEMPLATE = @TemplateId OR TEMPLATENAME = @Name)
    THROW 52842, 'A combo box template with this id or name already exists - nothing applied', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Items) WITH (Value nvarchar(4000) '$.value') j
           WHERE LEN(j.Value) = 0 OR LEN(j.Value) > 50)
    THROW 52843, 'A value must be 1 to 50 characters', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Items) WITH (Value nvarchar(4000) '$.value') j
           GROUP BY j.Value HAVING COUNT(*) > 1)
    THROW 52844, 'Two values are the same', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Items) WITH (SortOrder int '$.order') j
           GROUP BY j.SortOrder HAVING COUNT(*) > 1)
    THROW 52845, 'Two values have the same order', 1;
IF EXISTS (SELECT 1 FROM CUSTOMFIELDTEMPLATEITEM WHERE GCUSTOMFIELDTEMPLATEITEM IN
               (SELECT j.Id FROM OPENJSON(@Items) WITH (Id char(36) '$.id') j))
    THROW 52846, 'A new id is already in use', 1;

-- 1. The template (control type 2 = combo box)
INSERT INTO CUSTOMFIELDTEMPLATE (GCUSTOMFIELDTEMPLATE, FKCUSTOMFIELDLAYOUTCONTROLTYPE, TEMPLATENAME, SDEFAULTVALUE,
    SFIELDTIP, ISACTIVE, BALLOWMULTIPLESELECTIONS, LASTCHANGEDBY)
VALUES (@TemplateId, 2, @Name, '', '', 1, 0, @ChangedBy);

-- 2. Its values
INSERT INTO CUSTOMFIELDTEMPLATEITEM (GCUSTOMFIELDTEMPLATEITEM, FKGCUSTOMFIELDTEMPLATE, SVALUE, IORDER, ISRETIRE)
SELECT j.Id, @TemplateId, j.Value, j.SortOrder, 0
FROM OPENJSON(@Items) WITH (Id char(36) '$.id', Value varchar(50) '$.value', SortOrder int '$.order') j;
