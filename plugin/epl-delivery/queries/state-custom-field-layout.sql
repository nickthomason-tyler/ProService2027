-- The configured state of one custom field layout, found by id or exact name: its controls in layout order with the
-- field behind each, its control and field type ids, and the combo box template its values came from.
-- Shaped like the spec's custom field layout item and its fields (db/object_state.py).
-- params: Key = the layout id or the exact layout name
SELECT l.GCUSTOMFIELDLAYOUTS AS LayoutId, l.SNAME AS LayoutName, o.IPOSITION AS [Order], o.SLABEL AS Label,
       f.SFIELDNAME AS FieldName, o.FKCUSTOMFIELDLAYOUTCONTROLTYPE AS ControlType, f.FKICUSTOMFIELDTYPE AS FieldType,
       t.TEMPLATENAME AS TemplateName
FROM CUSTOMFIELDLAYOUT l
LEFT JOIN CUSTOMFIELDOBJECT o ON o.FKGCUSTOMFIELDLAYOUT = l.GCUSTOMFIELDLAYOUTS
LEFT JOIN CUSTOMFIELD f ON f.GCUSTOMFIELD = o.FKGCUSTOMFIELD
LEFT JOIN CUSTOMFIELDTEMPLATE t ON t.GCUSTOMFIELDTEMPLATE = f.FKGCUSTOMFIELDTEMPLATE
WHERE l.GCUSTOMFIELDLAYOUTS = @Key OR l.SNAME = @Key
ORDER BY l.GCUSTOMFIELDLAYOUTS, o.IPOSITION;
