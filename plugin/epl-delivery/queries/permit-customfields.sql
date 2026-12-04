-- Custom fields for one permit type (all work classes, or one): internal AND online layouts
-- -> fields, grouped by owning tab (recursive walk up FKGPARENTCONTROL to a TabItem, type 5).
-- Ported from Sub_CustomFieldDetail.rdl; adds the online layout, field type names, picklists.
-- Each CUSTOMFIELD sits on exactly one layout; values are stored one column per field in
-- CUSTOMSAVERPERMITMANAGEMENT* (column name = CUSTOMFIELD.SFIELDNAME = FieldCode below;
-- SCUSTOMFIELD is the display name). Fee inputs (type 2) reference FieldCode.
-- params: PermitType=Building (Non-Residential); WorkClass=New

WITH Targets AS (
    SELECT wc.NAME AS WorkClassName, roles.LayoutRole, roles.LayoutID
    FROM PMPERMITTYPEWORKCLASS ptwc
    JOIN PMPERMITTYPE pt      ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
    JOIN PMPERMITWORKCLASS wc ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
    CROSS APPLY (VALUES ('Internal', ptwc.CUSTOMFIELDLAYOUTID), ('Online', ptwc.ONLINECUSTOMFIELDLAYOUTID)) roles(LayoutRole, LayoutID)
    WHERE roles.LayoutID IS NOT NULL
      AND (pt.NAME = @PermitType OR pt.PMPERMITTYPEID = @PermitType)
      AND (@WorkClass = N'' OR wc.NAME = @WorkClass OR wc.PMPERMITWORKCLASSID = @WorkClass)
),
LayoutObjects AS (
    SELECT cfo.* FROM CUSTOMFIELDOBJECT cfo
    WHERE cfo.FKGCUSTOMFIELDLAYOUT IN (SELECT LayoutID FROM Targets)
),
ParentChain AS (
    SELECT o.GCUSTOMFIELD AS LeafID, o.GCUSTOMFIELD AS CurrentID, o.FKGPARENTCONTROL AS ParentID, 0 AS Depth
    FROM LayoutObjects o
    UNION ALL
    SELECT pc.LeafID, parent.GCUSTOMFIELD, parent.FKGPARENTCONTROL, pc.Depth + 1
    FROM ParentChain pc
    JOIN CUSTOMFIELDOBJECT parent ON parent.GCUSTOMFIELD = pc.ParentID
    WHERE pc.Depth < 10
),
LeafTab AS (
    SELECT LeafID, TabName FROM (
        SELECT pc.LeafID, tab.SLABEL AS TabName,
               ROW_NUMBER() OVER (PARTITION BY pc.LeafID ORDER BY pc.Depth) AS rn
        FROM ParentChain pc
        JOIN CUSTOMFIELDOBJECT tab ON tab.GCUSTOMFIELD = pc.CurrentID AND tab.FKCUSTOMFIELDLAYOUTCONTROLTYPE = 5
    ) ranked WHERE rn = 1
)
SELECT
    t.WorkClassName, t.LayoutRole,
    cfl.SNAME AS LayoutName, mods.MODULENAME AS LayoutModule,
    ISNULL(lt.TabName, '(General)') AS Tab,
    cfo.IPOSITION AS Position,
    cfo.SLABEL AS Label,
    cf.SCUSTOMFIELD AS FieldName,
    cf.SFIELDNAME AS FieldCode,
    ftype.SNAME AS FieldType,
    ctl.SNAME AS ControlType, ctl.BHASDATA AS IsDataControl,
    cfo.FIELDLENGTH, cfo.SFIELDTIP AS FieldTip,
    cf.BISPICKLIST AS IsPicklist,
    (SELECT COUNT(*) FROM CUSTOMFIELDPICKLIST pl JOIN CUSTOMFIELDPICKLISTITEM pli ON pli.FKGCUSTOMFIELDPICKLIST = pl.GCUSTOMFIELDPICKLIST
      WHERE pl.FKGCUSTOMFIELD = cf.GCUSTOMFIELD) AS PicklistItems,
    cfo.BISREQUIRED AS IsRequired, cfo.ISACTIVE AS IsActive, cfo.SDEFAULTVALUE AS DefaultValue,
    cfl.GCUSTOMFIELDLAYOUTS AS LayoutID, cf.GCUSTOMFIELD AS FieldID
FROM Targets t
JOIN CUSTOMFIELDLAYOUT cfl     ON cfl.GCUSTOMFIELDLAYOUTS = t.LayoutID
LEFT JOIN CUSTOMFIELDMODULES mods ON mods.CUSTOMFIELDMODULEID = cfl.CUSTOMFIELDMODULEID
JOIN CUSTOMFIELDOBJECT cfo     ON cfo.FKGCUSTOMFIELDLAYOUT = cfl.GCUSTOMFIELDLAYOUTS
JOIN CUSTOMFIELD cf            ON cf.GCUSTOMFIELD = cfo.FKGCUSTOMFIELD
LEFT JOIN CUSTOMFIELDTYPE ftype ON ftype.ICUSTOMFIELDTYPE = cf.FKICUSTOMFIELDTYPE
LEFT JOIN CUSTOMFIELDLAYOUTCONTROLTYPE ctl ON ctl.ICUSTOMFIELDLAYOUTCONTROLTYPE = cfo.FKCUSTOMFIELDLAYOUTCONTROLTYPE
LEFT JOIN LeafTab lt           ON lt.LeafID = cfo.GCUSTOMFIELD
ORDER BY t.WorkClassName, t.LayoutRole, ISNULL(lt.TabName, '(General)'), cfo.IPOSITION
OPTION (MAXRECURSION 20);
