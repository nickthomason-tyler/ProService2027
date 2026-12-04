-- The configured state of one fee template, found by id or exact name: the template, then its template fees in
-- order, each with the library fee it uses. Shaped like the spec's fee_template and fee items (db/object_state.py).
-- params: Key = the template id or the exact template name
SELECT t.CAFEETEMPLATEID AS TemplateId, t.CAFEETEMPLATENAME AS TemplateName,
       f.FEEORDER AS FeeOrder, f.FEENAME AS FeeName, c.NAME AS LibraryFee,
       f.ISHIDDEN AS Hidden, f.ISONLINE AS Online
FROM CAFEETEMPLATE t
LEFT JOIN CAFEETEMPLATEFEE f ON f.CAFEETEMPLATEID = t.CAFEETEMPLATEID
LEFT JOIN CAFEE c ON c.CAFEEID = f.CAFEEID
WHERE t.CAFEETEMPLATEID = @Key OR t.CAFEETEMPLATENAME = @Key
ORDER BY t.CAFEETEMPLATEID, f.FEEORDER;
