-- made_labour_per_unit.sql - READ-ONLY. Labour and overhead Access booked on the stock lots of every part (18 Dec).
--
-- James Gray (18 Dec): made products (FGML) are standard-costed at James Ryan's field (material) + labour and
-- manufacturing as Access booked it on the stock - the figure that ties to Access's month-end stock report.
-- scripts/add_labour_and_manufacturing.py reads this output (--access-labour) and maps each part to its Sage X3 code
-- exactly as the build does: per unit = (labour + overhead) / quantity, over all the part's lots in stock.
-- Made products with no stock fall back to route time x the 2027 estimating rates.
--
-- RESULT 18 Dec 10:05: the lots carry only £15,647.62 of labour in all (overhead and other 0), against £738,715.32 of
-- "Labour Value" on the month-end stock report - so the report CALCULATES labour; it is not booked on the lots. Do not
-- feed this output to add_labour_and_manufacturing.py; see sql/access_labour_rate_discovery.sql for the report's source.
--
-- SSMS on SDILive: Query -> Results To -> Results To File, Ctrl+A then F5, save as made_labour_per_unit.txt.
SET NOCOUNT ON;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

SELECT 'LAB' AS grid,
       CAST(LTRIM(RTRIM(LOT_PART_ONLY)) AS nvarchar(60))                                   AS code,
       CAST(SUM(LOT_PHYSICAL) AS decimal(18, 4))                                          AS qty,
       CAST(SUM(LOT_PHYSICAL * ISNULL(LOT_COST_EACH, 0)) AS decimal(18, 2))               AS material,
       CAST(SUM(LOT_PHYSICAL * ISNULL(LOT_LAB_COST_EACH, 0)) AS decimal(18, 2))           AS labour,
       CAST(SUM(LOT_PHYSICAL * ISNULL(LOT_OHD_COST_EA, 0)) AS decimal(18, 2))             AS overhead,
       CAST(SUM(LOT_PHYSICAL * ISNULL(LOT_OTHER_COST_EA, 0)) AS decimal(18, 2))           AS other
FROM   dbo.ASC_LOT_TBL
WHERE  LOT_PHYSICAL > 0 AND LTRIM(RTRIM(ISNULL(LOT_PART_ONLY, ''))) <> ''
GROUP BY LTRIM(RTRIM(LOT_PART_ONLY))
ORDER BY 2;

SELECT 'CHECK' AS grid, 'totals' AS [check],
       CONCAT('lots ', COUNT(*),
              ' | material ', CAST(SUM(LOT_PHYSICAL * ISNULL(LOT_COST_EACH, 0)) AS decimal(18, 2)),
              ' | labour ', CAST(SUM(LOT_PHYSICAL * ISNULL(LOT_LAB_COST_EACH, 0)) AS decimal(18, 2)),
              ' | overhead ', CAST(SUM(LOT_PHYSICAL * ISNULL(LOT_OHD_COST_EA, 0)) AS decimal(18, 2)),
              ' | other ', CAST(SUM(LOT_PHYSICAL * ISNULL(LOT_OTHER_COST_EA, 0)) AS decimal(18, 2))) AS value
FROM   dbo.ASC_LOT_TBL
WHERE  LOT_PHYSICAL > 0 AND LTRIM(RTRIM(ISNULL(LOT_PART_ONLY, ''))) <> '';

SELECT 'CHECK' AS grid, 'done' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;
