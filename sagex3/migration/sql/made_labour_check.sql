-- made_labour_check.sql - READ ONLY, changes nothing. Takes seconds.
-- Does Access hold any labour in the part master for the parts we have in stock?
-- 16 Dec (SCRUM-414): our standard cost file (YITC) sends PMA_COST_MAT ("Standard material/purchase cost").
-- part_cost_fields.sql showed the labour columns (Rolled up labour cost, This labour cost, works cost) at 0 for
-- three parts. This checks every part with stock, so "Access's standard holds no labour" is proven or corrected.
-- Run in SSMS on SDILive, Results to Grid, Ctrl+A then F5. Copy the grids back.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

-- per part with stock: stock, lot value, and the part master's costs per unit (a cost held "per N" is divided by N)
IF OBJECT_ID('tempdb..#p') IS NOT NULL DROP TABLE #p;
SELECT LTRIM(RTRIM(l.LOT_PART_ONLY)) AS part,
       SUM(l.LOT_PHYSICAL) AS qty,
       SUM(l.LOT_PHYSICAL * (ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0) + ISNULL(l.LOT_OHD_COST_EA, 0)
           + ISNULL(l.LOT_OTHER_COST_EA, 0))) AS lot_value,
       SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_LAB_COST_EACH, 0)) AS lot_labour
INTO #p
FROM dbo.ASC_LOT_TBL l
WHERE l.LOT_PHYSICAL > 0
GROUP BY LTRIM(RTRIM(l.LOT_PART_ONLY));

IF OBJECT_ID('tempdb..#c') IS NOT NULL DROP TABLE #c;
SELECT p.part, p.qty, p.lot_value, p.lot_labour,
       ISNULL(m.PMA_COST_MAT, 0) / ISNULL(NULLIF(m.PMA_COST_MAT_PER, 0), 1) AS std_material,
       ISNULL(m.PMA_AV_LABOUR, 0) / ISNULL(NULLIF(m.PMA_AV_LABOUR_PER, 0), 1) AS rolled_up_labour,
       ISNULL(m.PMA_AV_THIS_LABOUR, 0) / ISNULL(NULLIF(m.PMA_AV_THIS_LAB_PER, 0), 1) AS this_labour,
       ISNULL(m.PMA_WORKS_COST, 0) AS works_cost,
       ISNULL(m.PMA_COST, 0) AS pma_cost,
       CASE WHEN m.PMA_PART_ONLY IS NULL THEN 1 ELSE 0 END AS no_part_master
INTO #c
FROM #p p
LEFT JOIN dbo.ASC_PMA_TBL m ON LTRIM(RTRIM(m.PMA_PART_ONLY)) = p.part;

-- 1. the answer in one row
SELECT 'SUMMARY' AS grid,
       COUNT(*) AS parts_with_stock,
       SUM(no_part_master) AS not_in_part_master,
       SUM(CASE WHEN rolled_up_labour <> 0 OR this_labour <> 0 OR works_cost <> 0 THEN 1 ELSE 0 END) AS parts_with_labour_or_works_cost,
       CAST(SUM(qty * rolled_up_labour) AS decimal(18, 2)) AS stock_x_rolled_up_labour,
       CAST(SUM(qty * this_labour) AS decimal(18, 2)) AS stock_x_this_labour,
       CAST(SUM(qty * works_cost) AS decimal(18, 2)) AS stock_x_works_cost,
       CAST(SUM(qty * std_material) AS decimal(18, 2)) AS stock_x_std_material,
       CAST(SUM(lot_value) AS decimal(18, 2)) AS lot_value,
       CAST(SUM(lot_labour) AS decimal(18, 2)) AS lot_labour
FROM #c;

-- 2. every part with stock that holds any labour or works cost in the part master
SELECT 'LABOUR' AS grid, part, CAST(qty AS decimal(18, 3)) AS qty,
       CAST(std_material AS decimal(18, 5)) AS std_material, CAST(rolled_up_labour AS decimal(18, 5)) AS rolled_up_labour,
       CAST(this_labour AS decimal(18, 5)) AS this_labour, CAST(works_cost AS decimal(18, 5)) AS works_cost,
       CAST(pma_cost AS decimal(18, 5)) AS pma_cost, CAST(lot_value AS decimal(18, 2)) AS lot_value,
       CAST(lot_labour AS decimal(18, 2)) AS lot_labour
FROM #c
WHERE rolled_up_labour <> 0 OR this_labour <> 0 OR works_cost <> 0
ORDER BY qty * (rolled_up_labour + this_labour) DESC;

SELECT 'CHECK' AS grid, 'finished' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;
