-- custom-field-layout-create: a permit custom field layout with its fields and pick lists.
-- Shape: the proven fence-2 changeset (CSProServices changes/2026-11-03-fence-2-custom-fields), internal layout only,
-- with every id, name and position as a parameter. Two field kinds are built: a Text Box holding a whole number
-- (an int storage column) and a Combo Box whose values are copied from an existing combo box template by name (an
-- nvarchar(36) column). The storage columns are added by the tool after this script, as typed DDL steps.
-- The tool owns the transaction, XACT_ABORT and the cache queue; this file holds guards and writes only.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy)
    THROW 52831, 'The author user was not found', 1;
IF EXISTS (SELECT 1 FROM CUSTOMFIELDLAYOUT WHERE GCUSTOMFIELDLAYOUTS = @LayoutId OR SNAME = @Name)
    THROW 52832, 'A layout with this id or name already exists - nothing applied', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Fields) WITH (Template nvarchar(50) '$.template') j
           WHERE j.Template <> '' AND (SELECT COUNT(*) FROM CUSTOMFIELDTEMPLATE t
                                       WHERE t.TEMPLATENAME = j.Template AND t.FKCUSTOMFIELDLAYOUTCONTROLTYPE = 2
                                         AND t.ISACTIVE = 1) <> 1)
    THROW 52833, 'A combo box template named in the item is missing, is not an active combo box, or is ambiguous', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Fields) WITH (Template nvarchar(50) '$.template') j
           WHERE j.Template <> '' AND NOT EXISTS (
               SELECT 1 FROM CUSTOMFIELDTEMPLATE t JOIN CUSTOMFIELDTEMPLATEITEM ti
                   ON ti.FKGCUSTOMFIELDTEMPLATE = t.GCUSTOMFIELDTEMPLATE AND ti.ISRETIRE = 0
               WHERE t.TEMPLATENAME = j.Template))
    THROW 52834, 'A combo box template named in the item has no active values', 1;
IF EXISTS (SELECT 1 FROM CUSTOMFIELD WHERE SFIELDNAME IN
               (SELECT j.Name FROM OPENJSON(@Fields) WITH (Name nvarchar(50) '$.name') j))
    THROW 52835, 'A field name is already used by an existing custom field', 1;
IF EXISTS (SELECT 1 FROM sys.columns c JOIN sys.tables t ON t.object_id = c.object_id
           WHERE t.name LIKE 'CUSTOMSAVERPERMITMANAGEMENT%'
             AND c.name IN (SELECT j.Name FROM OPENJSON(@Columns) WITH (Name nvarchar(64) '$.name') j))
    THROW 52836, 'A field name is already a storage column of a custom value table', 1;
IF EXISTS (SELECT 1 FROM CUSTOMFIELD WHERE GCUSTOMFIELD IN
               (SELECT j.Id FROM OPENJSON(@Fields) WITH (Id char(36) '$.id') j))
   OR EXISTS (SELECT 1 FROM CUSTOMFIELDOBJECT WHERE GCUSTOMFIELD IN
               (SELECT j.Id FROM OPENJSON(@Fields) WITH (Id char(36) '$.id') j))
   OR EXISTS (SELECT 1 FROM CUSTOMFIELDPICKLIST WHERE GCUSTOMFIELDPICKLIST IN
               (SELECT j.PickListId FROM OPENJSON(@Fields) WITH (PickListId char(36) '$.picklist_id') j))
    THROW 52837, 'A new id is already in use', 1;
IF (SELECT COUNT(*) FROM sys.columns WHERE object_id = OBJECT_ID('dbo.CUSTOMSAVERPERMITMANAGEMENT'))
       + (SELECT COUNT(*) FROM OPENJSON(@Columns)) >= 1000
    THROW 52838, 'CUSTOMSAVERPERMITMANAGEMENT is near the column limit', 1;

-- 1. The layout (the insert trigger writes "Custom Field Layout Added")
INSERT INTO CUSTOMFIELDLAYOUT (GCUSTOMFIELDLAYOUTS, SNAME, CUSTOMFIELDMODULEID, WIDTH, HEIGHT, ISVERSION2, LASTCHANGEDBY,
    LASTCHANGEDON, ROWVERSION, ISHTMLEXPERIENCE, NUMBEROFCOLUMNS)
VALUES (@LayoutId, @Name, 2, 900, @Height, 0, @ChangedBy, GETDATE(), 1, 1, 1);

-- 2. The fields: a data field is a CUSTOMFIELD and a control on the layout; both carry the field's id
INSERT INTO CUSTOMFIELD (GCUSTOMFIELD, FKICUSTOMFIELDTYPE, SFIELDNAME, SCUSTOMFIELD, BISPICKLIST, BISWORKSHEET,
    FKGCUSTOMFIELDTEMPLATE, FKCUSTOMFIELDTABLE, FKCUSTOMFIELDTABLECOLREF, COLUMNOPERATOR)
SELECT j.Id, j.FieldType, j.Name, j.Label, CASE WHEN j.Template = '' THEN 0 ELSE 1 END, 0, t.GCUSTOMFIELDTEMPLATE,
    NULL, NULL, NULL
FROM OPENJSON(@Fields) WITH (Id char(36) '$.id', FieldType int '$.field_type', Name nvarchar(50) '$.name',
                             Label nvarchar(50) '$.label', Template nvarchar(50) '$.template') j
LEFT JOIN CUSTOMFIELDTEMPLATE t ON t.TEMPLATENAME = j.Template AND j.Template <> '';

INSERT INTO CUSTOMFIELDOBJECT (GCUSTOMFIELD, FKGCUSTOMFIELDLAYOUT, FKCUSTOMFIELDLAYOUTCONTROLTYPE, SLABEL, FLEFTPOS,
    FTOPPOS, FHEIGHT, FWIDTH, BISINTABCONTROL, IPOSITION, FKGCUSTOMFIELD, FKGPARENTCONTROL, TABINDEX, LABELDATA,
    SDEFAULTVALUE, SFIELDTIP, BISREQUIRED, FORMULA, ISLABELSURPRESSED, CUSTOMIMAGE, HYPERLINKDATA, COLUMNHEADERNAME,
    SPANACROSSCOLUMN, BFOOTER, COLUMNWIDTHS, NUMBEROFCOLUMNS, ISACTIVE, ISSYNCTOHUB, FIELDLENGTH)
SELECT j.Id, @LayoutId, j.ControlType, j.Label, 10, j.TopPos, j.Height, 220, 0, j.OrderNo, j.Id, NULL, j.OrderNo, '',
    ISNULL(t.SDEFAULTVALUE, ''), ISNULL(t.SFIELDTIP, ''), 0, '', 0, NULL, '', '', 0, 0, NULL, 1, 1, 0, 0
FROM OPENJSON(@Fields) WITH (Id char(36) '$.id', ControlType int '$.control_type', Label nvarchar(50) '$.label',
                             TopPos int '$.top', Height int '$.height', OrderNo int '$.order',
                             Template nvarchar(50) '$.template') j
LEFT JOIN CUSTOMFIELDTEMPLATE t ON t.TEMPLATENAME = j.Template AND j.Template <> '';

-- 3. A pick list per combo box field, with the template's active values copied
INSERT INTO CUSTOMFIELDPICKLIST (GCUSTOMFIELDPICKLIST, FKGCUSTOMFIELD, BALLOWMULTIPLESELECTIONS)
SELECT j.PickListId, j.Id, t.BALLOWMULTIPLESELECTIONS
FROM OPENJSON(@Fields) WITH (Id char(36) '$.id', PickListId char(36) '$.picklist_id',
                             Template nvarchar(50) '$.template') j
JOIN CUSTOMFIELDTEMPLATE t ON t.TEMPLATENAME = j.Template
WHERE j.Template <> '';

INSERT INTO CUSTOMFIELDPICKLISTITEM (GCUSTOMFIELDPICKLISTITEM, FKGCUSTOMFIELDPICKLIST, SVALUE, IORDER, ISRETIRE,
    FKCUSTOMFIELDTEMPLATEITEM)
SELECT LOWER(CONVERT(char(36), NEWID())), j.PickListId, ti.SVALUE, ti.IORDER, ti.ISRETIRE, ti.GCUSTOMFIELDTEMPLATEITEM
FROM OPENJSON(@Fields) WITH (PickListId char(36) '$.picklist_id', Template nvarchar(50) '$.template') j
JOIN CUSTOMFIELDTEMPLATE t ON t.TEMPLATENAME = j.Template
JOIN CUSTOMFIELDTEMPLATEITEM ti ON ti.FKGCUSTOMFIELDTEMPLATE = t.GCUSTOMFIELDTEMPLATE AND ti.ISRETIRE = 0
WHERE j.Template <> '';

-- 4. One pick list per combo box field, no more and no fewer
IF (SELECT COUNT(*) FROM CUSTOMFIELDPICKLIST WHERE GCUSTOMFIELDPICKLIST IN
        (SELECT j.PickListId FROM OPENJSON(@Fields) WITH (PickListId char(36) '$.picklist_id') j))
   <> (SELECT COUNT(*) FROM OPENJSON(@Fields) WITH (Template nvarchar(50) '$.template') j WHERE j.Template <> '')
    THROW 52839, 'The pick lists made do not match the combo box fields', 1;
