-- access_part_invoiced_check.sql  -  READ ONLY, changes nothing. Takes seconds.
--
-- The CFO's question (4 Dec): "how will it migrate over part invoiced stuff?" The migration loads open order lines
-- as ordered LESS DELIVERED (sales) and ordered LESS RECEIVED AND REJECTED (purchases) - vw_SOH_V2 / vw_POH_V2 - and
-- the ledgers as the open invoices. A line whose deliveries and invoices don't match falls between the two, so this
-- lists every such line, as at the moment it runs, with its value:
--
--   SO_DNI        delivered more than invoiced: goods gone, no invoice yet. The SO load carries only what's left to
--                 deliver, so Sage X3 has NO delivery to invoice this from. Invoice it in Access before the cut-off,
--                 or invoice it by hand in Sage X3 (Finance's list).
--   SO_AHEAD      invoiced more than delivered, line still open (stage / advance invoices). The invoice is in the
--                 ledger if unpaid; the open line migrates with its undelivered quantity, so Sage X3 would invoice
--                 that quantity AGAIN on delivery unless the line is marked.
--   PO_RNI        received more than invoiced by the supplier (GRNI): the supplier's invoice arrives after go-live
--                 with no receipt in Sage X3 to match - post it against Finance's accrual.
--   PO_AHEAD      supplier invoiced more than received, line still open (deposits / pro-formas): the invoice is in
--                 the purchase ledger if unpaid; the open line migrates, so its receipt in Sage X3 must not be
--                 invoiced twice.
--
-- Columns are the ones vw_SOH_V2 / vw_POH_V2 already use, plus COR_QTY_INVOICED / POR_QTY_INVOICED (read by the
-- Daily Sales and Commercial Invoice scripts). Values are quantity x unit price in the order's currency, the same
-- price rule as the load. Results To File (Ctrl+Shift+F), tab delimited; the CHECK grid gives the totals.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

IF OBJECT_ID('tempdb..#so') IS NOT NULL DROP TABLE #so;
IF OBJECT_ID('tempdb..#po') IS NOT NULL DROP TABLE #po;

SELECT LTRIM(RTRIM(c.COR_OUR_NUMBER)) AS order_no, c.COR_LINE_NUM AS line_no,
       LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) AS access_account, ISNULL(xc.SAGE_CODE, '') AS sage_code,
       LTRIM(RTRIM(ISNULL(c.COR_PART_ONLY, ''))) AS part, CONVERT(varchar(8), c.COR_ORDER_DATE, 112) AS order_date,
       ISNULL(c.COR_ORDER_STATUS, '') AS status,
       CASE WHEN LTRIM(RTRIM(ISNULL(c.COR_CURRENCY, ''))) IN ('EUR', 'USD') THEN LTRIM(RTRIM(c.COR_CURRENCY)) ELSE 'GBP' END
           AS currency,
       CAST(ISNULL(c.COR_QTY_ORDERED, 0) AS decimal(18, 5)) AS ordered,
       CAST(ISNULL(c.COR_QTY_DELIVERED, 0) AS decimal(18, 5)) AS delivered,
       CAST(ISNULL(c.COR_QTY_INVOICED, 0) AS decimal(18, 5)) AS invoiced,
       CAST(COALESCE(
            CASE WHEN ISNULL(c.COR_DISC_PRICE, 0) <> 0
                 THEN c.COR_DISC_PRICE / NULLIF(CAST(c.COR_DISC_PRICE_PER AS decimal(18, 6)), 0) END,
            CASE WHEN ISNULL(c.COR_ORIG_PRICE, 0) <> 0
                 THEN c.COR_ORIG_PRICE / NULLIF(CAST(c.COR_ORIG_PRICE_PER AS decimal(18, 6)), 0) END,
            0) AS decimal(18, 5)) AS unit_price
INTO #so
FROM dbo.ASC_COR_TBL c
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT
WHERE ISNULL(c.COR_QTY_DELIVERED, 0) <> ISNULL(c.COR_QTY_INVOICED, 0);

SELECT LTRIM(RTRIM(p.POR_NUMBER)) AS order_no, p.POR_LINE_NO AS line_no,
       LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, ''))) AS access_account, ISNULL(xs.SAGE_CODE, '') AS sage_code,
       LTRIM(RTRIM(ISNULL(p.POR_PART_ONLY, ''))) AS part, CONVERT(varchar(8), p.POR_ORDER_DATE, 112) AS order_date,
       CASE WHEN LTRIM(RTRIM(ISNULL(p.POR_CURR_CODE, ''))) IN ('EUR', 'USD') THEN LTRIM(RTRIM(p.POR_CURR_CODE)) ELSE 'GBP' END
           AS currency,
       CAST(ISNULL(p.POR_QTY_ORDERED, 0) AS decimal(18, 5)) AS ordered,
       CAST(ISNULL(p.POR_QTY_DELIVERED, 0) AS decimal(18, 5)) AS received,
       CAST(ISNULL(p.POR_QTY_REJECTED, 0) AS decimal(18, 5)) AS rejected,
       CAST(ISNULL(p.POR_QTY_INVOICED, 0) AS decimal(18, 5)) AS invoiced,
       CAST(CASE WHEN LTRIM(RTRIM(ISNULL(p.POR_CURR_CODE, ''))) IN ('EUR', 'USD') AND ISNULL(p.POR_FORN_PRICE, 0) <> 0
                 THEN p.POR_FORN_PRICE
                 ELSE ISNULL(p.POR_UOP_PRICE, 0) / NULLIF(CAST(NULLIF(p.POR_UOP_PRICE_PER, 0) AS decimal(18, 6)), 0)
            END AS decimal(18, 5)) AS unit_price
INTO #po
FROM dbo.ASC_POR_TBL p
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT
WHERE ISNULL(p.POR_QTY_DELIVERED, 0) <> ISNULL(p.POR_QTY_INVOICED, 0);

-- the totals: lines and value by case and currency, and how old the oldest line is
SELECT 'CHECK' AS grid, 'as at' AS [check], '' AS currency, CONVERT(varchar(19), GETDATE(), 120) AS lines, '' AS value,
       '' AS oldest_order
UNION ALL
SELECT 'CHECK', 'SO_DNI delivered not invoiced', currency, CAST(COUNT(*) AS varchar(20)),
       CAST(CAST(SUM((delivered - invoiced) * unit_price) AS decimal(18, 2)) AS varchar(30)), MIN(order_date)
FROM #so WHERE delivered > invoiced GROUP BY currency
UNION ALL
SELECT 'CHECK', 'SO_AHEAD invoiced ahead of delivery, line open', currency, CAST(COUNT(*) AS varchar(20)),
       CAST(CAST(SUM((invoiced - delivered) * unit_price) AS decimal(18, 2)) AS varchar(30)), MIN(order_date)
FROM #so WHERE invoiced > delivered AND ordered - delivered > 0 AND status IN ('', 'B', 'H') GROUP BY currency
UNION ALL
SELECT 'CHECK', 'PO_RNI received not invoiced', currency, CAST(COUNT(*) AS varchar(20)),
       CAST(CAST(SUM((received - invoiced) * unit_price) AS decimal(18, 2)) AS varchar(30)), MIN(order_date)
FROM #po WHERE received > invoiced GROUP BY currency
UNION ALL
SELECT 'CHECK', 'PO_AHEAD invoiced ahead of receipt, line open', currency, CAST(COUNT(*) AS varchar(20)),
       CAST(CAST(SUM((invoiced - received) * unit_price) AS decimal(18, 2)) AS varchar(30)), MIN(order_date)
FROM #po WHERE invoiced > received AND ordered - received - rejected > 0 GROUP BY currency;

-- every line, newest order first
SELECT 'SO_DNI' AS grid, order_no, line_no, access_account, sage_code, part, order_date, status, currency, ordered,
       delivered, invoiced, delivered - invoiced AS qty_not_invoiced, unit_price,
       CAST((delivered - invoiced) * unit_price AS decimal(18, 2)) AS value_not_invoiced
FROM #so WHERE delivered > invoiced ORDER BY order_date DESC, order_no, line_no;

SELECT 'SO_AHEAD' AS grid, order_no, line_no, access_account, sage_code, part, order_date, status, currency, ordered,
       delivered, invoiced, invoiced - delivered AS qty_invoiced_ahead, ordered - delivered AS qty_migrating_open,
       unit_price, CAST((invoiced - delivered) * unit_price AS decimal(18, 2)) AS value_invoiced_ahead
FROM #so WHERE invoiced > delivered AND ordered - delivered > 0 AND status IN ('', 'B', 'H')
ORDER BY order_date DESC, order_no, line_no;

SELECT 'PO_RNI' AS grid, order_no, line_no, access_account, sage_code, part, order_date, currency, ordered, received,
       rejected, invoiced, received - invoiced AS qty_not_invoiced, unit_price,
       CAST((received - invoiced) * unit_price AS decimal(18, 2)) AS value_not_invoiced
FROM #po WHERE received > invoiced ORDER BY order_date DESC, order_no, line_no;

SELECT 'PO_AHEAD' AS grid, order_no, line_no, access_account, sage_code, part, order_date, currency, ordered, received,
       rejected, invoiced, invoiced - received AS qty_invoiced_ahead, ordered - received - rejected AS qty_migrating_open,
       unit_price, CAST((invoiced - received) * unit_price AS decimal(18, 2)) AS value_invoiced_ahead
FROM #po WHERE invoiced > received AND ordered - received - rejected > 0 ORDER BY order_date DESC, order_no, line_no;

DROP TABLE #so;
DROP TABLE #po;
