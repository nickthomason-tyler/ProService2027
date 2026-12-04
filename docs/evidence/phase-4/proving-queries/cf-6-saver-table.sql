-- CF-6 (phase 4b): which CUSTOMSAVERPERMITMANAGEMENT table holds the value of a custom field on a permit type's layout,
-- and does it follow PMPERMITTYPE.TABLENAME? One row per (permit type TABLENAME, saver table that has a column named
-- after a field on a layout the type's work classes use), with how many distinct field names match.
WITH used AS (
    SELECT DISTINCT p.TABLENAME, cf.SFIELDNAME
    FROM PMPERMITTYPEWORKCLASS l
    JOIN PMPERMITTYPE p ON p.PMPERMITTYPEID = l.PMPERMITTYPEID
    JOIN CUSTOMFIELDOBJECT o ON o.FKGCUSTOMFIELDLAYOUT = l.CUSTOMFIELDLAYOUTID
    JOIN CUSTOMFIELD cf ON cf.GCUSTOMFIELD = o.FKGCUSTOMFIELD
    WHERE cf.FKICUSTOMFIELDTYPE IN (4, 5))
SELECT ISNULL(u.TABLENAME, '(null)') AS PermitTypeTableName, t.name AS SaverTable,
       COUNT(DISTINCT u.SFIELDNAME) AS FieldsWithAColumnHere
FROM used u
JOIN sys.tables t ON t.name LIKE 'CUSTOMSAVERPERMITMANAGEMENT%'
JOIN sys.columns c ON c.object_id = t.object_id AND c.name = u.SFIELDNAME
GROUP BY u.TABLENAME, t.name
ORDER BY u.TABLENAME, t.name;
