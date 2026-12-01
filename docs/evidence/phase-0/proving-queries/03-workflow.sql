-- Phase 0 proving queries: workflow
-- Read-only. Run with: python3 <CSProServices>/connections/epl_sql.py --env <ProServices2027 .env> query --file <this file>
-- Leads: data-model.md section 3, ECHO-CX ssrs/README.md schema corrections.
-- Tables: WFTEMPLATE, WFTEMPLATESTEP, WFTEMPLATESTEPACTION, WFSTEP, WFACTION, WFSTEPTYPE

-- WF-1 Columns, types and nullability
SELECT c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, c.IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_NAME IN ('WFTEMPLATE', 'WFTEMPLATESTEP', 'WFTEMPLATESTEPACTION', 'WFSTEP', 'WFACTION', 'WFSTEPTYPE')
ORDER BY c.TABLE_NAME, c.ORDINAL_POSITION;

-- WF-2 Primary keys
SELECT tc.TABLE_NAME, kcu.COLUMN_NAME
FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
  ON kcu.CONSTRAINT_NAME = tc.CONSTRAINT_NAME AND kcu.TABLE_NAME = tc.TABLE_NAME
WHERE tc.CONSTRAINT_TYPE = 'PRIMARY KEY' AND tc.TABLE_NAME IN ('WFTEMPLATE', 'WFTEMPLATESTEP', 'WFTEMPLATESTEPACTION', 'WFSTEP', 'WFACTION', 'WFSTEPTYPE')
ORDER BY tc.TABLE_NAME, kcu.ORDINAL_POSITION;

-- WF-3 Foreign keys declared on these tables
SELECT OBJECT_NAME(fk.parent_object_id) AS child_table,
       COL_NAME(fkc.parent_object_id, fkc.parent_column_id) AS child_column,
       OBJECT_NAME(fk.referenced_object_id) AS parent_table,
       COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS parent_column
FROM sys.foreign_keys fk
JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
WHERE OBJECT_NAME(fk.parent_object_id) IN ('WFTEMPLATE', 'WFTEMPLATESTEP', 'WFTEMPLATESTEPACTION', 'WFSTEP', 'WFACTION', 'WFSTEPTYPE')
ORDER BY child_table, child_column;

-- WF-4 Triggers on these tables (they fire on catalog writes)
SELECT OBJECT_NAME(t.parent_id) AS table_name, t.name AS trigger_name, t.is_disabled
FROM sys.triggers t
WHERE OBJECT_NAME(t.parent_id) IN ('WFTEMPLATE', 'WFTEMPLATESTEP', 'WFTEMPLATESTEPACTION', 'WFSTEP', 'WFACTION', 'WFSTEPTYPE')
ORDER BY table_name, trigger_name;

-- WF-5 Workflow action types in use (proves the WFACTIONTYPEID meanings listed in the notes)
SELECT a.WFACTIONTYPEID, COUNT(*) AS action_count
FROM WFACTION a
GROUP BY a.WFACTIONTYPEID
ORDER BY a.WFACTIONTYPEID;
