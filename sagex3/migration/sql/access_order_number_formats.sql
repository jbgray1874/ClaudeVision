-- access_order_number_formats.sql  -  READ ONLY, changes nothing.  Run against SDILive.
--
-- 15 Dec (Marc: "confirm the current length and data type of the order number for each transaction type"), for the
-- new column in Acuity's load templates that will carry the Access order number on each migrated order:
--   DECLARED  the column's type and length as Access defines it
--   SEEN      what the open orders actually hold: shortest / longest, and an example of each
-- Purchase orders ASC_POR_TBL.POR_NUMBER, sales orders ASC_COR_TBL.COR_OUR_NUMBER, works orders ASC_WOR_TBL.WOR_ORDER.

SET NOCOUNT ON;

SELECT 'DECLARED' AS grid, TABLE_NAME, COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE
FROM   INFORMATION_SCHEMA.COLUMNS
WHERE  (TABLE_NAME = 'ASC_POR_TBL' AND COLUMN_NAME = 'POR_NUMBER')
   OR  (TABLE_NAME = 'ASC_COR_TBL' AND COLUMN_NAME = 'COR_OUR_NUMBER')
   OR  (TABLE_NAME = 'ASC_WOR_TBL' AND COLUMN_NAME = 'WOR_ORDER')
ORDER BY TABLE_NAME;

SELECT 'SEEN' AS grid, 'Purchase order' AS kind, COUNT(DISTINCT n) AS open_orders, MIN(LEN(n)) AS shortest, MAX(LEN(n)) AS longest,
       MIN(n) AS example_low, MAX(n) AS example_high,
       SUM(CASE WHEN n LIKE '%[^0-9]%' THEN 1 ELSE 0 END) AS not_all_digits
FROM  (SELECT DISTINCT LTRIM(RTRIM(CAST(POR_NUMBER AS varchar(30)))) AS n FROM dbo.ASC_POR_TBL
       WHERE POR_QTY_ORDERED - ISNULL(POR_QTY_DELIVERED, 0) - ISNULL(POR_QTY_REJECTED, 0) >= 0.001) x
UNION ALL
SELECT 'SEEN', 'Sales order', COUNT(DISTINCT n), MIN(LEN(n)), MAX(LEN(n)), MIN(n), MAX(n),
       SUM(CASE WHEN n LIKE '%[^0-9]%' THEN 1 ELSE 0 END)
FROM  (SELECT DISTINCT LTRIM(RTRIM(CAST(COR_OUR_NUMBER AS varchar(30)))) AS n FROM dbo.ASC_COR_TBL
       WHERE COR_QTY_ORDERED - ISNULL(COR_QTY_DELIVERED, 0) > 0 AND ISNULL(COR_ORDER_STATUS, '') IN ('', 'B', 'H')) x
UNION ALL
SELECT 'SEEN', 'Works order', COUNT(DISTINCT n), MIN(LEN(n)), MAX(LEN(n)), MIN(n), MAX(n),
       SUM(CASE WHEN n LIKE '%[^0-9]%' THEN 1 ELSE 0 END)
FROM  (SELECT DISTINCT LTRIM(RTRIM(CAST(WOR_ORDER AS varchar(30)))) AS n FROM dbo.ASC_WOR_TBL
       WHERE LTRIM(RTRIM(ISNULL(WOR_STATUS, ''))) = '') x;
