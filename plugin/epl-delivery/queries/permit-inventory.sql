-- Inventory: every permit type x work class with the templates/layouts it points at.
-- Use first to orient, find exact names/ids, and spot shared templates. The *Users columns
-- count how many type-work classes share each template/layout (>1 = shared; edits affect all).
-- PermitType: a name, an id, or empty for every permit type.
-- params: PermitType=
SELECT
    pt.NAME                     AS PermitType,
    pt.ACTIVE                   AS TypeActive,
    wc.NAME                     AS WorkClass,
    ptwc.ISACTIVE               AS WorkClassActive,
    wft.NAME                    AS WorkflowTemplate,
    cft.CAFEETEMPLATENAME       AS FeeTemplate,
    rft.CAFEETEMPLATENAME       AS RenewalFeeTemplate,
    cfl.SNAME                   AS CustomFieldLayout,
    ocfl.SNAME                  AS OnlineCustomFieldLayout,
    ptwc.INTERNETFLAG           AS AllowOnline,
    (SELECT COUNT(*) FROM PMPERMITTYPEWORKCLASS x WHERE x.WFTEMPLATEID = ptwc.WFTEMPLATEID)               AS WorkflowUsers,
    (SELECT COUNT(*) FROM PMPERMITTYPEWORKCLASS x WHERE x.CAFEETEMPLATEID = ptwc.CAFEETEMPLATEID)         AS FeeTemplateUsers,
    (SELECT COUNT(*) FROM PMPERMITTYPEWORKCLASS x WHERE x.CUSTOMFIELDLAYOUTID = ptwc.CUSTOMFIELDLAYOUTID) AS LayoutUsers,
    pt.PMPERMITTYPEID,
    ptwc.PMPERMITWORKCLASSID,
    ptwc.PMPERMITTYPEWORKCLASSID
FROM PMPERMITTYPE pt
LEFT JOIN PMPERMITTYPEWORKCLASS ptwc ON ptwc.PMPERMITTYPEID = pt.PMPERMITTYPEID
LEFT JOIN PMPERMITWORKCLASS wc       ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
LEFT JOIN WFTEMPLATE wft             ON wft.WFTEMPLATEID = ptwc.WFTEMPLATEID
LEFT JOIN CAFEETEMPLATE cft          ON cft.CAFEETEMPLATEID = ptwc.CAFEETEMPLATEID
LEFT JOIN CAFEETEMPLATE rft          ON rft.CAFEETEMPLATEID = ptwc.RENEWALFEETEMPLATEID
LEFT JOIN CUSTOMFIELDLAYOUT cfl      ON cfl.GCUSTOMFIELDLAYOUTS = ptwc.CUSTOMFIELDLAYOUTID
LEFT JOIN CUSTOMFIELDLAYOUT ocfl     ON ocfl.GCUSTOMFIELDLAYOUTS = ptwc.ONLINECUSTOMFIELDLAYOUTID
WHERE @PermitType = N'' OR pt.NAME = @PermitType OR pt.PMPERMITTYPEID = @PermitType
ORDER BY pt.NAME, wc.NAME;
