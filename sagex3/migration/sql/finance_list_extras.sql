-- finance_list_extras.sql  -  READ ONLY, changes nothing.  Run against SDILive.
--
-- Claire (Finance, 29 Oct / 7 Dec): fill the yellow columns of her Customer List and Supplier List. Most of it is
-- already in extract_accounts.sql's output (Sage codes, the tax rule loaded, emails, address notes). This adds what
-- isn't: Access's own VAT code (Settings tab: "VAT Code", e.g. SV) and the account's notes, for every customer and
-- supplier. The column names aren't guessed: every column of SL_ACCOUNTS / PL_ACCOUNTS whose name holds VAT, TAX,
-- NOTE, MEMO or MAIL is listed per account, with its name, and scripts/fill_finance_lists.py picks from them.
--
-- Results To File, tab delimited: <run folder>\extract\finance_list_extras.txt
-- Grids:  COLS  the columns found (table, column, type)
--         ACCX  one row per account and column with a value: C / S, Access code, table, column, value
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

IF OBJECT_ID('tempdb..#cols') IS NOT NULL DROP TABLE #cols;
SELECT CASE t.name WHEN 'SL_ACCOUNTS' THEN 'C' ELSE 'S' END AS kind, t.name AS tbl, c.name AS col, ty.name AS type,
       CASE t.name WHEN 'SL_ACCOUNTS' THEN 'CUCODE' ELSE 'SUCODE' END AS keycol
INTO #cols
FROM sys.tables t
JOIN sys.columns c ON c.object_id = t.object_id
JOIN sys.types ty ON ty.user_type_id = c.user_type_id
WHERE SCHEMA_NAME(t.schema_id) = 'dbo' AND t.name IN ('SL_ACCOUNTS', 'PL_ACCOUNTS')
  AND (c.name LIKE '%VAT%' OR c.name LIKE '%TAX%' OR c.name LIKE '%NOTE%' OR c.name LIKE '%MEMO%' OR c.name LIKE '%MAIL%')
  AND ty.name IN ('char', 'varchar', 'nchar', 'nvarchar', 'text', 'ntext');

SELECT 'COLS' AS grid, kind, tbl, col, type FROM #cols ORDER BY tbl, col;

IF OBJECT_ID('tempdb..#x') IS NOT NULL DROP TABLE #x;
CREATE TABLE #x (kind char(1), code nvarchar(50), tbl sysname, col sysname, value nvarchar(4000));
DECLARE @sql nvarchar(max) = N'';
SELECT @sql = @sql + N'INSERT INTO #x SELECT ''' + kind + N''', LTRIM(RTRIM(CAST(' + QUOTENAME(keycol) + N' AS nvarchar(50)))), '''
    + tbl + N''', ''' + col + N''', LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(CAST(' + QUOTENAME(col)
    + N' AS nvarchar(4000)), CHAR(9), '' ''), CHAR(13), '' ''), CHAR(10), '' ''))) FROM dbo.' + QUOTENAME(tbl)
    + N' WHERE LTRIM(RTRIM(ISNULL(CAST(' + QUOTENAME(col) + N' AS nvarchar(4000)), ''''))) <> ''''; '
FROM #cols;
EXEC sp_executesql @sql;

SELECT 'ACCX' AS grid, kind, code, tbl, col, value FROM #x ORDER BY kind, code, col;
GO
