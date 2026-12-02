-- Permit types whose name matches a LIKE pattern. PMPERMITTYPE columns proven by PT-1 (docs/epl-schema-notes.md).
SELECT pt.NAME, pt.PERMITPREFIX, pt.PMPERMITTYPEID
FROM dbo.PMPERMITTYPE AS pt
WHERE pt.NAME LIKE @NameLike
ORDER BY pt.NAME;
