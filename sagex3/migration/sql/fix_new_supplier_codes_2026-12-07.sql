-- fix_new_supplier_codes_2026-12-07.sql  -  changes ONLY our own migration table migration.XREF_SAGE_BPS
--
-- 8 Dec: add_open_accounts_to_xref.sql (7 Dec) numbered its 11 new SUPPLIERS from 100, like customers. Every supplier
-- in SDI Mig is numbered 5xx and every customer 1xx, and customers and suppliers share one code list in Sage X3, so a
-- supplier on a 1xx number could later collide with a new customer. This puts the 11 onto the next free 5xx number
-- (checked against both cross-references and SDI Mig's own customer and supplier lists on 7 Dec). Codes only.
-- The build applies the same correction to the 7 Dec extract (ref/supplier_code_corrections.csv), so no re-extract.
-- SAFE TO RE-RUN: each row changes only if it still holds the old code; 11 on the first run, 0 after.
USE SDILive;
GO
SET NOCOUNT ON;
SET IMPLICIT_TRANSACTIONS OFF;
SET XACT_ABORT ON;

BEGIN TRANSACTION;
UPDATE x SET x.SAGE_CODE = f.new_code
FROM migration.XREF_SAGE_BPS x
JOIN (VALUES
    ('BRC01', 'BRI102', 'BRI502'),
    ('CBE01', 'CHA104', 'CHA502'),
    ('DJE01', 'DAN100', 'DAN502'),
    ('DWE02', 'DIL100', 'DIL501'),
    ('KTH01', 'KAY100', 'KAY500'),
    ('LIA01', 'LIA100', 'LIA500'),
    ('LTE01', 'LIZ101', 'LIZ500'),
    ('MAL01', 'MAR103', 'MAR501'),
    ('OSL01', 'OPT100', 'OPT501'),
    ('SSL02', 'SPO100', 'SPO500'),
    ('TTE01', 'TOM100', 'TOM500')
) f (access_code, old_code, new_code)
  ON LTRIM(RTRIM(x.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = f.access_code
 AND LTRIM(RTRIM(x.SAGE_CODE)) COLLATE DATABASE_DEFAULT = f.old_code
WHERE x.MATCHED_BY = 'new account'
  AND NOT EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPS y
                  WHERE LTRIM(RTRIM(y.SAGE_CODE)) COLLATE DATABASE_DEFAULT = f.new_code)
  AND NOT EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPC y
                  WHERE LTRIM(RTRIM(y.SAGE_CODE)) COLLATE DATABASE_DEFAULT = f.new_code);
DECLARE @n int = @@ROWCOUNT;
COMMIT TRANSACTION;
SELECT 'CORRECTED' AS [check], @n AS suppliers_renumbered, '11 on the first run, 0 on a re-run' AS expected;
GO

-- after the commit: the 11, as they now stand
SELECT 'NOW' AS [check], LTRIM(RTRIM(x.ACCESS_CODE)) AS access_code, LTRIM(RTRIM(x.SAGE_CODE)) AS sage_code
FROM migration.XREF_SAGE_BPS x
WHERE LTRIM(RTRIM(x.ACCESS_CODE)) COLLATE DATABASE_DEFAULT IN ('BRC01', 'CBE01', 'DJE01', 'DWE02', 'KTH01', 'LIA01', 'LTE01', 'MAL01', 'OSL01', 'SSL02', 'TTE01')
ORDER BY 2;
SELECT 'SUPPLIERS NOT ON 5xx' AS [check], COUNT(*) AS how_many, 'expected 0' AS expected
FROM migration.XREF_SAGE_BPS x
WHERE TRY_CAST(RIGHT(LTRIM(RTRIM(x.SAGE_CODE)), 3) AS int) NOT BETWEEN 500 AND 599;
GO
