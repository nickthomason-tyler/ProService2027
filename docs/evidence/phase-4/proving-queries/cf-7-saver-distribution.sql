-- CF-7 (phase 4b): is a field column in exactly one saver table, how full is each table, and does any lookup table map
-- a field to its saver table?
SELECT 'saver table columns' AS Probe, t.name AS Item, CAST(COUNT(*) AS varchar(20)) AS Value
FROM sys.tables t JOIN sys.columns c ON c.object_id = t.object_id
WHERE t.name LIKE 'CUSTOMSAVERPERMITMANAGEMENT%' GROUP BY t.name
UNION ALL
SELECT 'tables per field name', CAST(n AS varchar(10)), CAST(COUNT(*) AS varchar(20))
FROM (SELECT c.name, COUNT(DISTINCT t.name) AS n FROM sys.tables t JOIN sys.columns c ON c.object_id = t.object_id
      WHERE t.name LIKE 'CUSTOMSAVERPERMITMANAGEMENT%' AND c.name NOT IN ('CUSTOMSAVERID', 'GLOBALENTITYID') GROUP BY c.name) d
GROUP BY n
UNION ALL
SELECT 'distinct PMPERMITTYPE.TABLENAME', ISNULL(NULLIF(TABLENAME, ''), '(empty)'), CAST(COUNT(*) AS varchar(20))
FROM PMPERMITTYPE GROUP BY ISNULL(NULLIF(TABLENAME, ''), '(empty)')
UNION ALL
SELECT 'tables with SAVER in the name', t.name, ''
FROM sys.tables t WHERE t.name LIKE '%CUSTOMSAVER%' AND t.name NOT LIKE 'CUSTOMSAVERPERMITMANAGEMENT%'
UNION ALL
SELECT 'CUSTOMFIELD.FKCUSTOMFIELDTABLE used', ISNULL(CAST(FKCUSTOMFIELDTABLE AS varchar(40)), '(null)'), CAST(COUNT(*) AS varchar(20))
FROM CUSTOMFIELD GROUP BY FKCUSTOMFIELDTABLE;
