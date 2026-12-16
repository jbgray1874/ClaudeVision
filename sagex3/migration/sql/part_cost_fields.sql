-- part_cost_fields.sql - READ ONLY. Which Access part-master columns hold the costs on Stock - Item Maintenance,
-- Page 2 (Standard material/purchase cost, Rolled up labour cost, This labour cost, Subcontract cost, Latest Cost),
-- and their values for three parts - so the screen can be matched to columns without guessing a name.
-- 16 Dec (James: "are we taking the latest cost or the Standard material / purchase cost? ... it needs to be the
-- standard material / purchase cost"; SCRUM-414). Our cost file (YITC) reads PMA_COST_MAT; this shows the rest.
-- Run in SSMS on SDILive, Results to Grid, Ctrl+A then F5. Copy both grids back.

SET NOCOUNT ON;

-- 1. the cost-type columns on the part master (names only, from SQL Server's own catalogue)
SELECT 'COLUMNS' AS grid, COLUMN_NAME, DATA_TYPE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = 'ASC_PMA_TBL'
  AND (COLUMN_NAME LIKE '%COST%' OR COLUMN_NAME LIKE '%LAB%' OR COLUMN_NAME LIKE '%ROLL%' OR COLUMN_NAME LIKE '%SUBC%'
       OR COLUMN_NAME LIKE '%LATEST%' OR COLUMN_NAME LIKE '%STD%' OR COLUMN_NAME LIKE '%PER')
ORDER BY COLUMN_NAME;

-- 2. those columns' values for the screen's part and the two outliers in Jim's reconciliation
DECLARE @cols nvarchar(max) = STUFF((
    SELECT ', ' + QUOTENAME(COLUMN_NAME)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'ASC_PMA_TBL'
      AND (COLUMN_NAME LIKE '%COST%' OR COLUMN_NAME LIKE '%LAB%' OR COLUMN_NAME LIKE '%ROLL%' OR COLUMN_NAME LIKE '%SUBC%'
           OR COLUMN_NAME LIKE '%LATEST%' OR COLUMN_NAME LIKE '%STD%' OR COLUMN_NAME LIKE '%PER')
      AND DATA_TYPE IN ('decimal', 'numeric', 'float', 'real', 'money', 'smallmoney', 'int', 'smallint', 'bigint')
    ORDER BY COLUMN_NAME
    FOR XML PATH(''), TYPE).value('.', 'nvarchar(max)'), 1, 2, '');
DECLARE @sql nvarchar(max) = N'SELECT ''VALUES'' AS grid, LTRIM(RTRIM(PMA_PART_ONLY)) AS part, ' + @cols + N'
FROM dbo.ASC_PMA_TBL
WHERE LTRIM(RTRIM(PMA_PART_ONLY)) IN (''11807-08-01A'', ''M&S-0347061'', ''JRL01-11640-09'')
ORDER BY part;';
EXEC sp_executesql @sql;

SELECT 'CHECK' AS grid, 'as at' AS what, CONVERT(varchar(19), GETDATE(), 120) AS value;
