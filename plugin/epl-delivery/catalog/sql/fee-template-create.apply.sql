-- fee-template-create: a fee template with its template fees, one empty condition group per fee.
-- Shape: the proven fence permit fee template (CSProServices changes/2026-11-03-fence-3), with the ids, the author
-- and the fee list as parameters. Every fee always fires (an empty AND group) and has no inputs.
-- The tool owns the transaction, XACT_ABORT and the cache queue; this file holds guards and writes only.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy)
    THROW 52801, 'The author user was not found', 1;
IF EXISTS (SELECT 1 FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId OR CAFEETEMPLATENAME = @Name)
    THROW 52802, 'A fee template with this id or name already exists - nothing applied', 1;
IF EXISTS (
    SELECT 1
    FROM OPENJSON(@Fees) WITH (LibraryFee nvarchar(50) '$.library_fee') j
    LEFT JOIN CAFEE c ON c.NAME = j.LibraryFee
    GROUP BY j.LibraryFee
    HAVING COUNT(c.CAFEEID) <> 1)
    THROW 52803, 'A library fee named in the list is missing or ambiguous', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Fees) WITH (FeeName nvarchar(4000) '$.name') j WHERE LEN(j.FeeName) > 50 OR LEN(j.FeeName) = 0)
    THROW 52805, 'A template fee name must be 1 to 50 characters', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Fees) WITH (Hidden int '$.hidden', Online int '$.online') j
           WHERE j.Hidden NOT IN (0, 1) OR j.Online NOT IN (0, 1))
    THROW 52806, 'hidden and online must be 0 or 1', 1;
IF EXISTS (SELECT 1 FROM CACONDITIONGROUP WHERE CACONDITIONGROUPID IN
               (SELECT j.GroupId FROM OPENJSON(@Fees) WITH (GroupId char(36) '$.group_id') j))
   OR EXISTS (SELECT 1 FROM CAFEETEMPLATEFEE WHERE CAFEETEMPLATEFEEID IN
               (SELECT j.Id FROM OPENJSON(@Fees) WITH (Id char(36) '$.id') j))
    THROW 52804, 'A new id is already in use', 1;

-- 1. Template (entity 1 = Permit; flags as the sandbox's own templates)
INSERT INTO CAFEETEMPLATE (CAFEETEMPLATEID, CAENTITYID, CAFEETEMPLATENAME, ROWVERSION, LASTCHANGEDON, LASTCHANGEDBY,
    ISASKUSERADDREINSPECTIONFEES, ISAUTOINVOICEREINSPECTIONFEES, ISAUTOCHARGERECURRINGFEES, ISAUTOINVOICERECURRINGFEES,
    DAYSBEFOREEXPIRATIONDATE, ISADDUNINVOICEDFEES)
VALUES (@TemplateId, 1, @Name, 1, GETDATE(), @ChangedBy, 0, 0, 0, 0, NULL, 0);

-- 2. One empty condition group per fee (an empty AND group always fires)
INSERT INTO CACONDITIONGROUP (CACONDITIONGROUPID, PARENTCONDITIONGROUPID, ISORGROUP)
SELECT j.GroupId, NULL, 0
FROM OPENJSON(@Fees) WITH (GroupId char(36) '$.group_id') j;

-- 3. Template fees, each on its library fee
INSERT INTO CAFEETEMPLATEFEE (CAFEETEMPLATEFEEID, CAFEETEMPLATEID, CAFEEID, ISMANUAL, FEEDESCRIPTION, FEEORDER, FEEPRIORITY,
    FEENAME, CACONDITIONGROUPID, CAEXPRESSIONID, ISHIDDEN, ROUNDINGTYPEID, ROUNDINGVALUE, DISPLAYDEFAULTINPUT,
    DISPLAYSINGLEINPUT, INPUTHIDDEN, ISONLINE, ISDISABLE, ISREINSPECTIONFEE, ISRECURRINGFEE)
SELECT j.Id, @TemplateId, c.CAFEEID, 0, NULL, j.FeeOrder, 0, j.FeeName, j.GroupId, NULL, j.Hidden, 1, 0, 1, 0, 0, j.Online,
       0, 0, 0
FROM OPENJSON(@Fees) WITH (Id char(36) '$.id', LibraryFee nvarchar(50) '$.library_fee', FeeName nvarchar(50) '$.name',
                           FeeOrder int '$.fee_order', GroupId char(36) '$.group_id', Hidden int '$.hidden',
                           Online int '$.online') j
JOIN CAFEE c ON c.NAME = j.LibraryFee;
