-- access_lot_labour.sql - READ-ONLY. Access's own labour per stock lot, from its views (18 Dec, SCRUM-414).
--
-- access_labour_rate_discovery.sql (10:10) found the views behind the month-end stock report's "Labour Value":
-- dbo.UDEF_LOT_LABOUR_COST_SUMMARY / _DETAIL - per lot, every operation through the BOM levels (Bom_Lvl):
-- set-up time + run time x lot quantity, at the work station's cost per hour (WS_Cost_Per_Hr).
-- Check: JRL01-WALLBAY (lot of 1) - its 4 operations' set-up in full + run at those rates come to ~£122, the report £121.08.
-- This prints the two views' definitions (so the formula and the rate table are on record) and the labour per part
-- for every lot in stock, and the work-station rates (WCS rows). scripts/add_labour_and_manufacturing.py --access-labour reads the LAB rows:
--   LAB | part | quantity in stock | set-up cost | labour total (set-up + run) | 0 | run cost
--
-- SSMS on SDILive: Query -> Results To -> Results To File, Ctrl+A then F5, save as access_lot_labour.txt.
-- The summary view explodes every lot's BOM; if it runs over 3 minutes, stop it and tell Claude.
USE SDILive;   -- 18 Dec 10:24: run from another database it fails with 'Invalid object name'
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

-- 1. the views' definitions, 200 characters a row (Results To File cuts long text)
;WITH v AS (
    SELECT name, REPLACE(REPLACE(REPLACE(OBJECT_DEFINITION(object_id), CHAR(13), ' '), CHAR(10), ' '), CHAR(9), ' ') AS d
    FROM sys.objects
    WHERE name IN ('UDEF_LOT_LABOUR_COST_SUMMARY', 'UDEF_LOT_LABOUR_COST_DETAIL')
), n AS (
    SELECT TOP (400) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS i FROM sys.all_objects
)
SELECT 'DEF' AS grid, v.name, n.i, SUBSTRING(v.d, (n.i - 1) * 200 + 1, 200) AS text_part
FROM v JOIN n ON (n.i - 1) * 200 < LEN(v.d)
ORDER BY v.name, n.i;

-- 2. labour per part over its lots in stock
IF OBJECT_ID('tempdb..#s') IS NOT NULL DROP TABLE #s;
SELECT LTRIM(RTRIM([Part code])) AS part, [Lot physical] AS qty,
       ISNULL(Total_Setup_Cost, 0) AS setup_cost, ISNULL(Total_Run_Time_Cost, 0) AS run_cost,
       ISNULL(Total_Labour_Cost, 0) AS labour
INTO #s
FROM dbo.UDEF_LOT_LABOUR_COST_SUMMARY
WHERE [Lot physical] > 0;

SELECT 'LAB' AS grid, part,
       CAST(SUM(qty) AS decimal(18, 4))        AS qty,
       CAST(SUM(setup_cost) AS decimal(18, 2)) AS setup_cost,
       CAST(SUM(labour) AS decimal(18, 2))     AS labour,
       0                                       AS overhead,
       CAST(SUM(run_cost) AS decimal(18, 2))   AS run_cost
FROM #s
GROUP BY part
HAVING SUM(labour) <> 0
ORDER BY part;

SELECT 'CHECK' AS grid, 'totals' AS [check],
       CONCAT('lots ', COUNT(*), ' | parts ', COUNT(DISTINCT part),
              ' | set-up ', CAST(SUM(setup_cost) AS decimal(18, 2)),
              ' | run ', CAST(SUM(run_cost) AS decimal(18, 2)),
              ' | labour ', CAST(SUM(labour) AS decimal(18, 2))) AS value
FROM #s;

-- 3. Access's work-station rates (the views' WCS_COST), for Sage X3's work centres
SELECT 'WCS' AS grid, LTRIM(RTRIM(WCS_WC)) AS work_centre, LTRIM(RTRIM(WCS_WS)) AS work_station, WCS_COST AS cost_per_hour
FROM dbo.ASC_WCS_TBL ORDER BY 2, 3;

SELECT 'CHECK' AS grid, 'done' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;
