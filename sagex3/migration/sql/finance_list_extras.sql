-- finance_list_extras.sql  -  READ ONLY, changes nothing (temporary tables only).  Run against SDILive.
--
-- Claire (Finance, 29 Oct / 7 Dec / 30 Dec): the details for her Customer List and Supplier List that the account files
-- don't hold, for EVERY customer and supplier: Access's own VAT code, notes, emails, web address and payment terms, and
-- suppliers' sort codes and account numbers. The column names aren't guessed: every column of SL_ACCOUNTS / PL_ACCOUNTS
-- whose name holds VAT, TAX, NOTE, MEMO, MAIL, WEB, TERM, DUE or SETT is listed per account, with its name.
-- 1 Jan 2027: any other text column of SL_ACCOUNTS, PL_ACCOUNTS or SL_ADDRESSES is listed where it holds an email address
-- (the customer's "web address" on the Address tab holds the address invoices go to; its column name isn't known).
-- scripts/finance_lists.py picks from them.
--
-- CONFIDENTIAL: holds suppliers' bank details. For SDI Finance only; delete the file once it has been used.
--
-- Results To File, tab delimited: finance_list_extras.txt
-- Grids:  COLS  the columns found (table, column, type)
--         ACCX  one row per account and column with a value: C / S, Access code, table, column, value
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS what, CONVERT(varchar(19), GETDATE(), 120) AS value;

IF OBJECT_ID('tempdb..#cols') IS NOT NULL DROP TABLE #cols;
SELECT CASE t.name WHEN 'PL_ACCOUNTS' THEN 'S' ELSE 'C' END AS kind, t.name AS tbl, c.name AS col, ty.name AS type,
       CASE t.name WHEN 'SL_ACCOUNTS' THEN 'CUCODE' WHEN 'PL_ACCOUNTS' THEN 'SUCODE' ELSE 'AD_ACC_CODE' END AS keycol,
       CASE WHEN t.name <> 'SL_ADDRESSES'
             AND (c.name LIKE '%VAT%' OR c.name LIKE '%TAX%' OR c.name LIKE '%NOTE%' OR c.name LIKE '%MEMO%'
               OR c.name LIKE '%MAIL%' OR c.name LIKE '%WEB%' OR c.name LIKE '%TERM%' OR c.name LIKE '%DUE%'
               OR c.name LIKE '%SETT%' OR c.name IN ('SU_BANK_SORT', 'SU_BANK_AC_NO')) THEN 1 ELSE 0 END AS named,
       CASE WHEN ty.name IN ('char', 'varchar', 'nchar', 'nvarchar', 'text', 'ntext') THEN 1 ELSE 0 END AS is_text
INTO #cols
FROM sys.tables t
JOIN sys.columns c ON c.object_id = t.object_id
JOIN sys.types ty ON ty.user_type_id = c.user_type_id
WHERE SCHEMA_NAME(t.schema_id) = 'dbo' AND t.name IN ('SL_ACCOUNTS', 'PL_ACCOUNTS', 'SL_ADDRESSES')
  AND ty.name IN ('char', 'varchar', 'nchar', 'nvarchar', 'text', 'ntext', 'tinyint', 'smallint', 'int', 'bit');
DELETE FROM #cols WHERE named = 0 AND is_text = 0;

SELECT 'COLS' AS grid, kind, tbl, col, type, named FROM #cols ORDER BY tbl, col;

IF OBJECT_ID('tempdb..#x') IS NOT NULL DROP TABLE #x;
CREATE TABLE #x (kind char(1), code nvarchar(50), tbl sysname, col sysname, value nvarchar(4000));
DECLARE @sql nvarchar(max) = N'';
SELECT @sql = @sql + N'INSERT INTO #x SELECT ''' + kind + N''', LTRIM(RTRIM(CAST(' + QUOTENAME(keycol) + N' AS nvarchar(50)))), '''
    + tbl + N''', ''' + col + N''', LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(CAST(' + QUOTENAME(col)
    + N' AS nvarchar(4000)), CHAR(9), '' ''), CHAR(13), '' ''), CHAR(10), '' ''))) FROM dbo.' + QUOTENAME(tbl)
    + CASE WHEN named = 1
           THEN N' WHERE LTRIM(RTRIM(ISNULL(CAST(' + QUOTENAME(col) + N' AS nvarchar(4000)), ''''))) <> ''''; '
           ELSE N' WHERE CAST(' + QUOTENAME(col) + N' AS nvarchar(4000)) LIKE ''%@%''; ' END
FROM #cols;
EXEC sp_executesql @sql;

SELECT 'ACCX' AS grid, kind, code, tbl, col, value FROM #x ORDER BY kind, code, tbl, col;
GO
