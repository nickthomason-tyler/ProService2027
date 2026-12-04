-- Fees for one permit type (all work classes, or one): main AND renewal fee templates ->
-- template fees -> fee, type, current amount/schedule, inputs, GL distribution.
-- Ported from Sub_FeeDetail.rdl; adds the renewal template, template-fee flags, AR accounts.
-- Fees (CAFEE) are SHARED library rows referenced by CAFEETEMPLATEFEE.
-- params: PermitType=Building (Non-Residential); WorkClass=New

SELECT
    wc.NAME AS WorkClassName,
    roles.TemplateRole,
    cft.CAFEETEMPLATENAME AS FeeTemplate,
    ctf.FEEORDER, ctf.FEEPRIORITY,
    ctf.FEENAME AS TemplateFeeName,
    fee.NAME AS FeeName, fee.ACTIVE AS FeeActive,
    computation.NAME AS FeeType,
    currentFee.RateOrAmount, currentFee.PerUnitDivisor, currentFee.MinAmount, currentFee.MaxAmount,
    currentFee.FeeScheduleName,
    feeInput.FeeInputs,
    cond.FiresWhen,
    ctf.ISMANUAL, ctf.ISHIDDEN, ctf.ISONLINE, ctf.ISDISABLE, ctf.ISRECURRINGFEE, ctf.ISREINSPECTIONFEE,
    fee.ISTAXFEE, fee.ISPRORATEFEE, fee.ISCPIFEE,
    STRING_AGG(pm.NAME, ', ') WITHIN GROUP (ORDER BY pm.NAME) AS PaymentMethods,
    debit.ACCOUNTNUMBER AS DebitGL, debit.NAME AS DebitGLName,
    credit.ACCOUNTNUMBER AS CreditGL, credit.NAME AS CreditGLName,
    glx.PERCENTAGE AS GLPercent,
    cft.CAFEETEMPLATEID, ctf.CAFEETEMPLATEFEEID, fee.CAFEEID
FROM PMPERMITTYPEWORKCLASS ptwc
JOIN PMPERMITTYPE pt        ON pt.PMPERMITTYPEID = ptwc.PMPERMITTYPEID
JOIN PMPERMITWORKCLASS wc   ON wc.PMPERMITWORKCLASSID = ptwc.PMPERMITWORKCLASSID
CROSS APPLY (VALUES ('Main', ptwc.CAFEETEMPLATEID), ('Renewal', ptwc.RENEWALFEETEMPLATEID)) roles(TemplateRole, TemplateID)
JOIN CAFEETEMPLATE cft      ON cft.CAFEETEMPLATEID = roles.TemplateID
JOIN CAFEETEMPLATEFEE ctf   ON ctf.CAFEETEMPLATEID = cft.CAFEETEMPLATEID
JOIN CAFEE fee              ON fee.CAFEEID = ctf.CAFEEID
JOIN CACOMPUTATIONTYPE computation ON computation.CACOMPUTATIONTYPEID = fee.CACOMPUTATIONTYPEID
OUTER APPLY (
    SELECT TOP (1)
        setup.AMOUNT AS RateOrAmount,            -- amount (Fixed), percent (Percentage), rate (Calculated)
        setup.COMPUTATIONVALUE AS PerUnitDivisor, -- "per N"; usually 1
        setup.MINIMUMAMOUNT AS MinAmount, setup.MAXIMUMAMOUNT AS MaxAmount,
        COALESCE(schedule.NAME, '(Default / no schedule)') AS FeeScheduleName
    FROM CAFEESETUP setup
    LEFT JOIN CASCHEDULE schedule ON schedule.CASCHEDULEID = setup.CASCHEDULEID
    WHERE setup.CAFEEID = fee.CAFEEID
      AND (
          schedule.CASCHEDULEID IS NULL
          OR (
              (schedule.STARTDATE IS NULL OR CAST(schedule.STARTDATE AS date) <= CAST(GETDATE() AS date))
              AND (schedule.ENDDATE IS NULL OR CAST(schedule.ENDDATE AS date) >= CAST(GETDATE() AS date))
          )
      )
    ORDER BY CASE WHEN schedule.CASCHEDULEID IS NULL THEN 1 ELSE 0 END, schedule.STARTDATE DESC, setup.LASTCHANGEDON DESC
) currentFee
OUTER APPLY (
    SELECT STRING_AGG(
        CASE
            WHEN NULLIF(LTRIM(RTRIM(input.INPUTFRIENDLYNAME)), '') IS NULL THEN input.INPUTVALUE
            WHEN NULLIF(LTRIM(RTRIM(input.INPUTVALUE)), '') IS NULL THEN input.INPUTFRIENDLYNAME
            ELSE input.INPUTFRIENDLYNAME + ' (' + input.INPUTVALUE + ')'
        END, '; ') WITHIN GROUP (ORDER BY input.INPUTFRIENDLYNAME, input.INPUTVALUE) AS FeeInputs
    FROM CAFEETEMPLATEFEEINPUT input
    WHERE input.CAFEETEMPLATEFEEID = ctf.CAFEETEMPLATEFEEID
) feeInput
OUTER APPLY (
    -- Flattened condition group (nested groups and AND/OR shown as ISORGROUP only) ⚠ OPERATORID not decoded
    SELECT STRING_AGG(
        CASE WHEN g.ISORGROUP = 1 THEN N'[OR] ' ELSE N'' END
        + COALESCE(c.OPERANDFRIENDLYNAME, c.CLASSNAME, N'?') + N' op' + CAST(c.OPERATORID AS nvarchar(10))
        + N' ' + COALESCE(cmppt.NAME, cmp.CONSTANTVALUE, c.OPERANDVALUE, N''), '; ') AS FiresWhen
    FROM CACONDITIONGROUP g
    JOIN CACONDITION c ON c.CACONDITIONGROUPID = g.CACONDITIONGROUPID
    LEFT JOIN CAEXPRESSION cmp ON cmp.CAEXPRESSIONID = c.COMPAREEXPRESSIONID
    LEFT JOIN PMPERMITTYPE cmppt ON cmppt.PMPERMITTYPEID = cmp.CONSTANTVALUE
    WHERE g.CACONDITIONGROUPID = ctf.CACONDITIONGROUPID OR g.PARENTCONDITIONGROUPID = ctf.CACONDITIONGROUPID
) cond
LEFT JOIN CAFEEGLACCOUNTXREF glx ON glx.CAFEEID = fee.CAFEEID
LEFT JOIN CAPAYMENTMETHOD pm     ON pm.CAPAYMENTMETHODID = glx.CAPAYMENTMETHODID
LEFT JOIN GLACCOUNT debit        ON debit.GLACCOUNTID = glx.DEBITGLACCOUNTID
LEFT JOIN GLACCOUNT credit       ON credit.GLACCOUNTID = glx.CREDITGLACCOUNTID
WHERE (pt.NAME = @PermitType OR pt.PMPERMITTYPEID = @PermitType)
  AND (@WorkClass = N'' OR wc.NAME = @WorkClass OR wc.PMPERMITWORKCLASSID = @WorkClass)
GROUP BY
    wc.NAME, roles.TemplateRole, cft.CAFEETEMPLATENAME, ctf.FEEORDER, ctf.FEEPRIORITY, ctf.FEENAME,
    fee.NAME, fee.ACTIVE, computation.NAME, currentFee.RateOrAmount, currentFee.PerUnitDivisor,
    currentFee.MinAmount, currentFee.MaxAmount, currentFee.FeeScheduleName, feeInput.FeeInputs, cond.FiresWhen,
    ctf.ISMANUAL, ctf.ISHIDDEN, ctf.ISONLINE, ctf.ISDISABLE, ctf.ISRECURRINGFEE, ctf.ISREINSPECTIONFEE,
    fee.ISTAXFEE, fee.ISPRORATEFEE, fee.ISCPIFEE,
    debit.ACCOUNTNUMBER, debit.NAME, credit.ACCOUNTNUMBER, credit.NAME, glx.PERCENTAGE,
    cft.CAFEETEMPLATEID, ctf.CAFEETEMPLATEFEEID, fee.CAFEEID
ORDER BY wc.NAME, roles.TemplateRole, ctf.FEEORDER;
