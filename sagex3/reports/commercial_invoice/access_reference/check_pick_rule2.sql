-- check_pick_rule2.sql - READ ONLY, changes nothing (1 Dec 2026, REP-27 / SCRUM-366).
-- check_pick_rule.sql showed (1 Dec): a pick note (SO_PICKNOTE.SPCK_NUMBER) is one sales order, one or more of its
-- lines; the invoice price is COR_FOREIGN_PRICE in COR_CURRENCY (EUR 125 on the sample; COR_PRICE_PER is the GBP
-- equivalent); weight = part weight x qty. But the pick notes after 40015356 belong to other customers, and the 21 Sep
-- sample invoice's other four lines (sales order 10015632) are not among them - so Access's "From pick note number"
-- is not "the next pick notes". This checks the likely rule - every line of the same customer picked and not yet
-- invoiced - and lists the column names of the delivery and customer records the invoice prints.
-- Run in SSMS against SDILive, Results To File (tab delimited), saved as check_pick_rule2.txt. It holds order lines -
-- not for git.
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
DECLARE @PICK int = 40015356, @SO varchar(20) = '10015632', @sql nvarchar(max);

-- 1. Column names (no data) of the records the invoice prints from
SELECT 'COLS' AS grid, OBJECT_NAME(c.object_id) AS object_name, c.column_id, c.name AS column_name, t.name AS type_name
FROM sys.columns c JOIN sys.types t ON t.user_type_id = c.user_type_id
WHERE c.object_id IN (OBJECT_ID('dbo.CORDEL'), OBJECT_ID('dbo.CUS_TBL'))
ORDER BY object_name, c.column_id;

-- 2. The pick notes of the sample's second sales order (its lines on the sample invoice: 80 / 20 / 40 / 21)
BEGIN TRY
    SET @sql = N'SELECT ''SO_PICKS'' AS grid, p.SPCK_NUMBER, c.COR_OUR_NUMBER, c.COR_LINE_NUM, c.COR_PART_ONLY, c.COR_CUSTOMER_CODE,
        c.COR_CUSTOMER_ORDER, p.SPCK_QTY, p.SPCK_QTY_DESPATCHED, p.SPCK_STATUS, CONVERT(varchar(19), p.SPCK_CREATED, 120) AS created,
        c.COR_QTY_INVOICED, c.COR_FOREIGN_PRICE, c.COR_FORN_PRI_PER, c.COR_CURRENCY
        FROM SO_PICKNOTE p JOIN COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE
        WHERE LTRIM(RTRIM(c.COR_OUR_NUMBER)) LIKE ''%'' + @so ORDER BY p.SPCK_NUMBER, c.COR_LINE_NUM;';
    EXEC sp_executesql @sql, N'@so varchar(20)', @so = @SO;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'SO_PICKS not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 3. Every pick note of the same customer as pick 40015356, a week either side of it
BEGIN TRY
    SET @sql = N'DECLARE @cus varchar(20), @when datetime;
        SELECT TOP 1 @cus = c.COR_CUSTOMER_CODE, @when = p.SPCK_CREATED FROM SO_PICKNOTE p
            JOIN COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE WHERE p.SPCK_NUMBER = @p;
        SELECT ''CUS_PICKS'' AS grid, p.SPCK_NUMBER, c.COR_OUR_NUMBER, c.COR_LINE_NUM, c.COR_PART_ONLY, c.COR_CUSTOMER_ORDER,
            p.SPCK_QTY, p.SPCK_STATUS, CONVERT(varchar(19), p.SPCK_CREATED, 120) AS created, c.COR_QTY_ORDERED, c.COR_QTY_INVOICED
        FROM SO_PICKNOTE p JOIN COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE
        WHERE c.COR_CUSTOMER_CODE = @cus AND p.SPCK_CREATED BETWEEN DATEADD(day, -7, @when) AND DATEADD(day, 7, @when)
        ORDER BY p.SPCK_NUMBER, c.COR_LINE_NUM;';
    EXEC sp_executesql @sql, N'@p int', @p = @PICK;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'CUS_PICKS not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 4. Price-per and order-type values in use (counts only), to read prices the way Access does
BEGIN TRY
    SET @sql = N'SELECT ''PRICE_PER'' AS grid, ISNULL(CAST(COR_FORN_PRI_PER AS varchar(10)), ''NULL'') AS forn_pri_per, COUNT(*) AS lines_
        FROM COR_TBL WHERE COR_UNIQUE IN (SELECT SPCK_COR_UNIQUE FROM SO_PICKNOTE) GROUP BY COR_FORN_PRI_PER ORDER BY COUNT(*) DESC;';
    EXEC sp_executesql @sql;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'PRICE_PER not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;
