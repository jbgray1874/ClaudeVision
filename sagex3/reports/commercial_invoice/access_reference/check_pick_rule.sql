-- check_pick_rule.sql - READ ONLY, changes nothing (1 Dec 2026, REP-27 / SCRUM-366).
-- check_pick_fields.sql showed (1 Dec): pick notes are in SO_PICKNOTE (SPCK_NUMBER 40000000-40016249, still used),
-- one row per sales-order line (SPCK_COR_UNIQUE -> COR_TBL.COR_UNIQUE), with the quantity picked / despatched and
-- weights. Pick note 40015356 holds ONE line (qty 200, 5,000 kg), but the 21 Sep sample invoice numbered 40015356 has
-- five lines on two sales orders - so Access's "From pick note number" takes the pick notes after it too.
-- This shows the pick notes around it with their sales-order line, part and customer (the rule), how pick numbers are
-- used, the prices (to match the sample's EUR 125 / 88), and the delivery / customer records the invoice prints.
-- Each part runs on its own. Run in SSMS against SDILive, Results To File (tab delimited), saved as
-- check_pick_rule.txt. It holds order lines and addresses - not for git.
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
DECLARE @FROM int = 40015350, @TO int = 40015375, @sql nvarchar(max);

-- 1. The pick notes around the sample's, each with its sales-order line
BEGIN TRY
    SET @sql = N'SELECT ''PICKS'' AS grid, p.SPCK_NUMBER, p.SPCK_UNIQUE, p.SPCK_COR_UNIQUE, c.COR_OUR_NUMBER, c.COR_LINE_NUM,
        c.COR_PART_ONLY, c.COR_CUSTOMER_CODE, c.COR_CUSTOMER_ORDER, p.SPCK_QTY, p.SPCK_QTY_CONFIRMED, p.SPCK_QTY_DESPATCHED,
        p.SPCK_STATUS, p.SPCK_SDSP_UNIQUE, p.SPCK_SCSG_UNIQUE, CONVERT(varchar(19), p.SPCK_CREATED, 120) AS created,
        p.SPCK_NETT_WEIGHT, p.SPCK_GROSS_WEIGHT, c.COR_PRICE_PER, c.COR_FOREIGN_PRICE, c.COR_CURRENCY, c.COR_ORDER_TYPE,
        c.COR_QTY_ORDERED, c.COR_QTY_DELIVERED, c.COR_QTY_INVOICED
        FROM SO_PICKNOTE p LEFT JOIN COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE
        WHERE p.SPCK_NUMBER BETWEEN @a AND @b ORDER BY p.SPCK_NUMBER, p.SPCK_UNIQUE;';
    EXEC sp_executesql @sql, N'@a int, @b int', @a = @FROM, @b = @TO;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'PICKS not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 2. How pick numbers are used: statuses, and whether one number ever covers several lines
BEGIN TRY
    SET @sql = N'SELECT ''STATUS'' AS grid, SPCK_STATUS, COUNT(*) AS rows_ FROM SO_PICKNOTE GROUP BY SPCK_STATUS ORDER BY SPCK_STATUS;
        SELECT ''PERNUMBER'' AS grid, lines_on_one_number, COUNT(*) AS pick_numbers
        FROM (SELECT SPCK_NUMBER, COUNT(*) AS lines_on_one_number FROM SO_PICKNOTE GROUP BY SPCK_NUMBER) x
        GROUP BY lines_on_one_number ORDER BY lines_on_one_number;';
    EXEC sp_executesql @sql;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'STATUS not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 3. The despatch records those pick notes point at (pallets, weight, carrier), if any
BEGIN TRY
    SET @sql = N'SELECT ''DESPATCH'' AS grid, d.SDSP_UNIQUE, d.SDSP_NUMBER, d.SDSP_STATUS, d.SDSP_NUMBER_OF_PALLETS, d.SDSP_TOTAL_WEIGHT,
        d.SDSP_CARRIER, CONVERT(varchar(19), d.SDSP_CREATED, 120) AS created
        FROM SO_DESPATCH d WHERE d.SDSP_UNIQUE IN (SELECT SPCK_SDSP_UNIQUE FROM SO_PICKNOTE WHERE SPCK_NUMBER BETWEEN @a AND @b);';
    EXEC sp_executesql @sql, N'@a int, @b int', @a = @FROM, @b = @TO;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'DESPATCH not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 4. The delivery-address record (CORDEL) and the customer record (CUS_TBL) for the sample's first sales order
BEGIN TRY
    SET @sql = N'SELECT TOP 1 ''CORDEL'' AS grid, d.* FROM CORDEL d
        WHERE d.OUR COLLATE DATABASE_DEFAULT IN (SELECT c.COR_OUR_NUMBER COLLATE DATABASE_DEFAULT FROM SO_PICKNOTE p
              JOIN COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE WHERE p.SPCK_NUMBER = @a + 6);';
    EXEC sp_executesql @sql, N'@a int', @a = @FROM;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'CORDEL not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

BEGIN TRY
    SET @sql = N'SELECT TOP 1 ''CUSTOMER'' AS grid, u.* FROM CUS_TBL u
        WHERE u.CUS_CODE COLLATE DATABASE_DEFAULT IN (SELECT c.COR_CUSTOMER_CODE COLLATE DATABASE_DEFAULT FROM SO_PICKNOTE p
              JOIN COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE WHERE p.SPCK_NUMBER = @a + 6);';
    EXEC sp_executesql @sql, N'@a int', @a = @FROM;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'CUSTOMER not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 5. The deliveries of the sample's orders (delivery note numbers) - the collation fixed
BEGIN TRY
    SET @sql = N'SELECT ''DVY'' AS grid, h.DHH_ORIGIN, h.DHH_ORDER_NO, h.DHH_DELIVERYNOTE_NO, CONVERT(varchar(19), h.DHH_DATE_UPDATED, 120) AS updated
        FROM AA_DELIVERY_HISTORY_VIEW h
        WHERE h.DHH_ORDER_NO COLLATE DATABASE_DEFAULT IN (SELECT c.COR_OUR_NUMBER COLLATE DATABASE_DEFAULT FROM SO_PICKNOTE p
              JOIN COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE WHERE p.SPCK_NUMBER BETWEEN @a AND @b)
        ORDER BY h.DHH_DATE_UPDATED;';
    EXEC sp_executesql @sql, N'@a int, @b int', @a = @FROM, @b = @TO;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'DVY not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;
