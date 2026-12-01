-- Phase 0 proving queries: stored procedures called by the fence POC
-- Read-only. Run with: python3 <CSProServices>/connections/epl_sql.py --env <ProServices2027 .env> query --file <this file>
-- Purpose: prove which tables each procedure writes before it goes on the in-bounds list.

-- PR-1 The procedures exist
SELECT o.name, o.type_desc, o.modify_date
FROM sys.objects o
WHERE o.name IN ('USP_OBJECTCACHESTAGING_INSERT_BULK', 'SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE');

-- PR-2 Tables and columns each procedure references, and whether it writes them
SELECT 'USP_OBJECTCACHESTAGING_INSERT_BULK' AS procedure_name, r.referenced_entity_name, r.referenced_minor_name, r.is_updated, r.is_selected
FROM sys.dm_sql_referenced_entities('dbo.USP_OBJECTCACHESTAGING_INSERT_BULK', 'OBJECT') r
UNION ALL
SELECT 'SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE', r.referenced_entity_name, r.referenced_minor_name, r.is_updated, r.is_selected
FROM sys.dm_sql_referenced_entities('dbo.SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE', 'OBJECT') r
ORDER BY 1, 2, 3;

-- PR-3 Full definitions, for review alongside PR-2
SELECT 'USP_OBJECTCACHESTAGING_INSERT_BULK' AS procedure_name, OBJECT_DEFINITION(OBJECT_ID('dbo.USP_OBJECTCACHESTAGING_INSERT_BULK')) AS definition
UNION ALL
SELECT 'SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE', OBJECT_DEFINITION(OBJECT_ID('dbo.SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE'));
