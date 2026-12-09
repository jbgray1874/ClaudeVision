-- product_article_ean.sql  -  READ ONLY, changes nothing. Temporary tables in tempdb only.
--
-- 9 Dec (Sue, Customer Services): "where we have names over 30 characters will you split these across 2 fields so they
-- both show as customer article number needs to be on the paperwork like the [a customer's] UPC ... Preferably one for Article
-- Number and for Barcode EAN number" and "we don't need Standard line on the information for the customer - just
-- actual description and article and ean number".
--
-- Access keeps the customer's article number and the EAN barcode inside the product's description 3 (the part
-- master's PMA_DESC_3), e.g. "<name> 4939435927 EAN 40585464516". The migration takes only the first 30 characters
-- (Sage X3's description length), so the numbers are cut off. This lists every product whose description holds an
-- EAN, a UPC or more than 30 characters, IN FULL, with who orders it - for article_ean_sheet.py to split into
-- name / article number / EAN for Sue to check. It also lists any Access column that looks like a barcode or a
-- customer part number, in case Access holds them somewhere else too.
--
-- Two grids, each starting with its label. Results To File, tab delimited, as product_article_ean.txt; send it back.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

-- ---- COLUMNS: anything in Access that looks like a barcode / EAN / UPC / article / customer part number --------
SELECT 'COLUMNS' AS grid, c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH
FROM INFORMATION_SCHEMA.COLUMNS c
JOIN INFORMATION_SCHEMA.TABLES t ON t.TABLE_NAME = c.TABLE_NAME AND t.TABLE_SCHEMA = c.TABLE_SCHEMA
WHERE t.TABLE_TYPE = 'BASE TABLE' AND t.TABLE_SCHEMA = 'dbo'
  AND (c.COLUMN_NAME LIKE '%[_]EAN%' OR c.COLUMN_NAME LIKE 'EAN%' OR c.COLUMN_NAME LIKE '%UPC%'
       OR c.COLUMN_NAME LIKE '%BARCODE%' OR c.COLUMN_NAME LIKE '%BAR[_]CODE%' OR c.COLUMN_NAME LIKE '%ARTICLE%'
       OR c.COLUMN_NAME LIKE '%CUST%PART%' OR c.COLUMN_NAME LIKE '%CUSTPART%' OR c.COLUMN_NAME LIKE '%GTIN%')
ORDER BY c.TABLE_NAME, c.COLUMN_NAME;

-- ---- who orders each product (open lines, last order, its customer) ------------------------------------------
IF OBJECT_ID('tempdb..#cor') IS NOT NULL DROP TABLE #cor;
SELECT LTRIM(RTRIM(COR_PART_ONLY)) COLLATE DATABASE_DEFAULT AS code,
       SUM(CASE WHEN ISNULL(COR_QTY_ORDERED, 0) > ISNULL(COR_QTY_DELIVERED, 0) THEN 1 ELSE 0 END) AS open_lines,
       MAX(COR_ORDER_DATE) AS last_order
INTO   #cor
FROM   dbo.ASC_COR_TBL
WHERE  LTRIM(RTRIM(ISNULL(COR_PART_ONLY, ''))) <> ''
GROUP BY LTRIM(RTRIM(COR_PART_ONLY));
CREATE CLUSTERED INDEX ix_cor ON #cor(code);

IF OBJECT_ID('tempdb..#cust') IS NOT NULL DROP TABLE #cust;
SELECT x.code, MAX(LTRIM(RTRIM(o.COR_CUSTOMER_CODE))) AS last_customer
INTO   #cust
FROM   #cor x
JOIN   dbo.ASC_COR_TBL o ON LTRIM(RTRIM(o.COR_PART_ONLY)) COLLATE DATABASE_DEFAULT = x.code
                        AND o.COR_ORDER_DATE = x.last_order
GROUP BY x.code;

-- ---- DESC: every product whose description holds an EAN / UPC or is over 30 characters, in full -------------
SELECT 'DESC' AS grid,
       LTRIM(RTRIM(p.PMA_PART_ONLY))                                        AS code,
       MAX(CAST(LTRIM(RTRIM(ISNULL(p.PMA_DESC_1, ''))) AS nvarchar(400)))   AS desc1,
       MAX(CAST(LTRIM(RTRIM(ISNULL(p.PMA_DESC_3, ''))) AS nvarchar(400)))   AS desc3,
       MAX(LEN(LTRIM(RTRIM(ISNULL(p.PMA_DESC_3, '')))))                     AS desc3_len,
       MAX(CAST(LTRIM(RTRIM(ISNULL(s.STKNAME, ''))) AS nvarchar(400)))      AS stkname,
       MAX(CAST(ISNULL(p.PMA_DO_NOT_USE, 0) AS int))                        AS do_not_use,
       MAX(ISNULL(c.open_lines, 0))                                         AS open_so_lines,
       MAX(c.last_order)                                                    AS last_order,
       MAX(ISNULL(u.last_customer, ''))                                     AS last_customer,
       -- 9 Dec: Access's own barcode fields (found by the COLUMNS grid on the first run)
       MAX(LTRIM(RTRIM(ISNULL(p.PMA_EAN_CODE, ''))))                        AS pma_ean_code,
       MAX(LTRIM(RTRIM(ISNULL(p.PMA_BAR_CODE, ''))))                        AS pma_bar_code,
       MAX(LTRIM(RTRIM(ISNULL(s.STK_BARCODE, ''))))                         AS stk_barcode
FROM   dbo.ASC_PMA_TBL p
-- 9 Dec: STK_STOCK and the part master use different collations (BIN / CI_AS) - both sides to the database's
LEFT JOIN dbo.STK_STOCK s ON LTRIM(RTRIM(s.STKCODE)) COLLATE DATABASE_DEFAULT
                           = LTRIM(RTRIM(p.PMA_PART_ONLY)) COLLATE DATABASE_DEFAULT
LEFT JOIN #cor  c ON c.code = LTRIM(RTRIM(p.PMA_PART_ONLY)) COLLATE DATABASE_DEFAULT
LEFT JOIN #cust u ON u.code = LTRIM(RTRIM(p.PMA_PART_ONLY)) COLLATE DATABASE_DEFAULT
WHERE  LTRIM(RTRIM(ISNULL(p.PMA_PART_ONLY, ''))) <> ''
  AND (p.PMA_DESC_3 LIKE '%EAN%' OR p.PMA_DESC_3 LIKE '%UPC%' OR LEN(LTRIM(RTRIM(ISNULL(p.PMA_DESC_3, '')))) > 30
       OR s.STKNAME LIKE '%EAN%' OR p.PMA_DESC_1 LIKE '%EAN%'
       OR LTRIM(RTRIM(ISNULL(p.PMA_EAN_CODE, ''))) <> '' OR LTRIM(RTRIM(ISNULL(p.PMA_BAR_CODE, ''))) <> ''
       OR LTRIM(RTRIM(ISNULL(s.STK_BARCODE, ''))) <> '')
GROUP BY LTRIM(RTRIM(p.PMA_PART_ONLY))
ORDER BY code;
