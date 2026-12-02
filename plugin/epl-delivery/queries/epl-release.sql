-- The EnerGov releases applied to this environment, newest first. RELEASEHISTORY proven by REL-1 and FU-1.
SELECT TOP (5) rh.VERSIONCHANGEDTO, rh.CHANGEDATE
FROM dbo.RELEASEHISTORY AS rh
ORDER BY rh.CHANGEDATE DESC;
