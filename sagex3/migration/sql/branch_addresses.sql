-- branch_addresses.sql - READ ONLY, changes nothing. Marc / James, 30 Nov (data action MIG-BR):
-- the big supermarket account's addresses get the store's branch number as their X3 address code (*ADD), and the
-- description "<Name> - <branch>", instead of the Access address numbers 001-1399. The branch number is at the start
-- of the address's Contact field in Access ("2526 <STORE NAME> - 2526").
-- This lists, for one Access account, every address number with the Contact field(s), for
-- scripts/renumber_branch_addresses.py. Change @ACC for another account.
-- Run in SSMS against SDILive, Results To File (tab delimited), saved as branch_addresses.txt.
USE SDILive;
SET NOCOUNT ON;
DECLARE @ACC varchar(20) = 'TES01';
DECLARE @cols nvarchar(max) = N'';
SELECT @cols = @cols + N', LTRIM(RTRIM(CAST(a.' + QUOTENAME(c.COLUMN_NAME) + N' AS nvarchar(200)))) AS ' + QUOTENAME(c.COLUMN_NAME)
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_SCHEMA = 'dbo' AND c.TABLE_NAME = 'SL_ADDRESSES' AND c.COLUMN_NAME LIKE '%CONTACT%'
ORDER BY c.ORDINAL_POSITION;
DECLARE @sql nvarchar(max) = N'SELECT ''ADDR'' AS grid, LTRIM(RTRIM(a.AD_ACC_CODE)) AS account, a.AD_CODE AS address_no'
    + @cols + N' FROM dbo.SL_ADDRESSES a WHERE LTRIM(RTRIM(a.AD_ACC_CODE)) = @acc ORDER BY a.AD_CODE;';
EXEC sp_executesql @sql, N'@acc varchar(20)', @acc = @ACC;
