-- check_orders_for_selina.sql  -  READ ONLY, changes nothing.
--
-- Selina, 3 Dec: "a couple of deferred sales orders in Access SC ... negative value lines and this is not something
-- Sage allows. Is it possible for you to migrate one standalone order ... 10017141 and the other one is 10017198".
--
-- For the orders listed below, three grids:
--   LINES  every line of the order in Access (ASC_COR_TBL), with what the migration does with it and why:
--          loaded / not taken (and the rule) / held back (a negative price is a credit, which X3 can't hold on an order)
--   VIEW   the rows the migration view gives for these orders (migration.vw_SOH_V2) - exactly what goes into YA004SOHPJ
--   ALL    every column of those Access lines (SELECT *), so how Access marks an order "deferred" can be seen, not guessed
-- Run AFTER sql/views_v2.sql (tonight's step 2). Results To File, tab delimited: orders_for_selina.txt.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

DECLARE @orders TABLE (num varchar(20) PRIMARY KEY);
INSERT INTO @orders VALUES ('10017141'), ('10017198');       -- a table variable: in memory, nothing in SDILive changes

SELECT 'LINES' AS grid,
       LTRIM(RTRIM(c.COR_OUR_NUMBER))                          AS access_order,
       c.COR_LINE_NUM                                          AS line,
       LTRIM(RTRIM(c.COR_CUSTOMER_CODE))                       AS access_customer,
       xc.SAGE_CODE                                            AS sage_customer,
       LTRIM(RTRIM(c.COR_PART_ONLY))                           AS part,
       ISNULL(i.ITMDES, '')                                    AS description,
       ISNULL(c.COR_ORDER_STATUS, '')                          AS status,
       c.COR_QTY_ORDERED                                       AS qty_ordered,
       ISNULL(c.COR_QTY_DELIVERED, 0)                          AS qty_delivered,
       c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0)      AS qty_outstanding,
       c.COR_ORIG_PRICE, c.COR_ORIG_PRICE_PER, c.COR_DISC_PRICE, c.COR_DISC_PRICE_PER,
       CAST(COALESCE(
            CASE WHEN ISNULL(c.COR_DISC_PRICE, 0) <> 0
                 THEN c.COR_DISC_PRICE / NULLIF(CAST(c.COR_DISC_PRICE_PER AS decimal(18, 6)), 0) END,
            CASE WHEN ISNULL(c.COR_ORIG_PRICE, 0) <> 0
                 THEN c.COR_ORIG_PRICE / NULLIF(CAST(c.COR_ORIG_PRICE_PER AS decimal(18, 6)), 0) END,
            0) AS decimal(18, 5))                              AS unit_price_migrated,
       ISNULL(c.COR_CURRENCY, '')                              AS currency,
       CONVERT(varchar(10), c.COR_ORDER_DATE, 103)             AS order_date,
       CONVERT(varchar(10), c.COR_CUSTOMER_DUE, 103)           AS customer_due,
       CONVERT(varchar(10), c.COR_EXPECTED_DATE, 103)          AS expected,
       LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_ORDER, '')))          AS customer_order,
       CASE
         WHEN LTRIM(RTRIM(ISNULL(c.COR_PART_ONLY, ''))) = ''                  THEN 'not taken: no part code'
         WHEN LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) = ''              THEN 'not taken: no customer'
         WHEN ISNULL(c.COR_ORDER_STATUS, '') NOT IN ('', 'B', 'H')
              THEN 'not taken: status ' + ISNULL(c.COR_ORDER_STATUS, '') + ' (only blank, B and H are open orders)'
         WHEN c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) <= 0         THEN 'not taken: nothing outstanding (quantity 0 or negative)'
         WHEN xc.SAGE_CODE IS NULL                                            THEN 'not taken: customer has no Sage account'
         WHEN COALESCE(NULLIF(c.COR_DISC_PRICE, 0), c.COR_ORIG_PRICE, 0) < 0  THEN 'held back: negative price - a credit, which an X3 order line cannot hold'
         ELSE 'loaded'
       END                                                     AS in_the_migration
FROM dbo.ASC_COR_TBL c
LEFT JOIN migration.XREF_SAGE_BPC xc
       ON xc.ACCESS_CODE = LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT
LEFT JOIN migration.ITM_LOOKUP i
       ON i.code = UPPER(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LTRIM(RTRIM(c.COR_PART_ONLY)), CHAR(160), ''),
                         ' ', ''), '&', ''), '(', ''), ')', ''), '.', '-')) COLLATE DATABASE_DEFAULT
WHERE LTRIM(RTRIM(c.COR_OUR_NUMBER)) COLLATE DATABASE_DEFAULT IN (SELECT num FROM @orders)
ORDER BY access_order, line;

SELECT 'VIEW' AS grid, v.*
FROM migration.vw_SOH_V2 v
WHERE v.REF_ORDER_NUMBER IN (SELECT num FROM @orders)
ORDER BY v.REF_ORDER_NUMBER, v.SOPLIN;

SELECT 'ALL' AS grid, c.*
FROM dbo.ASC_COR_TBL c
WHERE LTRIM(RTRIM(c.COR_OUR_NUMBER)) COLLATE DATABASE_DEFAULT IN (SELECT num FROM @orders)
ORDER BY c.COR_OUR_NUMBER, c.COR_LINE_NUM;
