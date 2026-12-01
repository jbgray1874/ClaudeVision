-- check_pick_fields.sql - READ ONLY, changes nothing (1 Dec 2026, REP-27 / SCRUM-366).
-- Access's commercial invoice reads dbo.UDEF_COMMERCIAL_INVOICE (found by find_commercial_invoice_query.sql): open
-- sales-order lines with the part's commodity code, origin (PMA_ANAL_FIELD5), weight (PMA_WEIGHT), the line price and
-- the Metal / Joinery / Acrylic flags. It does NOT hold the pick note or its quantity, so the report joins them itself.
-- This shows, for the 21 Sep sample's pick note, which fields hold the pick number and the "Del Qty", so the portal
-- reads exactly what Access prints (the sample: 5 lines on 2 sales orders, Del Qty 200 / 80 / 20 / 40 / 21).
-- Each part runs on its own; one that fails prints its message and the rest still run.
-- Run in SSMS against SDILive, Results To File (tab delimited), saved as check_pick_fields.txt. It holds a few order
-- lines and one delivery address - not for git.
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
DECLARE @PICK int = 40015356;              -- the sample's pick note
DECLARE @sql nvarchar(max);

-- 1. The sales-order lines carrying that pick note number, with every quantity that could be "Del Qty"
BEGIN TRY
    SET @sql = N'SELECT ''PICKLINES'' AS grid, COR_OUR_NUMBER, COR_LINE_NUM, COR_PART_ONLY, COR_CUSTOMER_ORDER,
        COR_PCK_PICK_NO, COR_PCK_PRINT_WHEN, COR_QTY_ORDERED, COR_QTY_PICKED, COR_THIS_DVY_QTY, COR_QTY_DELIVERED,
        COR_QTY_INVOICED, COR_PRICE_PER, COR_FOREIGN_PRICE, COR_CURRENCY, COR_ORDER_TYPE, COR_DSP_NOTE
        FROM COR_TBL WHERE COR_PCK_PICK_NO = @p ORDER BY COR_OUR_NUMBER, COR_LINE_NUM;';
    EXEC sp_executesql @sql, N'@p int', @p = @PICK;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'PICKLINES not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 2. The pick-note table (SO_PICKNOTE): is it used at all, and does it hold this pick?
BEGIN TRY
    SET @sql = N'SELECT ''SPCK_USE'' AS grid, COUNT(*) AS rows_, MIN(SPCK_NUMBER) AS min_no, MAX(SPCK_NUMBER) AS max_no,
        CONVERT(varchar(19), MAX(SPCK_CREATED), 120) AS last_created FROM SO_PICKNOTE;
        SELECT ''SPCK'' AS grid, SPCK_NUMBER, SPCK_COR_UNIQUE, SPCK_QTY, SPCK_QTY_CONFIRMED, SPCK_QTY_DESPATCHED,
        SPCK_STATUS, SPCK_SDSP_UNIQUE, SPCK_GROSS_WEIGHT, SPCK_NETT_WEIGHT FROM SO_PICKNOTE WHERE SPCK_NUMBER = @p;';
    EXEC sp_executesql @sql, N'@p int', @p = @PICK;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'SO_PICKNOTE not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 3. The despatch table (SO_DESPATCH: pallets, weight, carrier): is it used?
BEGIN TRY
    SET @sql = N'SELECT ''SDSP_USE'' AS grid, COUNT(*) AS rows_, CONVERT(varchar(19), MAX(SDSP_CREATED), 120) AS last_created
        FROM SO_DESPATCH;';
    EXEC sp_executesql @sql;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'SO_DESPATCH not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 4. The delivery-address record the view joins (CORDEL), for the first order on the pick
BEGIN TRY
    SET @sql = N'SELECT TOP 1 ''CORDEL'' AS grid, d.* FROM CORDEL d
        WHERE d.OUR IN (SELECT COR_OUR_NUMBER FROM COR_TBL WHERE COR_PCK_PICK_NO = @p);';
    EXEC sp_executesql @sql, N'@p int', @p = @PICK;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'CORDEL not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 5. The deliveries of those orders (delivery note numbers and dates)
BEGIN TRY
    SET @sql = N'SELECT ''DVY'' AS grid, DHH_ORIGIN, DHH_ORDER_NO, DHH_DELIVERYNOTE_NO, CONVERT(varchar(19), DHH_DATE_UPDATED, 120) AS updated
        FROM AA_DELIVERY_HISTORY_VIEW
        WHERE DHH_ORDER_NO IN (SELECT COR_OUR_NUMBER FROM COR_TBL WHERE COR_PCK_PICK_NO = @p) ORDER BY DHH_DATE_UPDATED;';
    EXEC sp_executesql @sql, N'@p int', @p = @PICK;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'DVY not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- 6. How complete the customs data is on the open lines the view lists (counts only)
BEGIN TRY
    SET @sql = N'SELECT ''GAPS'' AS grid, COUNT(*) AS open_lines,
        SUM(CASE WHEN ISNULL([Commodity Code], '''') = '''' THEN 1 ELSE 0 END) AS no_commodity,
        SUM(CASE WHEN ISNULL([Country of Origin], '''') = '''' THEN 1 ELSE 0 END) AS no_origin,
        SUM(CASE WHEN ISNULL([Weight per], 0) = 0 THEN 1 ELSE 0 END) AS no_weight,
        SUM(CASE WHEN ISNULL([Price Per], 0) = 0 THEN 1 ELSE 0 END) AS no_price,
        SUM(CASE WHEN [Metal] = '''' AND [Joinery] = '''' AND [Acylic] = '''' THEN 1 ELSE 0 END) AS no_material
        FROM dbo.UDEF_COMMERCIAL_INVOICE;';
    EXEC sp_executesql @sql;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'GAPS not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;
