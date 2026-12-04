-- Audit: fee templates, fees, amounts and GL for Permitting. One row per finding.
-- Columns: Severity (ERROR|WARN|INFO) | CheckName | PermitType | WorkClass | Object | Detail
-- params: none
WITH usedtemplates AS (
    SELECT CAFEETEMPLATEID FROM PMPERMITTYPEWORKCLASS WHERE CAFEETEMPLATEID IS NOT NULL
    UNION SELECT RENEWALFEETEMPLATEID FROM PMPERMITTYPEWORKCLASS WHERE RENEWALFEETEMPLATEID IS NOT NULL
    UNION SELECT wa.CAFEETEMPLATEID FROM WFACTION wa WHERE wa.WFACTIONTYPEID = 20 AND wa.CAFEETEMPLATEID IS NOT NULL
),
usedfees AS (
    SELECT DISTINCT cft.CAFEETEMPLATENAME AS Template, fee.*
    FROM usedtemplates u
    JOIN CAFEETEMPLATE cft    ON cft.CAFEETEMPLATEID = u.CAFEETEMPLATEID
    JOIN CAFEETEMPLATEFEE ctf ON ctf.CAFEETEMPLATEID = cft.CAFEETEMPLATEID AND ctf.ISDISABLE = 0
    JOIN CAFEE fee            ON fee.CAFEEID = ctf.CAFEEID
)
SELECT Severity, CheckName, PermitType, WorkClass, Object, Detail FROM (
    SELECT 'ERROR' AS Severity, 'template-wrong-entity' AS CheckName, pt.NAME AS PermitType, wc.NAME AS WorkClass,
           cft.CAFEETEMPLATENAME AS Object, N'Fee template entity is ' + ent.NAME + N', not Permit' AS Detail
    FROM PMPERMITTYPEWORKCLASS ptwc
    JOIN PMPERMITTYPE pt ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
    JOIN PMPERMITWORKCLASS wc ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
    JOIN CAFEETEMPLATE cft ON cft.CAFEETEMPLATEID IN (ptwc.CAFEETEMPLATEID, ptwc.RENEWALFEETEMPLATEID)
    JOIN CAENTITY ent ON ent.CAENTITYID = cft.CAENTITYID
    WHERE cft.CAENTITYID <> 1

    UNION ALL
    SELECT 'WARN', 'template-has-no-fees', NULL, NULL, cft.CAFEETEMPLATENAME, N'Fee template in use has no enabled fees'
    FROM usedtemplates u JOIN CAFEETEMPLATE cft ON cft.CAFEETEMPLATEID = u.CAFEETEMPLATEID
    WHERE NOT EXISTS (SELECT 1 FROM CAFEETEMPLATEFEE f WHERE f.CAFEETEMPLATEID = cft.CAFEETEMPLATEID AND f.ISDISABLE = 0)

    UNION ALL
    SELECT 'WARN', 'inactive-fee-on-template', NULL, NULL, uf.Template + N' / ' + uf.NAME, N'Fee is inactive (CAFEE.ACTIVE = 0) but enabled on a template in use'
    FROM usedfees uf WHERE uf.ACTIVE = 0

    UNION ALL
    SELECT 'ERROR', 'fee-without-setup', NULL, NULL, uf.Template + N' / ' + uf.NAME, N'Fee has no CAFEESETUP row (no amount/rate)'
    FROM usedfees uf WHERE NOT EXISTS (SELECT 1 FROM CAFEESETUP s WHERE s.CAFEEID = uf.CAFEEID)

    UNION ALL
    SELECT 'WARN', 'fee-no-current-schedule', NULL, NULL, uf.Template + N' / ' + uf.NAME,
           N'Every CAFEESETUP row is on a fee schedule and none covers today'
    FROM usedfees uf
    WHERE EXISTS (SELECT 1 FROM CAFEESETUP s WHERE s.CAFEEID = uf.CAFEEID)
      AND NOT EXISTS (
          SELECT 1 FROM CAFEESETUP s LEFT JOIN CASCHEDULE sch ON sch.CASCHEDULEID = s.CASCHEDULEID
          WHERE s.CAFEEID = uf.CAFEEID
            AND (sch.CASCHEDULEID IS NULL OR (CAST(sch.STARTDATE AS date) <= CAST(GETDATE() AS date) AND CAST(sch.ENDDATE AS date) >= CAST(GETDATE() AS date))))

    UNION ALL
    SELECT 'WARN', 'fee-without-gl', NULL, NULL, uf.Template + N' / ' + uf.NAME, N'Fee has no GL distribution (CAFEEGLACCOUNTXREF)'
    FROM usedfees uf WHERE NOT EXISTS (SELECT 1 FROM CAFEEGLACCOUNTXREF g WHERE g.CAFEEID = uf.CAFEEID)

    UNION ALL
    SELECT 'WARN', 'gl-percent-not-100', NULL, NULL, MAX(uf.Template) + N' / ' + MAX(uf.NAME) + N' / ' + MAX(pm.NAME),
           N'GL distribution for this payment method totals ' + CAST(SUM(g.PERCENTAGE) AS nvarchar(20)) + N'%'
    FROM (SELECT DISTINCT CAFEEID, Template, NAME FROM usedfees) uf
    JOIN CAFEEGLACCOUNTXREF g ON g.CAFEEID = uf.CAFEEID
    LEFT JOIN CAPAYMENTMETHOD pm ON pm.CAPAYMENTMETHODID = g.CAPAYMENTMETHODID
    GROUP BY uf.CAFEEID, uf.Template, g.CAPAYMENTMETHODID
    HAVING SUM(g.PERCENTAGE) <> 100

    UNION ALL
    SELECT 'INFO', 'unused-permit-fee-template', NULL, NULL, cft.CAFEETEMPLATENAME,
           N'Permit fee template not used by any work class or Assess Fees action'
    FROM CAFEETEMPLATE cft
    WHERE cft.CAENTITYID = 1 AND cft.CAFEETEMPLATEID NOT IN (SELECT CAFEETEMPLATEID FROM usedtemplates)
) findings
ORDER BY CASE Severity WHEN 'ERROR' THEN 0 WHEN 'WARN' THEN 1 ELSE 2 END, CheckName, Object;
