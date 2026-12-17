/* access_part_type_discovery.sql - READ ONLY (SELECTs only; nothing is changed).
   17 Dec (SCRUM-414, customer-owned rule): the month-end stock report's "Type" column (FG, CO, FG MTC, CO MTC, FG GM) is
   the same for every lot of a part, so it is a part-level field - but it isn't in our product extract. This finds which
   column of the part master holds it, from INFORMATION_SCHEMA (no column name is guessed), and shows its values.
   Run in SSMS on SDILive, Results to Text (Ctrl+T), and paste the output back. */
SET NOCOUNT ON;

DECLARE @sql nvarchar(max) = N'';
SELECT @sql = @sql + CASE WHEN @sql = N'' THEN N'' ELSE N' UNION ALL ' END
     + N'SELECT ''FIND'' AS grid, ''' + c.TABLE_NAME + N''' AS tbl, ''' + c.COLUMN_NAME + N''' AS col, '
     + N'SUM(CASE WHEN RTRIM(LTRIM(CAST(' + QUOTENAME(c.COLUMN_NAME) + N' AS varchar(200)))) = ''CO MTC'' THEN 1 ELSE 0 END) AS co_mtc, '
     + N'SUM(CASE WHEN RTRIM(LTRIM(CAST(' + QUOTENAME(c.COLUMN_NAME) + N' AS varchar(200)))) = ''FG MTC'' THEN 1 ELSE 0 END) AS fg_mtc, '
     + N'SUM(CASE WHEN RTRIM(LTRIM(CAST(' + QUOTENAME(c.COLUMN_NAME) + N' AS varchar(200)))) = ''CO'' THEN 1 ELSE 0 END) AS co, '
     + N'SUM(CASE WHEN RTRIM(LTRIM(CAST(' + QUOTENAME(c.COLUMN_NAME) + N' AS varchar(200)))) = ''FG'' THEN 1 ELSE 0 END) AS fg '
     + N'FROM ' + QUOTENAME(c.TABLE_SCHEMA) + N'.' + QUOTENAME(c.TABLE_NAME)
FROM INFORMATION_SCHEMA.COLUMNS c
JOIN INFORMATION_SCHEMA.TABLES t ON t.TABLE_SCHEMA = c.TABLE_SCHEMA AND t.TABLE_NAME = c.TABLE_NAME AND t.TABLE_TYPE = 'BASE TABLE'
WHERE c.TABLE_SCHEMA = 'dbo'
  AND (c.TABLE_NAME = 'ASC_PMA_TBL' OR c.TABLE_NAME LIKE 'ASC[_]PMA%' OR c.TABLE_NAME LIKE 'UDEF%PMA%' OR c.TABLE_NAME LIKE 'PMA%')
  AND c.DATA_TYPE IN ('varchar', 'char', 'nvarchar', 'nchar')
  AND (c.CHARACTER_MAXIMUM_LENGTH BETWEEN 2 AND 200);

IF @sql = N'' SELECT 'FIND' AS grid, 'no part-master table found' AS tbl;
ELSE BEGIN
    CREATE TABLE #f (grid varchar(10), tbl sysname, col sysname, co_mtc int, fg_mtc int, co int, fg int);
    INSERT INTO #f EXEC sp_executesql @sql;
    SELECT * FROM #f WHERE co_mtc > 0 OR fg_mtc > 0 OR co > 0 ORDER BY co_mtc DESC, fg_mtc DESC, co DESC;

    /* Every value of each column found, with counts, so we see the whole list (FG, CO, ... and any part-code-like values). */
    DECLARE @v nvarchar(max) = N'';
    SELECT @v = @v + CASE WHEN @v = N'' THEN N'' ELSE N' UNION ALL ' END
         + N'SELECT ''VALUES'' AS grid, ''' + tbl + N''' AS tbl, ''' + col + N''' AS col, RTRIM(LTRIM(CAST(' + QUOTENAME(col)
         + N' AS varchar(200)))) AS val, COUNT(*) AS n FROM dbo.' + QUOTENAME(tbl) + N' GROUP BY RTRIM(LTRIM(CAST(' + QUOTENAME(col)
         + N' AS varchar(200))))'
    FROM #f WHERE co_mtc > 0 OR fg_mtc > 0;
    IF @v <> N'' BEGIN
        SET @v = N'SELECT * FROM (' + @v + N') z WHERE n > 0 ORDER BY tbl, col, n DESC';
        EXEC sp_executesql @v;
    END
END

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS as_at;
