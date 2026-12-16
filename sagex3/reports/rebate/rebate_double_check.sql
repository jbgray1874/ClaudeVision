-- rebate_double_check.sql - READ ONLY. Run on SDILive in SSMS, Results to File, and upload the output.
-- 16 Dec (REP-22): rebate_rolling.sql found no rebate-part invoices in October or November 2026, and Nick and
-- Claire expected some. This looks wider, to make sure nothing is missed:
--   INVOICED  every invoice line since 1 Sep 2026 (to today) for any goalpost or branded bay, on the rebate list or
--             not: part 10932..., LRS01..., WMM01-GOAL..., or a description with GOALPOST / GOAL POST / GATEPOST /
--             BRANDED BAY. in_list says whether the part is on the rebate list.
--   OPEN      the same parts on open sales order lines (status '', B or H) not yet fully invoiced: ordered,
--             delivered and invoiced quantities, so delivered-not-invoiced and still-to-deliver both show.
--   VARIANTS  every such part invoiced since 1 Nov 2025 that is NOT on the rebate list, with its total - new
--             brands or variants the list may be missing.
-- 16 Dec v2: no temporary tables (Access's tables mix collations): the part list is written out in each query as
-- rebate_rolling.sql does, and any join between two tables names one collation on both sides. Nothing is written.
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'INVOICED' AS grid,
       CASE WHEN LTRIM(RTRIM(i.TBI_PART_ONLY)) = '10932-00-GA1 HEI' THEN 'off the list: sold to Morrisons'
            WHEN LTRIM(RTRIM(i.TBI_PART_ONLY)) IN (
                 '10932-00-GA1 HAR', '10932-00-GA1 M&M', '10932-00-GA HVL', '10932-00-GA1 KEN', '10932-00-GA1 B/B',
                 '10932-00-GA1 BEL', '10932-00-GA1 CAD', '10932-00-GA1 TOB', '10932-00-GA1 BRU', '10932-00-GA1 NES',
                 '10932-00-GA1 ROW', '10932-00-GA1 GOU', '10932-00-GA1 VOL', '10932-00-GA1 SH', '10932-00-GA1 TET',
                 '10932-00-GA1 QW', '10932-00-GA1 COM', 'LRS01- RIBENA', 'LRS01- LUCOZADE', 'WMM01-GOALPOST')
            THEN 'on list' ELSE 'not on list' END                AS in_list,
       LTRIM(RTRIM(i.TBI_CUS))                                   AS customer_code,
       LTRIM(RTRIM(ISNULL(a.CUNAME, '')))                        AS customer_name,
       LTRIM(RTRIM(i.TBI_PART_ONLY))                             AS part_code,
       LTRIM(RTRIM(ISNULL(p.PMA_DESC_1, '')))                    AS description,
       CAST(c.COR_PRICE_PER AS decimal(18, 5))                   AS price_per,
       CAST(i.TBI_QTY AS decimal(18, 5))                         AS quantity,
       CAST(i.TBI_QTY * c.COR_PRICE_PER AS decimal(18, 2))       AS value,
       LTRIM(RTRIM(i.TBI_INVOICE_NO))                            AS invoice_no,
       CONVERT(varchar(10), i.TBI_INVOICE_DATE, 23)              AS invoice_date,
       CONVERT(varchar(10), c.COR_CUSTOMER_DUE, 23)              AS due_date,
       LTRIM(RTRIM(i.TBI_OUR))                                   AS order_no
FROM TBI_TBL i
LEFT JOIN COR_TBL c       ON i.TBI_PART_ONLY = c.COR_PART_ONLY AND i.TBI_PART_REV = c.COR_PART_REV
                         AND c.COR_OUR_NUMBER = i.TBI_OUR AND c.COR_SUB = i.TBI_SUB
LEFT JOIN SL_ACCOUNTS a   ON a.CUCODE = i.TBI_CUS COLLATE LATIN1_GENERAL_BIN
OUTER APPLY (SELECT TOP 1 PMA_DESC_1 FROM PMA_TBL WHERE PMA_PART_ONLY = i.TBI_PART_ONLY) p
WHERE i.TBI_INVOICE_DATE >= '2026-09-01'
  AND (LTRIM(RTRIM(i.TBI_PART_ONLY)) LIKE '10932%' OR LTRIM(RTRIM(i.TBI_PART_ONLY)) LIKE 'LRS01%'
       OR LTRIM(RTRIM(i.TBI_PART_ONLY)) LIKE 'WMM01-GOAL%'
       OR p.PMA_DESC_1 LIKE '%GOALPOST%' OR p.PMA_DESC_1 LIKE '%GOAL POST%' OR p.PMA_DESC_1 LIKE '%GATEPOST%'
       OR p.PMA_DESC_1 LIKE '%BRANDED BAY%')
ORDER BY i.TBI_INVOICE_DATE, customer_code, part_code;

SELECT 'OPEN' AS grid,
       CASE WHEN LTRIM(RTRIM(c.COR_PART_ONLY)) = '10932-00-GA1 HEI' THEN 'off the list: sold to Morrisons'
            WHEN LTRIM(RTRIM(c.COR_PART_ONLY)) IN (
                 '10932-00-GA1 HAR', '10932-00-GA1 M&M', '10932-00-GA HVL', '10932-00-GA1 KEN', '10932-00-GA1 B/B',
                 '10932-00-GA1 BEL', '10932-00-GA1 CAD', '10932-00-GA1 TOB', '10932-00-GA1 BRU', '10932-00-GA1 NES',
                 '10932-00-GA1 ROW', '10932-00-GA1 GOU', '10932-00-GA1 VOL', '10932-00-GA1 SH', '10932-00-GA1 TET',
                 '10932-00-GA1 QW', '10932-00-GA1 COM', 'LRS01- RIBENA', 'LRS01- LUCOZADE', 'WMM01-GOALPOST')
            THEN 'on list' ELSE 'not on list' END                AS in_list,
       LTRIM(RTRIM(c.COR_CUSTOMER_CODE))                         AS customer_code,
       LTRIM(RTRIM(ISNULL(a.CUNAME, '')))                        AS customer_name,
       LTRIM(RTRIM(c.COR_PART_ONLY))                             AS part_code,
       LTRIM(RTRIM(ISNULL(p.PMA_DESC_1, '')))                    AS description,
       LTRIM(RTRIM(c.COR_OUR_NUMBER))                            AS order_no,
       c.COR_LINE_NUM                                            AS line_no,
       ISNULL(c.COR_ORDER_STATUS, '')                            AS status,
       CONVERT(varchar(10), c.COR_ORDER_DATE, 23)                AS order_date,
       CONVERT(varchar(10), c.COR_CUSTOMER_DUE, 23)              AS due_date,
       CAST(c.COR_QTY_ORDERED AS decimal(18, 3))                 AS ordered,
       CAST(c.COR_QTY_DELIVERED AS decimal(18, 3))               AS delivered,
       CAST(c.COR_QTY_INVOICED AS decimal(18, 3))                AS invoiced,
       CAST(c.COR_PRICE_PER AS decimal(18, 5))                   AS price_per,
       CAST((c.COR_QTY_DELIVERED - c.COR_QTY_INVOICED) * c.COR_PRICE_PER AS decimal(18, 2)) AS delivered_not_invoiced,
       CAST((c.COR_QTY_ORDERED - c.COR_QTY_DELIVERED) * c.COR_PRICE_PER AS decimal(18, 2))  AS still_to_deliver
FROM COR_TBL c
LEFT JOIN SL_ACCOUNTS a   ON a.CUCODE COLLATE Latin1_General_BIN = c.COR_CUSTOMER_CODE COLLATE Latin1_General_BIN
OUTER APPLY (SELECT TOP 1 PMA_DESC_1 FROM PMA_TBL
             WHERE PMA_PART_ONLY COLLATE Latin1_General_BIN = c.COR_PART_ONLY COLLATE Latin1_General_BIN) p
WHERE ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND c.COR_QTY_ORDERED > c.COR_QTY_INVOICED
  AND (LTRIM(RTRIM(c.COR_PART_ONLY)) LIKE '10932%' OR LTRIM(RTRIM(c.COR_PART_ONLY)) LIKE 'LRS01%'
       OR LTRIM(RTRIM(c.COR_PART_ONLY)) LIKE 'WMM01-GOAL%'
       OR p.PMA_DESC_1 LIKE '%GOALPOST%' OR p.PMA_DESC_1 LIKE '%GOAL POST%' OR p.PMA_DESC_1 LIKE '%GATEPOST%'
       OR p.PMA_DESC_1 LIKE '%BRANDED BAY%')
ORDER BY c.COR_CUSTOMER_DUE, customer_code, part_code;

SELECT 'VARIANTS' AS grid,
       LTRIM(RTRIM(i.TBI_PART_ONLY))                             AS part_code,
       MAX(LTRIM(RTRIM(ISNULL(p.PMA_DESC_1, ''))))               AS description,
       COUNT(*)                                                  AS lines,
       CAST(SUM(i.TBI_QTY) AS decimal(18, 3))                    AS quantity,
       CAST(SUM(i.TBI_QTY * c.COR_PRICE_PER) AS decimal(18, 2))  AS value,
       CONVERT(varchar(10), MIN(i.TBI_INVOICE_DATE), 23)         AS first_invoice,
       CONVERT(varchar(10), MAX(i.TBI_INVOICE_DATE), 23)         AS last_invoice
FROM TBI_TBL i
LEFT JOIN COR_TBL c       ON i.TBI_PART_ONLY = c.COR_PART_ONLY AND i.TBI_PART_REV = c.COR_PART_REV
                         AND c.COR_OUR_NUMBER = i.TBI_OUR AND c.COR_SUB = i.TBI_SUB
OUTER APPLY (SELECT TOP 1 PMA_DESC_1 FROM PMA_TBL WHERE PMA_PART_ONLY = i.TBI_PART_ONLY) p
WHERE i.TBI_INVOICE_DATE >= '2025-11-01'
  AND (LTRIM(RTRIM(i.TBI_PART_ONLY)) LIKE '10932%' OR LTRIM(RTRIM(i.TBI_PART_ONLY)) LIKE 'LRS01%'
       OR LTRIM(RTRIM(i.TBI_PART_ONLY)) LIKE 'WMM01-GOAL%'
       OR p.PMA_DESC_1 LIKE '%GOALPOST%' OR p.PMA_DESC_1 LIKE '%GOAL POST%' OR p.PMA_DESC_1 LIKE '%GATEPOST%'
       OR p.PMA_DESC_1 LIKE '%BRANDED BAY%')
  AND LTRIM(RTRIM(i.TBI_PART_ONLY)) NOT IN (
       '10932-00-GA1 HAR', '10932-00-GA1 M&M', '10932-00-GA HVL', '10932-00-GA1 KEN', '10932-00-GA1 B/B',
       '10932-00-GA1 BEL', '10932-00-GA1 CAD', '10932-00-GA1 TOB', '10932-00-GA1 BRU', '10932-00-GA1 NES',
       '10932-00-GA1 ROW', '10932-00-GA1 GOU', '10932-00-GA1 VOL', '10932-00-GA1 SH', '10932-00-GA1 TET',
       '10932-00-GA1 QW', '10932-00-GA1 COM', 'LRS01- RIBENA', 'LRS01- LUCOZADE', 'WMM01-GOALPOST', '10932-00-GA1 HEI')
GROUP BY LTRIM(RTRIM(i.TBI_PART_ONLY))
ORDER BY value DESC;

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS as_at;
