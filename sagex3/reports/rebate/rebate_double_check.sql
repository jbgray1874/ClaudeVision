-- rebate_double_check.sql - READ ONLY: nothing in Access is changed (it fills one temporary table of its own).
-- Run on SDILive in SSMS, Results to File (tab delimited), save as rebate_double_check.txt.
-- Finds every Morrisons goalpost or branded bay invoiced since 1 Sep 2026, on the commission part list or not (REP-22).
--   INVOICED  the invoice lines; in_list says whether the part is on the commission list
--   OPEN      the same parts on open sales order lines, not yet fully invoiced
--   DESPATCH  the pick / despatch records of those orders: when they went out
--   CHECK     when it was run, and anything that couldn't be read
-- v3, 24 Dec (Nick Garrish, 23 Dec: Pepsi, Guinness, Regina and Coke were completed in November / December). v2 looked only
-- at the short description (PMA_DESC_1, 30 characters), so 'OS DIA01 Guinness Morrisons Branded Bays' (part OS Guinness Bay)
-- and the 12264 drinks bays (12264-01 OS, 12264-01 OS CCE) were cut off before the words it looked for. v3 reads every
-- description Access holds, takes the whole 12264 range, and lists everything invoiced to those four brands' own accounts.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
DECLARE @since date = '2026-09-01';

IF OBJECT_ID('tempdb..#want') IS NOT NULL DROP TABLE #want;
CREATE TABLE #want (code nvarchar(60) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY, descr nvarchar(400) COLLATE DATABASE_DEFAULT NULL,
                    on_list int NOT NULL, fits int NOT NULL);
INSERT INTO #want (code, descr, on_list, fits)
SELECT x.code, MAX(x.descr),
       MAX(CASE WHEN x.code IN (
                '10932-00-GA1 HAR', '10932-00-GA1 M&M', '10932-00-GA HVL', '10932-00-GA1 KEN', '10932-00-GA1 B/B',
                '10932-00-GA1 BEL', '10932-00-GA1 CAD', '10932-00-GA1 TOB', '10932-00-GA1 BRU', '10932-00-GA1 NES',
                '10932-00-GA1 ROW', '10932-00-GA1 GOU', '10932-00-GA1 VOL', '10932-00-GA1 SH', '10932-00-GA1 TET',
                '10932-00-GA1 QW', '10932-00-GA1 COM', 'LRS01- RIBENA', 'LRS01- LUCOZADE', 'WMM01-GOALPOST',
                '10932-00-GA1 HEI') THEN 1 ELSE 0 END),
       MAX(CASE WHEN x.code LIKE '10932%' OR x.code LIKE '12264%' OR x.code LIKE 'LRS01%' OR x.code LIKE 'WMM01-GOAL%'
                  OR x.words LIKE '%MORRISON%' OR x.words LIKE '%GOALPOST%' OR x.words LIKE '%GOAL POST%'
                  OR x.words LIKE '%GATEPOST%' OR x.words LIKE '%BRANDED BAY%' OR x.words LIKE '%STAND BAY%'
                  OR x.words LIKE '%STANDBAY%' THEN 1 ELSE 0 END)
FROM (SELECT y.code, y.words, CASE WHEN LEN(y.d3) > LEN(y.nm) THEN y.d3 WHEN y.nm <> N'' THEN y.nm WHEN y.d0 <> N'' THEN y.d0 ELSE y.d1 END AS descr
      FROM (SELECT z.code, z.d0, z.d1, z.d3, z.nm, UPPER(z.d0 + N' ' + z.d1 + N' ' + z.d3 + N' ' + z.nm) AS words
            FROM (SELECT CAST(UPPER(LTRIM(RTRIM(p.PMA_PART_ONLY))) AS nvarchar(60)) COLLATE DATABASE_DEFAULT          AS code,
                         CAST(LTRIM(RTRIM(ISNULL(p.PMA_DESC, ''))) AS nvarchar(100)) COLLATE DATABASE_DEFAULT         AS d0,
                         CAST(LTRIM(RTRIM(ISNULL(p.PMA_DESC_1, ''))) AS nvarchar(100)) COLLATE DATABASE_DEFAULT       AS d1,
                         CAST(LTRIM(RTRIM(ISNULL(p.PMA_DESC_3, ''))) AS nvarchar(200)) COLLATE DATABASE_DEFAULT       AS d3,
                         CAST(LTRIM(RTRIM(ISNULL(k.STKNAME, ''))) AS nvarchar(100)) COLLATE DATABASE_DEFAULT          AS nm
                  FROM dbo.ASC_PMA_TBL p
                  LEFT JOIN dbo.STK_STOCK k ON LTRIM(RTRIM(k.STKCODE)) COLLATE DATABASE_DEFAULT
                                             = LTRIM(RTRIM(p.PMA_PART_ONLY)) COLLATE DATABASE_DEFAULT
                  WHERE LTRIM(RTRIM(ISNULL(p.PMA_PART_ONLY, ''))) <> '') z) y) x
GROUP BY x.code;

-- 1. invoiced
SELECT 'INVOICED' AS grid,
       CASE WHEN w.on_list = 1 THEN 'on list' WHEN w.fits = 1 THEN 'not on list' ELSE 'brand account, other product' END AS in_list,
       LTRIM(RTRIM(i.TBI_CUS))                                   AS customer_code,
       LTRIM(RTRIM(ISNULL(a.CUNAME, '')))                        AS customer_name,
       LTRIM(RTRIM(i.TBI_PART_ONLY))                             AS part_code,
       REPLACE(REPLACE(REPLACE(ISNULL(w.descr, ''), CHAR(9), ' '), CHAR(10), ' '), CHAR(13), ' ') AS description,
       CAST(c.COR_PRICE_PER AS decimal(18, 5))                   AS price_per,
       CAST(i.TBI_QTY AS decimal(18, 5))                         AS quantity,
       CAST(i.TBI_QTY * c.COR_PRICE_PER AS decimal(18, 2))       AS value,
       LTRIM(RTRIM(i.TBI_INVOICE_NO))                            AS invoice_no,
       CONVERT(varchar(10), i.TBI_INVOICE_DATE, 23)              AS invoice_date,
       CONVERT(varchar(10), c.COR_CUSTOMER_DUE, 23)              AS due_date,
       LTRIM(RTRIM(i.TBI_OUR))                                   AS order_no,
       CONVERT(varchar(10), c.COR_ORDER_DATE, 23)                AS order_date,
       LTRIM(RTRIM(ISNULL(c.COR_PROJECT, '')))                   AS project_no
FROM TBI_TBL i
LEFT JOIN COR_TBL c       ON i.TBI_PART_ONLY = c.COR_PART_ONLY AND i.TBI_PART_REV = c.COR_PART_REV
                         AND c.COR_OUR_NUMBER = i.TBI_OUR AND c.COR_SUB = i.TBI_SUB
LEFT JOIN SL_ACCOUNTS a   ON a.CUCODE = i.TBI_CUS COLLATE LATIN1_GENERAL_BIN
LEFT JOIN #want w         ON w.code = UPPER(LTRIM(RTRIM(i.TBI_PART_ONLY))) COLLATE DATABASE_DEFAULT
WHERE i.TBI_INVOICE_DATE >= @since
  AND (w.fits = 1 OR w.on_list = 1 OR LTRIM(RTRIM(i.TBI_CUS)) IN ('BSD01', 'CCE01', 'DIA01', 'SOF01'))
ORDER BY i.TBI_INVOICE_DATE, customer_code, part_code;

-- 2. still open
SELECT 'OPEN' AS grid, CASE WHEN w.on_list = 1 THEN 'on list' ELSE 'not on list' END AS in_list,
       LTRIM(RTRIM(c.COR_CUSTOMER_CODE))                         AS customer_code,
       LTRIM(RTRIM(c.COR_PART_ONLY))                             AS part_code,
       REPLACE(REPLACE(REPLACE(ISNULL(w.descr, ''), CHAR(9), ' '), CHAR(10), ' '), CHAR(13), ' ') AS description,
       LTRIM(RTRIM(c.COR_OUR_NUMBER))                            AS order_no,
       ISNULL(c.COR_ORDER_STATUS, '')                            AS status,
       CONVERT(varchar(10), c.COR_ORDER_DATE, 23)                AS order_date,
       CONVERT(varchar(10), c.COR_CUSTOMER_DUE, 23)              AS due_date,
       CAST(c.COR_QTY_ORDERED AS decimal(18, 3))                 AS ordered,
       CAST(c.COR_QTY_DELIVERED AS decimal(18, 3))               AS delivered,
       CAST(c.COR_QTY_INVOICED AS decimal(18, 3))                AS invoiced,
       CAST(c.COR_PRICE_PER AS decimal(18, 5))                   AS price_per
FROM COR_TBL c
JOIN #want w ON w.code = UPPER(LTRIM(RTRIM(c.COR_PART_ONLY))) COLLATE DATABASE_DEFAULT AND (w.fits = 1 OR w.on_list = 1)
WHERE ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H') AND c.COR_QTY_ORDERED > c.COR_QTY_INVOICED
ORDER BY c.COR_CUSTOMER_DUE, customer_code, part_code;

-- 3. when they went out
BEGIN TRY
    EXEC sp_executesql N'
    SELECT ''DESPATCH'' AS grid, LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) AS customer_code, LTRIM(RTRIM(c.COR_PART_ONLY)) AS part_code,
           LTRIM(RTRIM(c.COR_OUR_NUMBER)) AS order_no, COUNT(*) AS pick_notes,
           CAST(SUM(ISNULL(p.SPCK_QTY_DESPATCHED, 0)) AS decimal(18, 3)) AS despatched,
           CONVERT(varchar(10), MIN(p.SPCK_CREATED), 23) AS first_picked, CONVERT(varchar(10), MAX(p.SPCK_CREATED), 23) AS last_picked,
           CONVERT(varchar(10), MIN(d.SDSP_CREATED), 23) AS first_despatch, CONVERT(varchar(10), MAX(d.SDSP_CREATED), 23) AS last_despatch
    FROM SO_PICKNOTE p
    JOIN COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE
    JOIN #want w ON w.code = UPPER(LTRIM(RTRIM(c.COR_PART_ONLY))) COLLATE DATABASE_DEFAULT AND (w.fits = 1 OR w.on_list = 1)
    LEFT JOIN SO_DESPATCH d ON d.SDSP_UNIQUE = p.SPCK_SDSP_UNIQUE
    WHERE p.SPCK_CREATED >= @s
    GROUP BY LTRIM(RTRIM(c.COR_CUSTOMER_CODE)), LTRIM(RTRIM(c.COR_PART_ONLY)), LTRIM(RTRIM(c.COR_OUR_NUMBER))
    ORDER BY last_picked, customer_code, part_code;', N'@s date', @s = @since;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'DESPATCH not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

SELECT 'CHECK' AS grid, 'run at' AS item, CONVERT(varchar(19), GETDATE(), 120) AS value;
SELECT 'CHECK' AS grid, 'products looked for' AS item, CONVERT(varchar(20), COUNT(*)) AS value FROM #want WHERE fits = 1 OR on_list = 1;
SELECT 'CHECK' AS grid, 'on the list but not in Access''s product master' AS item, CONVERT(varchar(20), 21 - COUNT(*)) AS value
FROM #want WHERE on_list = 1;
DROP TABLE #want;
