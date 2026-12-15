-- access_deliveries_profile.sql  -  READ ONLY, changes nothing.  Run against SDILive, Results to file (or copy the grids).
--
-- 15 Dec (James: "why will this be different when we move to sage?"). It isn't: Access keeps every goods-in booking in
-- ASC_DVY_TBL - PO, part, date, quantity, the supplier's delivery note (DVY_DEL_NOTE) and how much of it is invoiced
-- (DVY_QTY_INVOICED) - just as Sage X3 keeps purchase receipts. Before the invoice screen's Access test switch matches
-- invoices delivery by delivery, this shows what the table holds, so the export takes the right rows:
--   TYPES   the kinds of row (transaction type, status, receipt type, PO type): how many, total quantity, how many carry a
--           delivery note / an invoiced quantity / a negative quantity - last 18 months
--   TIE     for the PO lines of the last 6 months: does the sum of the delivery rows (by PO and part) equal the PO line's
--           POR_QTY_DELIVERED? Counted by transaction type, so the types that make up "delivered" show
--   SAMPLE  30 recent rows with a delivery note, every column the matching would use
--
-- Grids: CHECK, TYPES, TIE, SAMPLE.

SET NOCOUNT ON;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value,
       (SELECT COUNT(*) FROM dbo.ASC_DVY_TBL) AS dvy_rows,
       (SELECT CONVERT(char(8), MIN(DVY_DATE), 112) FROM dbo.ASC_DVY_TBL) AS first_date,
       (SELECT CONVERT(char(8), MAX(DVY_DATE), 112) FROM dbo.ASC_DVY_TBL) AS last_date;

SELECT 'TYPES' AS grid,
       ISNULL(DVY_TRANS_TYPE, '') AS trans_type, ISNULL(DVY_STATUS, '') AS status,
       ISNULL(DVY_RECEIPT_TYPE, '') AS receipt_type, ISNULL(DVY_PO_TYPE, '') AS po_type,
       COUNT(*) AS rows_, CAST(SUM(ISNULL(DVY_QTY, 0)) AS decimal(18, 2)) AS qty,
       SUM(CASE WHEN LTRIM(RTRIM(ISNULL(DVY_DEL_NOTE, ''))) <> '' THEN 1 ELSE 0 END) AS with_del_note,
       SUM(CASE WHEN ISNULL(DVY_QTY_INVOICED, 0) <> 0 THEN 1 ELSE 0 END) AS with_invoiced,
       SUM(CASE WHEN ISNULL(DVY_QTY, 0) < 0 THEN 1 ELSE 0 END) AS negative_qty,
       SUM(CASE WHEN LTRIM(RTRIM(ISNULL(DVY_PO_NUM, ''))) = '' THEN 1 ELSE 0 END) AS no_po
FROM   dbo.ASC_DVY_TBL
WHERE  DVY_DATE >= DATEADD(month, -18, GETDATE())
GROUP BY ISNULL(DVY_TRANS_TYPE, ''), ISNULL(DVY_STATUS, ''), ISNULL(DVY_RECEIPT_TYPE, ''), ISNULL(DVY_PO_TYPE, '')
ORDER BY rows_ DESC;

IF OBJECT_ID('tempdb..#pl') IS NOT NULL DROP TABLE #pl;
SELECT LTRIM(RTRIM(CAST(POR_NUMBER AS varchar(20)))) COLLATE DATABASE_DEFAULT AS po,
       UPPER(LTRIM(RTRIM(POR_PART_ONLY))) COLLATE DATABASE_DEFAULT AS part,
       SUM(ISNULL(POR_QTY_DELIVERED, 0)) AS delivered
INTO   #pl
FROM   dbo.ASC_POR_TBL
WHERE  POR_ORDER_DATE >= DATEADD(month, -6, GETDATE()) AND LTRIM(RTRIM(ISNULL(POR_PART_ONLY, ''))) <> ''
GROUP BY LTRIM(RTRIM(CAST(POR_NUMBER AS varchar(20)))), UPPER(LTRIM(RTRIM(POR_PART_ONLY)));

IF OBJECT_ID('tempdb..#dv') IS NOT NULL DROP TABLE #dv;
SELECT LTRIM(RTRIM(DVY_PO_NUM)) COLLATE DATABASE_DEFAULT AS po,
       UPPER(LTRIM(RTRIM(DVY_PART_ONLY))) COLLATE DATABASE_DEFAULT AS part,
       ISNULL(DVY_TRANS_TYPE, '') AS trans_type,
       SUM(ISNULL(DVY_QTY, 0)) AS qty
INTO   #dv
FROM   dbo.ASC_DVY_TBL
GROUP BY LTRIM(RTRIM(DVY_PO_NUM)), UPPER(LTRIM(RTRIM(DVY_PART_ONLY))), ISNULL(DVY_TRANS_TYPE, '');

SELECT 'TIE' AS grid, 'all types together' AS rows_counted,
       COUNT(*) AS po_part_lines,
       SUM(CASE WHEN ABS(p.delivered - ISNULL(d.qty, 0)) < 0.001 THEN 1 ELSE 0 END) AS equal,
       SUM(CASE WHEN ISNULL(d.qty, 0) = 0 AND p.delivered <> 0 THEN 1 ELSE 0 END) AS no_delivery_rows,
       SUM(CASE WHEN ABS(p.delivered - ISNULL(d.qty, 0)) >= 0.001 AND ISNULL(d.qty, 0) <> 0 THEN 1 ELSE 0 END) AS different
FROM   #pl p
LEFT JOIN (SELECT po, part, SUM(qty) AS qty FROM #dv GROUP BY po, part) d ON d.po = p.po AND d.part = p.part
UNION ALL
SELECT 'TIE', 'type ' + t.trans_type + ' only',
       COUNT(*),
       SUM(CASE WHEN ABS(p.delivered - ISNULL(d.qty, 0)) < 0.001 THEN 1 ELSE 0 END),
       SUM(CASE WHEN ISNULL(d.qty, 0) = 0 AND p.delivered <> 0 THEN 1 ELSE 0 END),
       SUM(CASE WHEN ABS(p.delivered - ISNULL(d.qty, 0)) >= 0.001 AND ISNULL(d.qty, 0) <> 0 THEN 1 ELSE 0 END)
FROM   #pl p
CROSS JOIN (SELECT DISTINCT trans_type FROM #dv) t
LEFT JOIN #dv d ON d.po = p.po AND d.part = p.part AND d.trans_type = t.trans_type
GROUP BY t.trans_type;

SELECT TOP 30 'SAMPLE' AS grid, DVY_UNIQUE, DVY_NO, DVY_RECEIPT_NO, LTRIM(RTRIM(DVY_PO_NUM)) AS po, DVY_ORDER_HEAD, DVY_ORDER_SUB,
       LTRIM(RTRIM(DVY_PART_ONLY)) AS part, CONVERT(char(8), DVY_DATE, 112) AS dvy_date, DVY_TRANS_TYPE, DVY_STATUS,
       DVY_RECEIPT_TYPE, DVY_PO_TYPE, DVY_QTY, DVY_SUP_QTY, DVY_UOO, DVY_UOO_QTY, DVY_QTY_INVOICED, DVY_QTY_OS,
       DVY_VALUE, DVY_VALUE_OS, DVY_INVOICED_OS, DVY_NO_INVOICE_REQ, LTRIM(RTRIM(ISNULL(DVY_DEL_NOTE, ''))) AS del_note,
       LTRIM(RTRIM(ISNULL(DVY_SUP_REF, ''))) AS sup_ref, LTRIM(RTRIM(ISNULL(DVY_SUP, ''))) AS supplier
FROM   dbo.ASC_DVY_TBL
WHERE  LTRIM(RTRIM(ISNULL(DVY_DEL_NOTE, ''))) <> ''
ORDER BY DVY_DATE DESC, DVY_UNIQUE DESC;
