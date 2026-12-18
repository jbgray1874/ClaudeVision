-- standard_material_cost.sql - READ-ONLY. Every Access part's "Standard material/purchase cost" (18 Dec).
--
-- James Ryan (director, 16-18 Dec, mandated): this field - Stock - Item Maintenance, page 2, the first cost box -
-- is the cost for ALL stock: finished goods, WIP, materials, the lot. ASC_PMA_TBL.PMA_COST_MAT, held per
-- PMA_COST_MAT_PER units (so per unit = PMA_COST_MAT / PMA_COST_MAT_PER when that is above 1).
-- scripts/apply_standard_material_cost.py reads the output (Results To File, tab) and maps each part to its Sage X3
-- code exactly as the build does.
--
-- SSMS on SDILive: Query -> Results To -> Results To File, Ctrl+A then F5, save as standard_material_cost.txt.
SET NOCOUNT ON;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

SELECT 'COST' AS grid,
       CAST(LTRIM(RTRIM(PMA_PART_ONLY)) AS nvarchar(60))      AS code,
       MAX(CAST(ISNULL(PMA_COST_MAT, 0) AS decimal(18, 5)))    AS cost_mat,
       MAX(ISNULL(PMA_COST_MAT_PER, 0))                        AS cost_mat_per
FROM   dbo.ASC_PMA_TBL
WHERE  LTRIM(RTRIM(ISNULL(PMA_PART_ONLY, ''))) <> ''
GROUP BY LTRIM(RTRIM(PMA_PART_ONLY))
ORDER BY 2;

SELECT 'CHECK' AS grid, 'done' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;
