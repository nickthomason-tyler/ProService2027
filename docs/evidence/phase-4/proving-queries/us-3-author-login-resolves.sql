-- US-3: the login given for the sandbox's changed_by_login matches exactly one active application user. Counts only.
SELECT COUNT(*) AS Matches, SUM(CASE WHEN BACTIVE = 1 THEN 1 ELSE 0 END) AS ActiveMatches
FROM USERS WHERE ID = N'<the sandbox changed_by_login>';
