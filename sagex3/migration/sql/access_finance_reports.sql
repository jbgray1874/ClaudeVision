-- access_finance_reports.sql  -  READ ONLY, changes nothing. Takes a minute or so.
--
-- Finance's three Access reports, on their own (3 Dec: "the 3 reports that we can run that Claire can run also"):
--   CHECK    the "as at" moment
--   AGEDDR   aged debtors with transactions: every open customer item, every account, with its Sage code
--   AGEDCR   aged creditors with transactions: the same for suppliers
--   STOCKVAL stock valuation by warehouse (material / labour / overhead / other / full cost)
--   LOTS     every lot with stock, straight from the lot table, for the Lots tab
-- Run it at the same moment Finance runs Access's aged debtors, aged creditors (with transactions) and stock
-- valuation. Results To File (Ctrl+Shift+F), tab delimited: access_finance_reports.txt. Then
--   python scripts/access_finance_reports.py access_finance_reports.txt --out <folder>
-- makes the three workbooks (Access's ageing: 0-29 / 30-59 / 60-89 / 90+ days; payments and credits unallocated).
-- The same grids are in rebuild/sql/extract_transactions.sql, so the sign-off extract gives them too.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

SELECT 'AGEDDR' AS grid, LTRIM(RTRIM(ISNULL(t.ST_COPYCUST, ''))) AS access_account, ISNULL(xc.SAGE_CODE, '') AS sage_code,
       ISNULL(n.name, '') AS name, LTRIM(RTRIM(ISNULL(t.ST_TRANTYPE, ''))) AS tran_type,
       LTRIM(RTRIM(ISNULL(t.ST_HEADER_REF, ''))) AS item_reference, CAST(t.ST_PRIMARY AS varchar(20)) AS access_number,
       CONVERT(varchar(8), t.ST_DATE, 112) AS item_date, CONVERT(varchar(8), t.ST_DUEDATE, 112) AS due_date,
       LTRIM(RTRIM(ISNULL(t.ST_CURRENCYCODE, ''))) AS currency, CAST(t.ST_CURR_UNAL AS decimal(18, 2)) AS amount_currency,
       CAST(t.ST_UNALLOCATED AS decimal(18, 2)) AS amount_gbp
FROM dbo.SL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(t.ST_COPYCUST)) COLLATE DATABASE_DEFAULT
OUTER APPLY (SELECT TOP 1 LTRIM(RTRIM(a.CUNAME)) AS name FROM dbo.SL_ACCOUNTS a
             WHERE LTRIM(RTRIM(a.CUCODE)) COLLATE DATABASE_DEFAULT = LTRIM(RTRIM(t.ST_COPYCUST)) COLLATE DATABASE_DEFAULT) n
WHERE t.ST_UNALLOCATED <> 0
ORDER BY access_account, item_date;

SELECT 'AGEDCR' AS grid, LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))) AS access_account, ISNULL(xs.SAGE_CODE, '') AS sage_code,
       ISNULL(n.name, '') AS name, LTRIM(RTRIM(ISNULL(t.PT_TRANTYPE, ''))) AS tran_type,
       LTRIM(RTRIM(ISNULL(t.PT_HEADER_REF, ''))) AS item_reference, CAST(t.PT_PRIMARY AS varchar(20)) AS access_number,
       CONVERT(varchar(8), t.PT_DATE, 112) AS item_date, CONVERT(varchar(8), t.PT_DUEDATE, 112) AS due_date,
       LTRIM(RTRIM(ISNULL(t.PT_CURRENCYCODE, ''))) AS currency, CAST(t.PT_CURR_UNAL AS decimal(18, 2)) AS amount_currency,
       CAST(t.PT_UNALLOCATED AS decimal(18, 2)) AS amount_gbp
FROM dbo.PL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT
OUTER APPLY (SELECT TOP 1 LTRIM(RTRIM(a.SUNAME)) AS name FROM dbo.PL_ACCOUNTS a
             WHERE LTRIM(RTRIM(a.SUCODE)) COLLATE DATABASE_DEFAULT = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT) n
WHERE t.PT_UNALLOCATED <> 0
ORDER BY access_account, item_date;

-- The stock valuation: every lot with stock (as the SMR view), by warehouse, with the cost split. Material alone
-- is what a material-only valuation shows; full = material + labour + overhead + other, what SMR loads.
SELECT 'STOCKVAL' AS grid, LTRIM(RTRIM(ISNULL(l.LOT_WH, ''))) AS warehouse, COUNT(*) AS lots,
       COUNT(DISTINCT l.LOT_PART_ONLY) AS parts, CAST(SUM(l.LOT_PHYSICAL) AS decimal(18, 2)) AS quantity,
       CAST(SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_COST_EACH, 0)) AS decimal(18, 2)) AS material,
       CAST(SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_LAB_COST_EACH, 0)) AS decimal(18, 2)) AS labour,
       CAST(SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_OHD_COST_EA, 0)) AS decimal(18, 2)) AS overhead,
       CAST(SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_OTHER_COST_EA, 0)) AS decimal(18, 2)) AS other,
       CAST(SUM(l.LOT_PHYSICAL * (ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0)
          + ISNULL(l.LOT_OHD_COST_EA, 0) + ISNULL(l.LOT_OTHER_COST_EA, 0))) AS decimal(18, 2)) AS full_cost
FROM dbo.ASC_LOT_TBL l
WHERE l.LOT_PHYSICAL > 0
GROUP BY LTRIM(RTRIM(ISNULL(l.LOT_WH, '')))
ORDER BY warehouse;

-- Every lot with stock, straight from the lot table (as the warehouse totals above), so the two always agree
SELECT 'LOTS' AS grid, LTRIM(RTRIM(l.LOT_PART_ONLY)) AS part, LTRIM(RTRIM(ISNULL(l.LOT_WH, ''))) AS warehouse,
       LTRIM(RTRIM(ISNULL(l.LOT_BIN_ONLY, ''))) AS bin, CAST(l.LOT_NUM AS varchar(20)) AS lot_no,
       CAST(l.LOT_SUB AS varchar(20)) AS lot_sub, CAST(l.LOT_PHYSICAL AS decimal(18, 5)) AS quantity,
       CAST(ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0) + ISNULL(l.LOT_OHD_COST_EA, 0)
          + ISNULL(l.LOT_OTHER_COST_EA, 0) AS decimal(18, 5)) AS unit_cost_full,
       CAST(l.LOT_PHYSICAL * ISNULL(l.LOT_COST_EACH, 0) AS decimal(18, 2)) AS material,
       CAST(l.LOT_PHYSICAL * (ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0) + ISNULL(l.LOT_OHD_COST_EA, 0)
          + ISNULL(l.LOT_OTHER_COST_EA, 0)) AS decimal(18, 2)) AS full_cost,
       LEFT(LTRIM(RTRIM(ISNULL(l.LOT_SUPP_REF, ''))), 20) AS supplier_lot_ref
FROM dbo.ASC_LOT_TBL l
WHERE l.LOT_PHYSICAL > 0
ORDER BY part, warehouse, lot_no;
