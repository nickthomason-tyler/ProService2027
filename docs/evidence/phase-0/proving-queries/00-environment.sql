-- Phase 0 proving queries: environment
-- Read-only. Run with: python3 <CSProServices>/connections/epl_sql.py --env <ProServices2027 .env> query --file <this file>
-- Server names are not recorded in tracked files. Record only the version facts.

-- ENV-1 Database engine and version
SELECT SERVERPROPERTY('ProductVersion') AS product_version,
       SERVERPROPERTY('ProductLevel') AS product_level,
       SERVERPROPERTY('Edition') AS edition,
       DB_NAME() AS database_name;

-- ENV-2 Candidate places for the EnerGov release (ROWVERSION counters excluded)
SELECT c.TABLE_NAME, c.COLUMN_NAME
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE (c.TABLE_NAME LIKE '%VERSION%' OR c.COLUMN_NAME LIKE '%VERSION%')
  AND c.COLUMN_NAME <> 'ROWVERSION'
  AND c.TABLE_NAME NOT LIKE 'CUSTOMSAVER%'
ORDER BY c.TABLE_NAME, c.COLUMN_NAME;

-- ENV-3 Candidate settings tables for the fingerprint (the EnerGov application URL setting)
SELECT c.TABLE_NAME, c.COLUMN_NAME
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_NAME LIKE '%SETTING%' OR c.TABLE_NAME LIKE '%PREFERENCE%' OR c.TABLE_NAME LIKE '%SYSTEMCONFIG%'
ORDER BY c.TABLE_NAME, c.COLUMN_NAME;
