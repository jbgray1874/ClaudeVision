-- runtime_discovery.sql - READ-ONLY. Run on SDILive in SSMS, Results to File, and upload the output.
-- 16 Dec (SCRUM-414): placeholder routes ('ROUTE TO CLEAR DOWN', 99,999.999 minutes) need real times and work
-- centres, and production can't supply them. SDILive has user-defined tables whose names suggest recorded run
-- times (UDEF_WO_RUNTIME, UDEF_SUM_RUNTIME_MASTERPART). Column names are never guessed: this lists them from
-- SQL Server's own catalogue, counts the rows and shows a sample, so the next query can use confirmed names.
-- Nothing is written.
SET NOCOUNT ON;

-- 1. Every table or view whose name suggests run times, set-up times or time booking, with its columns
SELECT 'COLUMNS' AS grid, c.TABLE_NAME, t.TABLE_TYPE, c.ORDINAL_POSITION, c.COLUMN_NAME, c.DATA_TYPE
FROM INFORMATION_SCHEMA.COLUMNS c
JOIN INFORMATION_SCHEMA.TABLES t ON t.TABLE_SCHEMA = c.TABLE_SCHEMA AND t.TABLE_NAME = c.TABLE_NAME
WHERE c.TABLE_NAME LIKE '%RUNTIME%' OR c.TABLE_NAME LIKE '%RUN_TIME%' OR c.TABLE_NAME LIKE '%TIMESHEET%'
   OR c.TABLE_NAME LIKE '%BOOKING%' OR c.TABLE_NAME LIKE '%CLOCK%' OR c.TABLE_NAME LIKE '%LABOUR%'
ORDER BY c.TABLE_NAME, c.ORDINAL_POSITION;

-- 2. Other tables with a column that looks like a time per operation (names only)
SELECT 'TIMECOLS' AS grid, c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE (c.COLUMN_NAME LIKE '%RUN%TIME%' OR c.COLUMN_NAME LIKE '%SETUP%' OR c.COLUMN_NAME LIKE '%SET_UP%'
       OR c.COLUMN_NAME LIKE '%ACT%TIME%' OR c.COLUMN_NAME LIKE '%HOURS%' OR c.COLUMN_NAME LIKE '%MINS%')
  AND c.TABLE_NAME NOT LIKE '%RUNTIME%'
ORDER BY c.TABLE_NAME, c.COLUMN_NAME;

-- 3. Row counts and a sample of the two run-time tables (only if they exist)
IF OBJECT_ID('dbo.UDEF_WO_RUNTIME') IS NOT NULL
BEGIN
    SELECT 'COUNT' AS grid, 'UDEF_WO_RUNTIME' AS table_name, COUNT(*) AS row_count FROM dbo.UDEF_WO_RUNTIME;
    SELECT TOP 40 'SAMPLE_WO_RUNTIME' AS grid, * FROM dbo.UDEF_WO_RUNTIME;
END
IF OBJECT_ID('dbo.UDEF_SUM_RUNTIME_MASTERPART') IS NOT NULL
BEGIN
    SELECT 'COUNT' AS grid, 'UDEF_SUM_RUNTIME_MASTERPART' AS table_name, COUNT(*) AS row_count FROM dbo.UDEF_SUM_RUNTIME_MASTERPART;
    SELECT TOP 40 'SAMPLE_SUM_RUNTIME' AS grid, * FROM dbo.UDEF_SUM_RUNTIME_MASTERPART;
END

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS as_at;
