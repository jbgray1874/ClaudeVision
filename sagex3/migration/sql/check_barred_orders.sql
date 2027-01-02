-- check_barred_orders.sql - READ ONLY, changes nothing. 2 Jan 2027, for Selina's question on barred (SBAR) sales orders.
-- The sales order file holds every open order with status blank, B or H. Access also has an order TYPE, and SBAR is barred.
-- Grid 1: open orders counted by type and status. Grid 2: only the orders where "type SBAR" and "status B" disagree.
-- A few seconds. Both grids are short, so a screenshot is enough.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'COUNT' AS grid, LTRIM(RTRIM(ISNULL(COR_ORDER_TYPE, ''))) AS order_type, LTRIM(RTRIM(ISNULL(COR_ORDER_STATUS, ''))) AS order_status,
       COUNT(DISTINCT LTRIM(RTRIM(COR_OUR_NUMBER))) AS orders, COUNT(*) AS lines
FROM dbo.COR_TBL
WHERE COR_QTY_ORDERED - ISNULL(COR_QTY_DELIVERED, 0) >= 0.001 AND ISNULL(COR_ORDER_STATUS, '') IN ('', 'B', 'H')
GROUP BY LTRIM(RTRIM(ISNULL(COR_ORDER_TYPE, ''))), LTRIM(RTRIM(ISNULL(COR_ORDER_STATUS, '')))
ORDER BY order_type, order_status;

SELECT 'DIFFERENT' AS grid, LTRIM(RTRIM(COR_OUR_NUMBER)) AS order_no, LTRIM(RTRIM(ISNULL(COR_ORDER_TYPE, ''))) AS order_type,
       LTRIM(RTRIM(ISNULL(COR_ORDER_STATUS, ''))) AS order_status, COUNT(*) AS lines
FROM dbo.COR_TBL
WHERE COR_QTY_ORDERED - ISNULL(COR_QTY_DELIVERED, 0) >= 0.001 AND ISNULL(COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND CASE WHEN LTRIM(RTRIM(ISNULL(COR_ORDER_TYPE, ''))) = 'SBAR' THEN 1 ELSE 0 END
   <> CASE WHEN LTRIM(RTRIM(ISNULL(COR_ORDER_STATUS, ''))) = 'B' THEN 1 ELSE 0 END
GROUP BY LTRIM(RTRIM(COR_OUR_NUMBER)), LTRIM(RTRIM(ISNULL(COR_ORDER_TYPE, ''))), LTRIM(RTRIM(ISNULL(COR_ORDER_STATUS, '')))
ORDER BY order_no;
