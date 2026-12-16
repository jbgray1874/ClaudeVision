-- three_costs.sql - READ ONLY, changes nothing. Takes under a minute.
-- For every part in Access: its standard material/purchase cost, the part master's "last / latest" price columns
-- (the Latest Cost on Stock - Item Maintenance, page 2, is one of them), and its stock and lot value.
-- 16 Dec (SCRUM-414; James: "for every product add a tab in the s/sheet with the three costs"). Our extract holds the
-- standard (PMA_COST_MAT) and the lot costs but not the Latest Cost field, so this finds the part master's LAST / LATEST
-- columns by name from SQL Server's own catalogue - no column name is guessed - and returns their values. The Latest Cost
-- column is then the one that reads 2.29025 for 11807-08-01A, as on the screen.
--
-- Run in SSMS on SDILive. Results to File (Ctrl+Shift+F), then F5; save the .output file and upload it.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

-- 1. the part master's last / latest columns, by name
SELECT 'COLUMNS' AS grid, COLUMN_NAME, DATA_TYPE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = 'ASC_PMA_TBL' AND (COLUMN_NAME LIKE '%LAST%' OR COLUMN_NAME LIKE '%LATEST%' OR COLUMN_NAME LIKE '%RECENT%')
ORDER BY COLUMN_NAME;

-- 2. every part: standard (and its per-quantity), every numeric last / latest column, stock quantity and lot value
DECLARE @cols nvarchar(max) = STUFF((
    SELECT ', CAST(m.' + QUOTENAME(COLUMN_NAME) + ' AS decimal(18, 5)) AS ' + QUOTENAME(COLUMN_NAME)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'ASC_PMA_TBL' AND (COLUMN_NAME LIKE '%LAST%' OR COLUMN_NAME LIKE '%LATEST%' OR COLUMN_NAME LIKE '%RECENT%')
      AND DATA_TYPE IN ('decimal', 'numeric', 'float', 'real', 'money', 'smallmoney', 'int', 'smallint', 'bigint')
    ORDER BY COLUMN_NAME
    FOR XML PATH(''), TYPE).value('.', 'nvarchar(max)'), 1, 2, '');
DECLARE @sql nvarchar(max) = N'SELECT ''PARTS'' AS grid, LTRIM(RTRIM(m.PMA_PART_ONLY)) AS part,
       CAST(ISNULL(m.PMA_COST_MAT, 0) AS decimal(18, 5)) AS std_material, ISNULL(m.PMA_COST_MAT_PER, 0) AS std_per, '
    + ISNULL(@cols + N', ', N'') + N'
       CAST(ISNULL(l.qty, 0) AS decimal(18, 3)) AS stock_qty, CAST(ISNULL(l.val, 0) AS decimal(18, 2)) AS lot_value
FROM dbo.ASC_PMA_TBL m
LEFT JOIN (SELECT LTRIM(RTRIM(LOT_PART_ONLY)) AS part, SUM(LOT_PHYSICAL) AS qty,
                  SUM(LOT_PHYSICAL * (ISNULL(LOT_COST_EACH, 0) + ISNULL(LOT_LAB_COST_EACH, 0) + ISNULL(LOT_OHD_COST_EA, 0)
                      + ISNULL(LOT_OTHER_COST_EA, 0))) AS val
           FROM dbo.ASC_LOT_TBL WHERE LOT_PHYSICAL > 0 GROUP BY LTRIM(RTRIM(LOT_PART_ONLY))) l
       ON l.part = LTRIM(RTRIM(m.PMA_PART_ONLY))
ORDER BY part;';
EXEC sp_executesql @sql;

SELECT 'CHECK' AS grid, 'finished' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;
