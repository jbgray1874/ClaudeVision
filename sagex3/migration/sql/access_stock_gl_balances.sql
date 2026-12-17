-- access_stock_gl_balances.sql - READ ONLY. Run on SDILive in SSMS (Results to File) and upload the output.
-- 17 Dec (SCRUM-414): the GL's stock balances at 30 November, worked out from Access instead of asking Finance,
-- and whether labour goes into stock. Column names come from the COLUMNS grid of access_bank_rec_discovery.sql
-- (run 17 Dec); nothing is guessed. Nothing is changed.
--   YEARS     which year code / period each date range sits in (so the 2026 periods are known, not assumed)
--   MOVE      every stock-related account (13xxxx, 59xxxx, and their department-prefixed versions), by year code and
--             period: debits, credits, net. 30 Nov balance = Claire's 31 Oct TB + period 11's net. Periods 1-10 of the
--             P&L accounts (591100, x592100) must equal Claire's 31 Oct TB year to date: that proves the source.
--   BYROUTINE the same accounts in 2026, by the Access posting routine (DET_BATCH_REF, e.g. ASCPOST007)
--   PAIRS     in 2026, which account is on the other side of each stock posting (the debit line and the credit line
--             of one posting sit next to each other with the same amount): shows whether labour is posted into stock
--   UNPAIRED  stock-account lines in 2026 that found no partner, so PAIRS can be checked for completeness
--   DETAIL2   what SL_PL_NL_DETAIL2 holds (row count, dates), only if it has the same date / account columns
--   VIEWCOLS  the columns of Access's trial balance, nominal account and stock reconciliation views / tables
--   VIEWDEF   how SDI's UDEF_nominal_and_stock_balances and Access's two stock reconciliation views are built
--   UDEFSAMPLE the first 50 rows of UDEF_nominal_and_stock_balances (last: cancel the query if it is slow)
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

DECLARE @from datetime = '2024-12-01';   -- covers the 2025 and 2026 years

-- one row per account side: the debit account with the amount as a debit, the credit account as a credit
;WITH s AS (
    SELECT d.DET_NOM_YEAR, d.DET_NOM_PERIOD, d.DET_DATE, d.DET_BATCH_REF, v.acc, v.dr, v.cr
    FROM dbo.SL_PL_NL_DETAIL d
    CROSS APPLY (VALUES (d.DET_NOMINALDR, d.DET_NETT, CAST(0 AS decimal(19, 2))),
                        (d.DET_NOMINALCR, CAST(0 AS decimal(19, 2)), d.DET_NETT)) v(acc, dr, cr)
    WHERE d.DET_DATE >= @from AND LTRIM(RTRIM(ISNULL(v.acc, ''))) <> ''
)
SELECT 'YEARS' AS grid, DET_NOM_YEAR, DET_NOM_PERIOD, MIN(DET_DATE) AS first_date, MAX(DET_DATE) AS last_date, COUNT(*) AS lines
FROM s
WHERE acc LIKE '13%' OR acc LIKE '_13%' OR acc LIKE '59%' OR acc LIKE '_59%'
GROUP BY DET_NOM_YEAR, DET_NOM_PERIOD
ORDER BY MIN(DET_DATE);

;WITH s AS (
    SELECT d.DET_NOM_YEAR, d.DET_NOM_PERIOD, v.acc, v.dr, v.cr
    FROM dbo.SL_PL_NL_DETAIL d
    CROSS APPLY (VALUES (d.DET_NOMINALDR, d.DET_NETT, CAST(0 AS decimal(19, 2))),
                        (d.DET_NOMINALCR, CAST(0 AS decimal(19, 2)), d.DET_NETT)) v(acc, dr, cr)
    WHERE d.DET_DATE >= @from AND LTRIM(RTRIM(ISNULL(v.acc, ''))) <> ''
)
SELECT 'MOVE' AS grid, LTRIM(RTRIM(acc)) AS account, DET_NOM_YEAR, DET_NOM_PERIOD,
       SUM(dr) AS debits, SUM(cr) AS credits, SUM(dr) - SUM(cr) AS net, COUNT(*) AS lines
FROM s
WHERE acc LIKE '13%' OR acc LIKE '_13%' OR acc LIKE '59%' OR acc LIKE '_59%'
GROUP BY LTRIM(RTRIM(acc)), DET_NOM_YEAR, DET_NOM_PERIOD
ORDER BY account, DET_NOM_YEAR, DET_NOM_PERIOD;

;WITH s AS (
    SELECT d.DET_NOM_YEAR, d.DET_BATCH_REF, v.acc, v.dr, v.cr
    FROM dbo.SL_PL_NL_DETAIL d
    CROSS APPLY (VALUES (d.DET_NOMINALDR, d.DET_NETT, CAST(0 AS decimal(19, 2))),
                        (d.DET_NOMINALCR, CAST(0 AS decimal(19, 2)), d.DET_NETT)) v(acc, dr, cr)
    WHERE d.DET_DATE >= '2026-01-01' AND LTRIM(RTRIM(ISNULL(v.acc, ''))) <> ''
)
SELECT 'BYROUTINE' AS grid, LTRIM(RTRIM(acc)) AS account, DET_NOM_YEAR, DET_BATCH_REF,
       SUM(dr) AS debits, SUM(cr) AS credits, SUM(dr) - SUM(cr) AS net, COUNT(*) AS lines
FROM s
WHERE acc LIKE '13%' OR acc LIKE '_13%' OR acc LIKE '59%' OR acc LIKE '_59%'
GROUP BY LTRIM(RTRIM(acc)), DET_NOM_YEAR, DET_BATCH_REF
ORDER BY account, DET_NOM_YEAR, DET_BATCH_REF;

-- 2026 lines that touch a stock-related account, and their neighbours in the same posting
IF OBJECT_ID('tempdb..#n') IS NOT NULL DROP TABLE #n;
SELECT d.DET_PRIMARY, d.DET_HEADER_KEY, d.DET_NETT, d.DET_NOM_YEAR, d.DET_NOM_PERIOD, d.DET_BATCH_REF,
       LTRIM(RTRIM(ISNULL(d.DET_NOMINALDR, ''))) AS dr_acc, LTRIM(RTRIM(ISNULL(d.DET_NOMINALCR, ''))) AS cr_acc
INTO #n
FROM dbo.SL_PL_NL_DETAIL d
WHERE d.DET_DATE >= '2026-01-01' AND d.DET_HEADER_KEY IN (
    SELECT x.DET_HEADER_KEY FROM dbo.SL_PL_NL_DETAIL x
    WHERE x.DET_DATE >= '2026-01-01'
      AND (x.DET_NOMINALDR LIKE '13%' OR x.DET_NOMINALDR LIKE '_13%' OR x.DET_NOMINALDR LIKE '59%' OR x.DET_NOMINALDR LIKE '_59%'
        OR x.DET_NOMINALCR LIKE '13%' OR x.DET_NOMINALCR LIKE '_13%' OR x.DET_NOMINALCR LIKE '59%' OR x.DET_NOMINALCR LIKE '_59%'));

-- a debit line and a credit line next to each other (DET_PRIMARY one apart) in the same posting, same amount
SELECT 'PAIRS' AS grid, a.dr_acc AS debit_account, b.cr_acc AS credit_account, a.DET_NOM_YEAR, a.DET_NOM_PERIOD,
       a.DET_BATCH_REF, SUM(a.DET_NETT) AS amount, COUNT(*) AS postings
FROM #n a
JOIN #n b ON b.DET_HEADER_KEY = a.DET_HEADER_KEY AND b.DET_PRIMARY IN (a.DET_PRIMARY - 1, a.DET_PRIMARY + 1)
         AND b.DET_NETT = a.DET_NETT AND b.cr_acc <> '' AND b.dr_acc = ''
WHERE a.dr_acc <> '' AND a.cr_acc = ''
  AND (a.dr_acc LIKE '13%' OR a.dr_acc LIKE '_13%' OR a.dr_acc LIKE '59%' OR a.dr_acc LIKE '_59%'
    OR b.cr_acc LIKE '13%' OR b.cr_acc LIKE '_13%' OR b.cr_acc LIKE '59%' OR b.cr_acc LIKE '_59%')
GROUP BY a.dr_acc, b.cr_acc, a.DET_NOM_YEAR, a.DET_NOM_PERIOD, a.DET_BATCH_REF
ORDER BY a.DET_NOM_YEAR, a.DET_NOM_PERIOD, debit_account, credit_account, a.DET_BATCH_REF;

-- stock-account lines with no neighbour of the opposite side and the same amount
SELECT 'UNPAIRED' AS grid, CASE WHEN a.dr_acc <> '' THEN a.dr_acc ELSE a.cr_acc END AS account,
       CASE WHEN a.dr_acc <> '' THEN 'debit' ELSE 'credit' END AS side, a.DET_NOM_YEAR, a.DET_NOM_PERIOD,
       SUM(a.DET_NETT) AS amount, COUNT(*) AS lines
FROM #n a
WHERE (a.dr_acc LIKE '13%' OR a.dr_acc LIKE '_13%' OR a.dr_acc LIKE '59%' OR a.dr_acc LIKE '_59%'
    OR a.cr_acc LIKE '13%' OR a.cr_acc LIKE '_13%' OR a.cr_acc LIKE '59%' OR a.cr_acc LIKE '_59%')
  AND NOT EXISTS (SELECT 1 FROM #n b
                  WHERE b.DET_HEADER_KEY = a.DET_HEADER_KEY AND b.DET_PRIMARY IN (a.DET_PRIMARY - 1, a.DET_PRIMARY + 1)
                    AND b.DET_NETT = a.DET_NETT
                    AND ((a.dr_acc <> '' AND b.cr_acc <> '' AND b.dr_acc = '') OR (a.cr_acc <> '' AND b.dr_acc <> '' AND b.cr_acc = '')))
GROUP BY CASE WHEN a.dr_acc <> '' THEN a.dr_acc ELSE a.cr_acc END, CASE WHEN a.dr_acc <> '' THEN 'debit' ELSE 'credit' END,
         a.DET_NOM_YEAR, a.DET_NOM_PERIOD
ORDER BY account, side, a.DET_NOM_YEAR, a.DET_NOM_PERIOD;
DROP TABLE #n;

-- SL_PL_NL_DETAIL2: only read if it has the same date and account columns (checked, not assumed)
IF COL_LENGTH('dbo.SL_PL_NL_DETAIL2', 'DET_DATE') IS NOT NULL AND COL_LENGTH('dbo.SL_PL_NL_DETAIL2', 'DET_NOMINALDR') IS NOT NULL
   AND COL_LENGTH('dbo.SL_PL_NL_DETAIL2', 'DET_NOMINALCR') IS NOT NULL
    EXEC ('SELECT ''DETAIL2'' AS grid, COUNT(*) AS lines, MIN(DET_DATE) AS first_date, MAX(DET_DATE) AS last_date,
                  SUM(CASE WHEN DET_DATE >= ''2026-11-01'' THEN 1 ELSE 0 END) AS lines_from_1_nov,
                  SUM(CASE WHEN DET_NOMINALDR = ''139000'' OR DET_NOMINALCR = ''139000'' THEN 1 ELSE 0 END) AS lines_on_139000
           FROM dbo.SL_PL_NL_DETAIL2');
ELSE
    SELECT 'DETAIL2' AS grid, 'not the same columns - not read' AS note;

SELECT 'VIEWCOLS' AS grid, c.TABLE_NAME, c.ORDINAL_POSITION, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_SCHEMA = 'dbo'
  AND c.TABLE_NAME IN ('NL_ACCOUNTS', 'NL_TRANSACTIONS', 'AA_NL_TRIAL_BALANCE_NOMINAL_VIEW', 'AA_NL_RECORD_PERIOD_INFO_VIEW',
                       'UDEF_nominal_and_stock_balances', 'ASC_STOCK_RECONCILIATION_HEADER_VIEW', 'ASC_STOCK_RECONCILIATION_DETAIL_VIEW')
ORDER BY c.TABLE_NAME, c.ORDINAL_POSITION;

-- view definitions in 200-character pieces (Results to File cuts long text), tabs and line breaks as spaces
;WITH v AS (
    SELECT o.name, REPLACE(REPLACE(REPLACE(OBJECT_DEFINITION(o.object_id), CHAR(13), ' '), CHAR(10), ' '), CHAR(9), ' ') AS def
    FROM sys.objects o
    WHERE o.name IN ('UDEF_nominal_and_stock_balances', 'ASC_STOCK_RECONCILIATION_HEADER_VIEW', 'ASC_STOCK_RECONCILIATION_DETAIL_VIEW')
), n AS (
    SELECT TOP 400 ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS i FROM sys.all_objects
)
SELECT 'VIEWDEF' AS grid, v.name, n.i AS piece, SUBSTRING(v.def, (n.i - 1) * 200 + 1, 200) AS text
FROM v JOIN n ON (n.i - 1) * 200 < LEN(v.def)
ORDER BY v.name, n.i;

IF OBJECT_ID('dbo.UDEF_nominal_and_stock_balances') IS NOT NULL
    SELECT TOP 50 'UDEFSAMPLE' AS grid, * FROM dbo.UDEF_nominal_and_stock_balances;

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS as_at;
