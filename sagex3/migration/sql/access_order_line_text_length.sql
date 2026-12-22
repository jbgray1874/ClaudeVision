/* access_order_line_text_length.sql - how long is the text the sales team types on open sales order lines? (22 Dec 2026)
   Marc (Acuity): is the sales team's product description longer than the 3 x 30 characters that print?
   The product names are already measured (rebuild/products.py). This measures the order lines' own text.
   READ ONLY: one pass over the open lines of dbo.ASC_COR_TBL, no locks taken, nothing written. Run in SSMS on SDILive.
   The column names come from the database itself (every text column of 30 characters or more), so none is guessed. */
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
DECLARE @v nvarchar(max) = N'', @sql nvarchar(max);
SELECT @v = @v + CASE WHEN @v = N'' THEN N'' ELSE N', ' END + N'(''' + COLUMN_NAME + N''', LTRIM(RTRIM(CAST(c.'
          + QUOTENAME(COLUMN_NAME) + N' AS nvarchar(4000)))) COLLATE DATABASE_DEFAULT)'
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'ASC_COR_TBL'
  AND DATA_TYPE IN ('char', 'varchar', 'nchar', 'nvarchar')
  AND (CHARACTER_MAXIMUM_LENGTH >= 30 OR CHARACTER_MAXIMUM_LENGTH = -1);
SET @sql = N'SELECT ''TEXT'' AS grid, v.col AS column_name, COUNT(*) AS open_lines_with_text, MAX(LEN(v.txt)) AS longest,
       SUM(CASE WHEN LEN(v.txt) > 30 THEN 1 ELSE 0 END) AS over_30, SUM(CASE WHEN LEN(v.txt) > 90 THEN 1 ELSE 0 END) AS over_90
FROM dbo.ASC_COR_TBL c CROSS APPLY (VALUES ' + @v + N') v(col, txt)
WHERE c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001 AND ISNULL(c.COR_ORDER_STATUS, '''') IN ('''', ''B'', ''H'')
  AND v.txt <> N''''
GROUP BY v.col ORDER BY MAX(LEN(v.txt)) DESC;';
EXEC sys.sp_executesql @sql;
SELECT 'CHECK' AS grid, 'done' AS what, CONVERT(varchar(19), GETDATE(), 120) AS at_time;
