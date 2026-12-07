-- library-fee-create rollback: removes the library fee and the rows written with it (GL rows, modules, setup).
-- Refuses once a template fee uses it (which covers any fee computed from it), or when its setup rows changed after it was created.
-- The tool owns the transaction, XACT_ABORT and the cache queue.
IF EXISTS (SELECT 1 FROM CAFEETEMPLATEFEE WHERE CAFEEID = @FeeId)
    THROW 52831, 'A fee template still uses this library fee', 1;
IF EXISTS (SELECT 1 FROM CAFEESETUP WHERE CAFEEID = @FeeId AND CAFEESETUPID <> @SetupId)
    THROW 52832, 'The fee was changed after it was created (it has other setup rows); undo by hand in the Admin UI', 1;
DELETE FROM CAFEEGLACCOUNTXREF WHERE CAFEEID = @FeeId;
DELETE FROM CAMODULEFEEXREF WHERE CAFEEID = @FeeId;
DELETE FROM CAFEESETUP WHERE CAFEEID = @FeeId;
DELETE FROM CAFEE WHERE CAFEEID = @FeeId;
