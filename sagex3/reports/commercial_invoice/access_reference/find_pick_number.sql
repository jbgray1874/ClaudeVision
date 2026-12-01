-- find_pick_number.sql - READ ONLY, changes nothing (1 Dec 2026, REP-27 / SCRUM-366).
-- Where does Access keep a commercial invoice's pick note number? The 21 Sep sample's invoice is pick note 40015356.
-- check_pick_fields.sql looked for it on the sales-order line (COR_TBL.COR_PCK_PICK_NO) and found little, so this
-- searches every table column whose name says pick / despatch / delivery note for that number, and counts the rows.
-- Run in SSMS against SDILive with Results To File (tab delimited), saved as find_pick_number.txt. Only counts and
-- table / column names come back - no customer data. It may take a minute or two.
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
DECLARE @PICK varchar(20) = '40015356';

DECLARE @t sysname, @c sysname, @ty sysname, @sql nvarchar(max), @n int;
DECLARE @hits TABLE (table_name sysname, column_name sysname, data_type sysname, rows_found int, note nvarchar(400));

DECLARE cols CURSOR LOCAL FAST_FORWARD FOR
    SELECT c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE
    FROM INFORMATION_SCHEMA.COLUMNS c
    JOIN INFORMATION_SCHEMA.TABLES t ON t.TABLE_SCHEMA = c.TABLE_SCHEMA AND t.TABLE_NAME = c.TABLE_NAME
    WHERE t.TABLE_TYPE = 'BASE TABLE' AND c.TABLE_SCHEMA = 'dbo'
      AND c.DATA_TYPE IN ('int', 'bigint', 'decimal', 'numeric', 'varchar', 'nvarchar', 'char', 'nchar')
      AND (c.COLUMN_NAME LIKE '%PICK%' OR c.COLUMN_NAME LIKE '%PCK%' OR c.COLUMN_NAME LIKE '%DESP%'
           OR c.COLUMN_NAME LIKE '%DSP%' OR c.COLUMN_NAME LIKE '%DEL%NOTE%' OR c.COLUMN_NAME LIKE '%DELNOTE%'
           OR c.COLUMN_NAME LIKE '%DELIVERYNOTE%' OR c.COLUMN_NAME LIKE '%DVY%NO%' OR c.COLUMN_NAME LIKE '%DVY_DEL%'
           OR c.COLUMN_NAME LIKE '%SPCK_NUMBER%' OR c.COLUMN_NAME LIKE '%SDSP_NUMBER%')
      AND c.TABLE_NAME NOT LIKE '%[_]BAK%' AND c.TABLE_NAME NOT LIKE '%[0-9][0-9][0-9][0-9][0-9][0-9]%';
OPEN cols;
FETCH NEXT FROM cols INTO @t, @c, @ty;
WHILE @@FETCH_STATUS = 0
BEGIN
    BEGIN TRY
        SET @sql = N'SELECT @n = COUNT(*) FROM dbo.' + QUOTENAME(@t) + N' WHERE '
                 + CASE WHEN @ty IN ('int', 'bigint', 'decimal', 'numeric')
                        THEN QUOTENAME(@c) + N' = TRY_CAST(@p AS decimal(20, 0))'
                        ELSE N'LTRIM(RTRIM(' + QUOTENAME(@c) + N')) = @p' END + N';';
        EXEC sp_executesql @sql, N'@p varchar(20), @n int OUTPUT', @p = @PICK, @n = @n OUTPUT;
        IF @n > 0 INSERT @hits VALUES (@t, @c, @ty, @n, NULL);
    END TRY
    BEGIN CATCH
        INSERT @hits VALUES (@t, @c, @ty, -1, ERROR_MESSAGE());
    END CATCH;
    FETCH NEXT FROM cols INTO @t, @c, @ty;
END
CLOSE cols;
DEALLOCATE cols;

SELECT 'HIT' AS grid, table_name, column_name, data_type, rows_found, note FROM @hits ORDER BY rows_found DESC, table_name;
SELECT 'CHECK' AS grid, 'searched for' AS item, @PICK AS value;
