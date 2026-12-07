-- library-fee-create: a library fee (CAFEE) with the rows the application writes when it saves one: its setup
-- (CAFEESETUP), the modules it applies to (CAMODULEFEEXREF) and one GL row per payment method (CAFEEGLACCOUNTXREF).
-- Shape: the fence-1 fees the setup API made, and a fee made in the Admin UI on 2026-12-07 (docs/evidence/phase-4/
-- library-objects-scan.md). The columns not named here take the table defaults, which equal the application's.
-- A Fixed fee only. A GL account the spec does not state falls back to the placeholder account PENDING ASSIGNMENT
-- (decision DC-01); a stated account that does not exist, or a missing placeholder, stops the script.
-- The tool owns the transaction, XACT_ABORT and the cache queue; this file holds guards and writes only.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy)
    THROW 52811, 'The author user was not found', 1;
IF EXISTS (SELECT 1 FROM CAFEE WHERE CAFEEID = @FeeId OR NAME = @Name)
    THROW 52812, 'A library fee with this id or name already exists - nothing applied', 1;
IF @ComputationType <> 3
    THROW 52813, 'Only a Fixed fee (computation type 3) is built', 1;
IF TRY_CAST(@Amount AS money) IS NULL OR TRY_CAST(@Minimum AS money) IS NULL OR TRY_CAST(@Maximum AS money) IS NULL
   OR TRY_CAST(@Amount AS money) < 0 OR TRY_CAST(@Minimum AS money) < 0 OR TRY_CAST(@Maximum AS money) < 0
    THROW 52814, 'Amount, minimum and maximum must be amounts of zero or more', 1;
IF TRY_CAST(@Maximum AS money) > 0 AND TRY_CAST(@Minimum AS money) > TRY_CAST(@Maximum AS money)
    THROW 52815, 'The minimum is above the maximum', 1;
IF EXISTS (SELECT 1 FROM CAFEESETUP WHERE CAFEESETUPID = @SetupId)
   OR EXISTS (SELECT 1 FROM CAMODULEFEEXREF WHERE CAMODULEFEEXREFID IN
                  (SELECT j.Id FROM OPENJSON(@Modules) WITH (Id char(36) '$.id') j))
    THROW 52816, 'A new id is already in use', 1;
IF EXISTS (SELECT 1 FROM OPENJSON(@Modules) WITH (Module int '$.module') j
           WHERE NOT EXISTS (SELECT 1 FROM CAMODULE m WHERE m.CAMODULEID = j.Module))
    THROW 52817, 'A module in the list does not exist', 1;
IF NOT EXISTS (SELECT 1 FROM OPENJSON(@Modules))
    THROW 52818, 'A fee must apply to at least one module', 1;
IF NOT EXISTS (SELECT 1 FROM CAPAYMENTMETHOD)
    THROW 52819, 'There are no payment methods to give GL rows to', 1;

-- The schedule that holds the effective date: exactly one, or none when the spec states no date.
IF @EffectiveDate <> '' AND TRY_CAST(@EffectiveDate AS date) IS NULL
    THROW 52820, 'The effective date is not a date', 1;
IF @EffectiveDate <> '' AND (SELECT COUNT(*) FROM CASCHEDULE WHERE STARTDATE <= TRY_CAST(@EffectiveDate AS date)
        AND ENDDATE >= TRY_CAST(@EffectiveDate AS date)) <> 1
    THROW 52821, 'The effective date does not fall in exactly one fee schedule', 1;

-- GL accounts: the stated account number, or the placeholder. Exactly one account must match.
IF (SELECT COUNT(*) FROM GLACCOUNT WHERE ACCOUNTNUMBER = CASE WHEN @GlDebit = '' THEN 'PENDING ASSIGNMENT' ELSE @GlDebit END) <> 1
    THROW 52822, 'The debit GL account (or the PENDING ASSIGNMENT placeholder) is missing or ambiguous', 1;
IF (SELECT COUNT(*) FROM GLACCOUNT WHERE ACCOUNTNUMBER = CASE WHEN @GlCredit = '' THEN 'PENDING ASSIGNMENT' ELSE @GlCredit END) <> 1
    THROW 52823, 'The credit GL account (or the PENDING ASSIGNMENT placeholder) is missing or ambiguous', 1;

-- 1. The library fee
-- The application saves blank text as an empty string, not NULL (SETTLEMENTCODE on a fee made through the setup API
-- and on one made in the Admin UI; NOTES and ARFEECODE on the UI one), so the blanks here are empty strings.
INSERT INTO CAFEE (CAFEEID, NAME, DESCRIPTION, ACTIVE, LASTCHANGEDBY, CACOMPUTATIONTYPEID, NOTES, ARFEECODE,
    SETTLEMENTCODE)
VALUES (@FeeId, @Name, '', 1, @ChangedBy, @ComputationType, '', '', '');

-- 2. Its setup: amount, bounds, rounding as the application's own Fixed fees
INSERT INTO CAFEESETUP (CAFEESETUPID, CAFEEID, CASCHEDULEID, AMOUNT, MINIMUMAMOUNT, MAXIMUMAMOUNT, COMPUTATIONVALUE,
    COMPUTATIONVALUENAME, ROUNDINGTYPEID, ROUNDINGVALUE, LASTCHANGEDBY)
SELECT @SetupId, @FeeId,
       CASE WHEN @EffectiveDate = '' THEN NULL ELSE (SELECT CASCHEDULEID FROM CASCHEDULE
           WHERE STARTDATE <= TRY_CAST(@EffectiveDate AS date) AND ENDDATE >= TRY_CAST(@EffectiveDate AS date)) END,
       CAST(@Amount AS money), CAST(@Minimum AS money), CAST(@Maximum AS money), 0, '', 1, 0, @ChangedBy;

-- 3. The modules the fee applies to
INSERT INTO CAMODULEFEEXREF (CAMODULEFEEXREFID, CAMODULEID, CAFEEID)
SELECT j.Id, j.Module, @FeeId
FROM OPENJSON(@Modules) WITH (Id char(36) '$.id', Module int '$.module') j;

-- 4. One GL row per payment method, 100 percent to the debit and credit accounts
INSERT INTO CAFEEGLACCOUNTXREF (CAFEEGLACCOUNTXREFID, CAFEEID, DEBITGLACCOUNTID, CREDITGLACCOUNTID, CAPAYMENTTYPEID,
    CAPAYMENTMETHODID, PERCENTAGE)
SELECT NEWID(), @FeeId,
       (SELECT GLACCOUNTID FROM GLACCOUNT WHERE ACCOUNTNUMBER = CASE WHEN @GlDebit = '' THEN 'PENDING ASSIGNMENT' ELSE @GlDebit END),
       (SELECT GLACCOUNTID FROM GLACCOUNT WHERE ACCOUNTNUMBER = CASE WHEN @GlCredit = '' THEN 'PENDING ASSIGNMENT' ELSE @GlCredit END),
       p.CAPAYMENTTYPEID, p.CAPAYMENTMETHODID, 100
FROM CAPAYMENTMETHOD p;
