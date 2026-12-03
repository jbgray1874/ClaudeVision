-- access_stock_valuation.sql  -  READ ONLY, changes nothing. Takes seconds to a minute.
--
-- Access stock valuation (by warehouse, with the cost split, and every lot), as at the moment it runs.
-- One of three (access_aged_debtors / access_aged_creditors / access_stock_valuation); access_finance_reports.sql
-- runs all three at once. Results To File (Ctrl+Shift+F), tab delimited, then
--   python scripts/access_finance_reports.py <output file(s)> --out <folder>
-- makes the workbook(s) in Access's layout.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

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
