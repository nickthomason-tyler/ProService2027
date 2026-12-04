-- custom-field-layout-create, rollback: removes the layout, its fields, controls, pick lists and pick list values.
-- The storage columns are dropped by the tool after this script, and only while no row holds a value.
-- Refuses while a work class still uses the layout.
IF NOT EXISTS (SELECT 1 FROM CUSTOMFIELDLAYOUT WHERE GCUSTOMFIELDLAYOUTS = @LayoutId)
    THROW 52871, 'The layout does not exist - nothing to remove', 1;
IF EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS
           WHERE CUSTOMFIELDLAYOUTID = @LayoutId OR ONLINECUSTOMFIELDLAYOUTID = @LayoutId)
    THROW 52872, 'A work class still uses the layout - remove it from the work class first', 1;

DELETE FROM CUSTOMFIELDPICKLISTITEM WHERE FKGCUSTOMFIELDPICKLIST IN
    (SELECT j.PickListId FROM OPENJSON(@Fields) WITH (PickListId char(36) '$.picklist_id') j);
DELETE FROM CUSTOMFIELDPICKLIST WHERE GCUSTOMFIELDPICKLIST IN
    (SELECT j.PickListId FROM OPENJSON(@Fields) WITH (PickListId char(36) '$.picklist_id') j);
DELETE FROM CUSTOMFIELDOBJECT WHERE GCUSTOMFIELD IN
    (SELECT j.Id FROM OPENJSON(@Fields) WITH (Id char(36) '$.id') j);
DELETE FROM CUSTOMFIELD WHERE GCUSTOMFIELD IN
    (SELECT j.Id FROM OPENJSON(@Fields) WITH (Id char(36) '$.id') j);
DELETE FROM CUSTOMFIELDLAYOUT WHERE GCUSTOMFIELDLAYOUTS = @LayoutId;
