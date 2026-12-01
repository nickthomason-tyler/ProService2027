-- Phase 0 proving queries: the EnerGov release on this environment
-- Read-only. Run with: python3 <CSProServices>/connections/epl_sql.py --env <ProServices2027 .env> query --file <this file>

-- REL-1 Latest entries in the release history
SELECT TOP 3 VERSIONCHANGEDTO, CHANGEDATE, SHORTDESCRIPTION
FROM RELEASEHISTORY
ORDER BY CHANGEDATE DESC;

-- REL-2 The server build setting (a version string, not an address)
SELECT NAME, STRINGVALUE
FROM SETTINGS
WHERE NAME = 'EnerGovEnterpriseServerBuild';
