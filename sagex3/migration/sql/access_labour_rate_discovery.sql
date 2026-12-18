-- access_labour_rate_discovery.sql - READ-ONLY. Where does the month-end stock report's "Labour Value" come from? (18 Dec)
--
-- made_labour_per_unit.sql (18 Dec 10:05) showed the stock lots carry only £15,647.62 of labour (LOT_LAB_COST_EACH),
-- yet the month-end stock report shows £738,715.32 of "Labour Value" on made parts, with calculated-looking figures
-- (10019-03 JOINERY: £50.0385 for 3). So the report works labour out. The route table holds labour types and labour
-- quantities per operation (PLN_LABOUR_TYPE_*, PLN_LABOUR_QTY_*), so the likely formula is route time x the labour
-- type's rate. This finds the rate table and shows the routes of three parts whose report labour we know:
--   JRL01-WALLBAY £121.08 each, 10019-03 JOINERY £16.68 each, 10083-00-GA4 £173.13 each.
--
-- SSMS on SDILive: Query -> Results To -> Results To File, Ctrl+A then F5, save as access_labour_rate_discovery.txt.
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

-- 1. every column of every table whose name mentions labour, and every column anywhere named like a labour type/rate
SELECT 'COL' AS grid, c.TABLE_SCHEMA, c.TABLE_NAME, c.ORDINAL_POSITION, c.COLUMN_NAME, c.DATA_TYPE
FROM   INFORMATION_SCHEMA.COLUMNS c
WHERE  c.TABLE_NAME LIKE '%LAB%' OR c.TABLE_NAME LIKE '%LBR%' OR c.TABLE_NAME LIKE '%LTY%'
   OR  c.COLUMN_NAME LIKE '%LAB%RATE%' OR c.COLUMN_NAME LIKE '%LABOUR%RATE%' OR c.COLUMN_NAME LIKE '%LAB%TYPE%'
   OR  c.COLUMN_NAME LIKE '%LABOUR_TYPE%' OR c.COLUMN_NAME LIKE '%RATE_PER_HOUR%' OR c.COLUMN_NAME LIKE '%HOURLY%'
ORDER BY c.TABLE_SCHEMA, c.TABLE_NAME, c.ORDINAL_POSITION;

-- 2. the labour types the routes use
SELECT 'LTYPE' AS grid, 'setup' AS used_for, LTRIM(RTRIM(ISNULL(CAST(PLN_LABOUR_TYPE_SETUP AS varchar(40)), ''))) AS labour_type, COUNT(*) AS operations
FROM dbo.ASC_PLN_TBL GROUP BY LTRIM(RTRIM(ISNULL(CAST(PLN_LABOUR_TYPE_SETUP AS varchar(40)), '')))
UNION ALL
SELECT 'LTYPE', 'running', LTRIM(RTRIM(ISNULL(CAST(PLN_LABOUR_TYPE_RUNNING AS varchar(40)), ''))), COUNT(*)
FROM dbo.ASC_PLN_TBL GROUP BY LTRIM(RTRIM(ISNULL(CAST(PLN_LABOUR_TYPE_RUNNING AS varchar(40)), '')))
UNION ALL
SELECT 'LTYPE', 'both', LTRIM(RTRIM(ISNULL(CAST(PLN_LABOUR_TYPE_BOTH AS varchar(40)), ''))), COUNT(*)
FROM dbo.ASC_PLN_TBL GROUP BY LTRIM(RTRIM(ISNULL(CAST(PLN_LABOUR_TYPE_BOTH AS varchar(40)), '')))
ORDER BY 2, 4 DESC;

-- 3. the first 60 rows of each table whose name mentions labour (the rate table should be among them)
DECLARE @t nvarchar(300), @sql nvarchar(max);
DECLARE t CURSOR LOCAL FAST_FORWARD FOR
    SELECT QUOTENAME(TABLE_SCHEMA) + '.' + QUOTENAME(TABLE_NAME)
    FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_TYPE = 'BASE TABLE' AND (TABLE_NAME LIKE '%LAB%' OR TABLE_NAME LIKE '%LBR%' OR TABLE_NAME LIKE '%LTY%');
OPEN t;
FETCH NEXT FROM t INTO @t;
WHILE @@FETCH_STATUS = 0
BEGIN
    SET @sql = N'SELECT TOP 60 ''ROWS'' AS grid, ''' + REPLACE(@t, '''', '''''') + N''' AS source, * FROM ' + @t + N';';
    EXEC sp_executesql @sql;
    FETCH NEXT FROM t INTO @t;
END
CLOSE t; DEALLOCATE t;

-- 4. the routes of three parts whose report labour we know
SELECT 'ROUTE' AS grid, LTRIM(RTRIM(PLN_PART_ONLY)) AS part, PLN_ROUTE, PLN_OP, PLN_SUB_OP, PLN_WORK_CENTRE, PLN_WORK_STATION,
       PLN_SET_UP_TIME, PLN_RUN_TIME, PLN_PER, PLN_MIN_QTY, PLN_SUBCON_OP, PLN_COST, PLN_COST_PER,
       PLN_LABOUR_TYPE_SETUP, PLN_LABOUR_TYPE_RUNNING, PLN_LABOUR_TYPE_BOTH,
       PLN_LABOUR_QTY_SETUP, PLN_LABOUR_QTY_RUNNING, PLN_LABOUR_QTY_BOTH
FROM   dbo.ASC_PLN_TBL
WHERE  LTRIM(RTRIM(PLN_PART_ONLY)) IN ('JRL01-WALLBAY', '10019-03 JOINERY', '10083-00-GA4')
ORDER BY 2, 3, 4, 5;

SELECT 'CHECK' AS grid, 'done' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;
