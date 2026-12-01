-- Phase 0 proving queries: fee
-- Read-only. Run with: python3 <CSProServices>/connections/epl_sql.py --env <ProServices2027 .env> query --file <this file>
-- Leads: data-model.md section 4, ECHO-CX ssrs/README.md (fee bridge, GL and payment tables).
-- Tables: CAFEETEMPLATE, CAFEETEMPLATEFEE, CAFEETEMPLATEFEEINPUT, CAFEE, CAFEESETUP, CASCHEDULE, CACONDITIONGROUP, CACONDITION, CAFEEGLACCOUNTXREF, CAPAYMENTMETHOD

-- FE-1 Columns, types and nullability
SELECT c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, c.IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_NAME IN ('CAFEETEMPLATE', 'CAFEETEMPLATEFEE', 'CAFEETEMPLATEFEEINPUT', 'CAFEE', 'CAFEESETUP', 'CASCHEDULE', 'CACONDITIONGROUP', 'CACONDITION', 'CAFEEGLACCOUNTXREF', 'CAPAYMENTMETHOD')
ORDER BY c.TABLE_NAME, c.ORDINAL_POSITION;

-- FE-2 Primary keys
SELECT tc.TABLE_NAME, kcu.COLUMN_NAME
FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
  ON kcu.CONSTRAINT_NAME = tc.CONSTRAINT_NAME AND kcu.TABLE_NAME = tc.TABLE_NAME
WHERE tc.CONSTRAINT_TYPE = 'PRIMARY KEY' AND tc.TABLE_NAME IN ('CAFEETEMPLATE', 'CAFEETEMPLATEFEE', 'CAFEETEMPLATEFEEINPUT', 'CAFEE', 'CAFEESETUP', 'CASCHEDULE', 'CACONDITIONGROUP', 'CACONDITION', 'CAFEEGLACCOUNTXREF', 'CAPAYMENTMETHOD')
ORDER BY tc.TABLE_NAME, kcu.ORDINAL_POSITION;

-- FE-3 Foreign keys declared on these tables
SELECT OBJECT_NAME(fk.parent_object_id) AS child_table,
       COL_NAME(fkc.parent_object_id, fkc.parent_column_id) AS child_column,
       OBJECT_NAME(fk.referenced_object_id) AS parent_table,
       COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS parent_column
FROM sys.foreign_keys fk
JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
WHERE OBJECT_NAME(fk.parent_object_id) IN ('CAFEETEMPLATE', 'CAFEETEMPLATEFEE', 'CAFEETEMPLATEFEEINPUT', 'CAFEE', 'CAFEESETUP', 'CASCHEDULE', 'CACONDITIONGROUP', 'CACONDITION', 'CAFEEGLACCOUNTXREF', 'CAPAYMENTMETHOD')
ORDER BY child_table, child_column;

-- FE-4 Triggers on these tables (they fire on catalog writes)
SELECT OBJECT_NAME(t.parent_id) AS table_name, t.name AS trigger_name, t.is_disabled
FROM sys.triggers t
WHERE OBJECT_NAME(t.parent_id) IN ('CAFEETEMPLATE', 'CAFEETEMPLATEFEE', 'CAFEETEMPLATEFEEINPUT', 'CAFEE', 'CAFEESETUP', 'CASCHEDULE', 'CACONDITIONGROUP', 'CACONDITION', 'CAFEEGLACCOUNTXREF', 'CAPAYMENTMETHOD')
ORDER BY table_name, trigger_name;
