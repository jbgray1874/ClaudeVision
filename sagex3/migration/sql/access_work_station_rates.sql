-- access_work_station_rates.sql - READ-ONLY. Access's work-station cost per hour (18 Dec, SCRUM-414).
--
-- The rates Access's labour views (UDEF_LOT_LABOUR_COST_DETAIL) charge every route operation at: ASC_WCS_TBL.WCS_COST,
-- joined on work centre (WCS_WC) and work station (WCS_WS). Sage X3's work centres should carry these, so its own
-- costing matches the labour in the take-on standards. Also counts the route operations on each, so unused rates show.
--
-- SSMS: Query -> Results To -> Results To File, Ctrl+A then F5, save as access_work_station_rates.txt.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

SELECT 'WCS' AS grid, LTRIM(RTRIM(w.WCS_WC)) AS work_centre, LTRIM(RTRIM(w.WCS_WS)) AS work_station,
       w.WCS_COST AS cost_per_hour, COUNT(p.PLN_PART_ONLY) AS route_operations
FROM   dbo.ASC_WCS_TBL w
LEFT JOIN dbo.ASC_PLN_TBL p ON p.PLN_WORK_CENTRE = w.WCS_WC AND p.PLN_WORK_STATION = w.WCS_WS
GROUP BY LTRIM(RTRIM(w.WCS_WC)), LTRIM(RTRIM(w.WCS_WS)), w.WCS_COST
ORDER BY 2, 3;

SELECT 'CHECK' AS grid, 'done' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;
