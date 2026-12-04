-- US-2: USERS.ID is the login name and is unique, so a login resolves to at most one SUSERGUID. Counts only.
SELECT COUNT(*) AS Users, COUNT(DISTINCT ID) AS DistinctIds, COUNT(DISTINCT LOWER(ID)) AS DistinctLowerIds,
       SUM(CASE WHEN BACTIVE = 1 THEN 1 ELSE 0 END) AS ActiveUsers
FROM USERS;
