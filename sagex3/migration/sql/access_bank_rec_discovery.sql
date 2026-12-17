-- access_bank_rec_discovery.sql - READ ONLY. Run on SDILive in SSMS (Results to File) and upload the output.
-- 17 Dec: the Period 11 bank reconciliation (cash book, nominal 161000) times out when Access posts it. Instead of
-- posting it in Access, we may rebuild the reconciliation from Access's own lines and the bank statement. Column
-- names are never guessed: this lists them from SQL Server's catalogue, with a small sample, so the extract that
-- follows uses confirmed names. Nothing is changed.
--   COLUMNS   every column of SL_PL_NL_DETAIL (the table the reconciliation posting updates)
--   TABLES    other tables whose names suggest a cash book, bank or reconciliation, with their row counts
--   SAMPLE    the 20 most recent rows of SL_PL_NL_DETAIL, every column, to see which hold the nominal code,
--             the date, the amount and the reconciled flag / date / statement reference
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'COLUMNS' AS grid, c.ORDINAL_POSITION, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_SCHEMA = 'dbo' AND c.TABLE_NAME = 'SL_PL_NL_DETAIL'
ORDER BY c.ORDINAL_POSITION;

SELECT 'TABLES' AS grid, t.TABLE_NAME, t.TABLE_TYPE,
       (SELECT SUM(ps.row_count) FROM sys.dm_db_partition_stats ps
        WHERE ps.object_id = OBJECT_ID(QUOTENAME(t.TABLE_SCHEMA) + '.' + QUOTENAME(t.TABLE_NAME)) AND ps.index_id IN (0, 1)) AS row_count
FROM INFORMATION_SCHEMA.TABLES t
WHERE t.TABLE_NAME LIKE '%CASH%' OR t.TABLE_NAME LIKE '%BANK%' OR t.TABLE_NAME LIKE '%RECON%' OR t.TABLE_NAME LIKE 'CB[_]%'
   OR t.TABLE_NAME LIKE '%STATEMENT%'
ORDER BY t.TABLE_NAME;

IF OBJECT_ID('dbo.SL_PL_NL_DETAIL') IS NOT NULL
    SELECT TOP 20 'SAMPLE' AS grid, * FROM dbo.SL_PL_NL_DETAIL ORDER BY 2 DESC;   -- by its first column (usually the id)

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS as_at;
