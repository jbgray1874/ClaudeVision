-- add_accounts_2026-12-10.sql  -  changes ONLY our own migration table migration.XREF_SAGE_BPC
--
-- Finance (Claire, 10 Dec - SCRUM-394 / SCRUM-395): five customer accounts wanted in Sage X3 that the cross-reference
-- left out, each its own Sage account with its own accounting code from Finance's list (acccod.py):
--   * the three MAR accounts: "We need all 3 accounts in Sage, each with the setting" - MAR002 is MAR101 already;
--     MAR54 (non-assigned, STD) and MAR003 (assigned, ID) get their own codes
--   * the two BOT / two WBI / two TDG accounts: "we need both in Sage each with the relevant setting" - BOT and
--     WBI already have one Sage code per Access account; TDG02 is DEL101, TDG01 (non-assigned, STD) gets its own
--   * ESD01 and FSC01, left out on 18 Nov as ledger accounts - Finance wants them in Sage (IBS01 stays out)
-- None has anything open, so accounts_two_year_cutoff.py keeps them by name (FINANCE_KEEP), not by activity.
-- Codes: first three letters, then 1xx (Claire's convention), each checked free in SDI Mig and the cross-reference
-- on 10 Dec. Codes only - names are read from Access as it runs.
--
-- SAFE TO RE-RUN: it only ADDS an account that isn't there (by Access code or Sage code); it never deletes.
-- Explicit transaction and COMMIT, then checks. Run BEFORE the accounts and transaction extracts.
USE SDILive;
GO
SET NOCOUNT ON;
SET IMPLICIT_TRANSACTIONS OFF;
SET XACT_ABORT ON;
BEGIN TRANSACTION;

INSERT INTO migration.XREF_SAGE_BPC (ACCESS_CODE, SAGE_CODE, ACCESS_NAME, SAGE_NAME, MATCHED_BY)
SELECT p.ACCESS_CODE, p.SAGE_CODE, LTRIM(RTRIM(a.CUNAME)), LTRIM(RTRIM(a.CUNAME)), 'finance 10 Dec'
FROM (VALUES
    ('MAR54',  'MAR103'),
    ('MAR003', 'MAR104'),
    ('TDG01',  'DEL102'),
    ('ESD01',  'EAR100'),
    ('FSC01',  'HMR100')
) p (ACCESS_CODE, SAGE_CODE)
JOIN dbo.SL_ACCOUNTS a ON LTRIM(RTRIM(a.CUCODE)) COLLATE DATABASE_DEFAULT = p.ACCESS_CODE COLLATE DATABASE_DEFAULT
WHERE NOT EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPC x
                  WHERE LTRIM(RTRIM(x.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = p.ACCESS_CODE COLLATE DATABASE_DEFAULT
                     OR LTRIM(RTRIM(x.SAGE_CODE)) COLLATE DATABASE_DEFAULT = p.SAGE_CODE COLLATE DATABASE_DEFAULT);
DECLARE @c int = @@ROWCOUNT;

COMMIT TRANSACTION;
SELECT 'ADDED' AS [check], @c AS customers_added, '5 on the first run, 0 on a re-run' AS expected;
GO
-- after the commit, from the table itself
SELECT 'AFTER COMMIT' AS [check], x.ACCESS_CODE, x.SAGE_CODE, x.MATCHED_BY
FROM migration.XREF_SAGE_BPC x
WHERE x.ACCESS_CODE IN ('MAR54', 'MAR003', 'TDG01', 'ESD01', 'FSC01')
ORDER BY x.SAGE_CODE;
SELECT 'CLASHES' AS [check], COUNT(*) AS sage_codes_on_two_access_accounts, '0' AS expected
FROM (SELECT SAGE_CODE FROM migration.XREF_SAGE_BPC GROUP BY SAGE_CODE HAVING COUNT(*) > 1) d;
GO
