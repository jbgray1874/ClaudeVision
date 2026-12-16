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
-- Column names are the ones rebate_rolling.sql and the migration extracts already use. Nothing is written.
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

DECLARE @list TABLE (part varchar(40) COLLATE Latin1_General_BIN PRIMARY KEY, note varchar(40));   -- 16 Dec: one collation throughout (Access's tables mix BIN and CI_AS)
INSERT @list VALUES ('10932-00-GA1 HAR', ''), ('10932-00-GA1 M&M', ''), ('10932-00-GA HVL', ''), ('10932-00-GA1 KEN', ''),
    ('10932-00-GA1 B/B', ''), ('10932-00-GA1 BEL', ''), ('10932-00-GA1 CAD', ''), ('10932-00-GA1 TOB', ''),
    ('10932-00-GA1 BRU', ''), ('10932-00-GA1 NES', ''), ('10932-00-GA1 ROW', ''), ('10932-00-GA1 GOU', ''),
    ('10932-00-GA1 VOL', ''), ('10932-00-GA1 SH', ''), ('10932-00-GA1 TET', ''), ('10932-00-GA1 QW', ''),
    ('10932-00-GA1 COM', ''), ('LRS01- RIBENA', ''), ('LRS01- LUCOZADE', ''), ('WMM01-GOALPOST', ''),
    ('10932-00-GA1 HEI', 'off the list: sold to Morrisons');

-- the parts to look at: anything that looks like a goalpost or branded bay
SELECT DISTINCT LTRIM(RTRIM(p.PMA_PART_ONLY)) COLLATE Latin1_General_BIN AS part, LTRIM(RTRIM(ISNULL(p.PMA_DESC_1, ''))) AS description
INTO #parts
FROM PMA_TBL p
WHERE LTRIM(RTRIM(p.PMA_PART_ONLY)) LIKE '10932%' OR LTRIM(RTRIM(p.PMA_PART_ONLY)) LIKE 'LRS01%'
   OR LTRIM(RTRIM(p.PMA_PART_ONLY)) LIKE 'WMM01-GOAL%'
   OR p.PMA_DESC_1 LIKE '%GOALPOST%' OR p.PMA_DESC_1 LIKE '%GOAL POST%' OR p.PMA_DESC_1 LIKE '%GATEPOST%'
   OR p.PMA_DESC_1 LIKE '%BRANDED BAY%';

SELECT 'INVOICED' AS grid,
       CASE WHEN l.part IS NULL THEN 'not on list' WHEN l.note <> '' THEN l.note ELSE 'on list' END AS in_list,
       LTRIM(RTRIM(i.TBI_CUS)) AS customer_code, LTRIM(RTRIM(ISNULL(a.CUNAME, ''))) AS customer_name,
       LTRIM(RTRIM(i.TBI_PART_ONLY)) AS part_code, MAX(pp.description) AS description,
       CAST(c.COR_PRICE_PER AS decimal(18, 5)) AS price_per, CAST(i.TBI_QTY AS decimal(18, 5)) AS quantity,
       CAST(i.TBI_QTY * c.COR_PRICE_PER AS decimal(18, 2)) AS value,
       LTRIM(RTRIM(i.TBI_INVOICE_NO)) AS invoice_no, CONVERT(varchar(10), i.TBI_INVOICE_DATE, 23) AS invoice_date,
       CONVERT(varchar(10), c.COR_CUSTOMER_DUE, 23) AS due_date, LTRIM(RTRIM(i.TBI_OUR)) AS order_no
FROM TBI_TBL i
JOIN #parts pp            ON pp.part = LTRIM(RTRIM(i.TBI_PART_ONLY)) COLLATE Latin1_General_BIN
LEFT JOIN COR_TBL c       ON i.TBI_PART_ONLY = c.COR_PART_ONLY AND i.TBI_PART_REV = c.COR_PART_REV
                         AND c.COR_OUR_NUMBER = i.TBI_OUR AND c.COR_SUB = i.TBI_SUB
LEFT JOIN SL_ACCOUNTS a   ON a.CUCODE = i.TBI_CUS COLLATE LATIN1_GENERAL_BIN
LEFT JOIN @list l         ON l.part = LTRIM(RTRIM(i.TBI_PART_ONLY)) COLLATE Latin1_General_BIN
WHERE i.TBI_INVOICE_DATE >= '2026-09-01'
GROUP BY l.part, l.note, i.TBI_CUS, a.CUNAME, i.TBI_PART_ONLY, c.COR_PRICE_PER, i.TBI_QTY, i.TBI_INVOICE_NO,
         i.TBI_INVOICE_DATE, c.COR_CUSTOMER_DUE, i.TBI_OUR
ORDER BY i.TBI_INVOICE_DATE, customer_code, part_code;

SELECT 'OPEN' AS grid,
       CASE WHEN l.part IS NULL THEN 'not on list' WHEN l.note <> '' THEN l.note ELSE 'on list' END AS in_list,
       LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) AS customer_code, LTRIM(RTRIM(ISNULL(a.CUNAME, ''))) AS customer_name,
       LTRIM(RTRIM(c.COR_PART_ONLY)) AS part_code, pp.description,
       LTRIM(RTRIM(c.COR_OUR_NUMBER)) AS order_no, c.COR_LINE_NUM AS line_no, ISNULL(c.COR_ORDER_STATUS, '') AS status,
       CONVERT(varchar(10), c.COR_ORDER_DATE, 23) AS order_date, CONVERT(varchar(10), c.COR_CUSTOMER_DUE, 23) AS due_date,
       CAST(c.COR_QTY_ORDERED AS decimal(18, 3)) AS ordered, CAST(c.COR_QTY_DELIVERED AS decimal(18, 3)) AS delivered,
       CAST(c.COR_QTY_INVOICED AS decimal(18, 3)) AS invoiced, CAST(c.COR_PRICE_PER AS decimal(18, 5)) AS price_per,
       CAST((c.COR_QTY_DELIVERED - c.COR_QTY_INVOICED) * c.COR_PRICE_PER AS decimal(18, 2)) AS delivered_not_invoiced,
       CAST((c.COR_QTY_ORDERED - c.COR_QTY_DELIVERED) * c.COR_PRICE_PER AS decimal(18, 2)) AS still_to_deliver
FROM COR_TBL c
JOIN #parts pp            ON pp.part = LTRIM(RTRIM(c.COR_PART_ONLY)) COLLATE Latin1_General_BIN
LEFT JOIN SL_ACCOUNTS a   ON a.CUCODE = c.COR_CUSTOMER_CODE COLLATE LATIN1_GENERAL_BIN
LEFT JOIN @list l         ON l.part = LTRIM(RTRIM(c.COR_PART_ONLY)) COLLATE Latin1_General_BIN
WHERE ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND c.COR_QTY_ORDERED > c.COR_QTY_INVOICED
ORDER BY c.COR_CUSTOMER_DUE, customer_code, part_code;

SELECT 'VARIANTS' AS grid, LTRIM(RTRIM(i.TBI_PART_ONLY)) AS part_code, MAX(pp.description) AS description,
       COUNT(*) AS lines, CAST(SUM(i.TBI_QTY) AS decimal(18, 3)) AS quantity,
       CAST(SUM(i.TBI_QTY * c.COR_PRICE_PER) AS decimal(18, 2)) AS value,
       CONVERT(varchar(10), MIN(i.TBI_INVOICE_DATE), 23) AS first_invoice, CONVERT(varchar(10), MAX(i.TBI_INVOICE_DATE), 23) AS last_invoice
FROM TBI_TBL i
JOIN #parts pp            ON pp.part = LTRIM(RTRIM(i.TBI_PART_ONLY)) COLLATE Latin1_General_BIN
LEFT JOIN COR_TBL c       ON i.TBI_PART_ONLY = c.COR_PART_ONLY AND i.TBI_PART_REV = c.COR_PART_REV
                         AND c.COR_OUR_NUMBER = i.TBI_OUR AND c.COR_SUB = i.TBI_SUB
WHERE i.TBI_INVOICE_DATE >= '2025-11-01'
  AND LTRIM(RTRIM(i.TBI_PART_ONLY)) COLLATE Latin1_General_BIN NOT IN (SELECT part FROM @list)
GROUP BY LTRIM(RTRIM(i.TBI_PART_ONLY))
ORDER BY value DESC;

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS as_at, (SELECT COUNT(*) FROM #parts) AS parts_looked_at;
DROP TABLE #parts;
