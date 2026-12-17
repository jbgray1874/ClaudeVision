-- customer_owned_parts.sql - READ-ONLY. Every Access part whose Type says customer-owned (17 Dec, SCRUM-427).
--
-- Why: Marc (17 Dec) - "any CO products that exist today" move to FGSL, not standard-costed, with no BOM and no
-- route. Simon's month-end stock report lists only the customer-owned parts IN STOCK; this lists all of them, from
-- the part master's Type (ASC_PMA_TBL.PMA_OTHER_FIELD, found by sql/access_part_type_discovery.sql).
-- scripts/amend_acuity_set.py reads the output (Results To File, tab) and maps each part to its Sage X3 code.
--
-- Rule (products.py CO_TYPES): CO, CO MTC, CO GM -> customer-owned. Anything else that starts with CO or C/O is
-- listed as CHECK for Simon, not applied.
--
-- SSMS on SDILive: Query -> Results To -> Results To File, Ctrl+A then F5, save as customer_owned_parts.txt.
SET NOCOUNT ON;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

IF OBJECT_ID('tempdb..#t') IS NOT NULL DROP TABLE #t;
SELECT CAST(LTRIM(RTRIM(PMA_PART_ONLY)) AS nvarchar(60)) COLLATE DATABASE_DEFAULT AS code,
       MAX(CAST(UPPER(LTRIM(RTRIM(ISNULL(PMA_OTHER_FIELD, '')))) AS nvarchar(40))) AS ptype
INTO   #t
FROM   dbo.ASC_PMA_TBL
WHERE  LTRIM(RTRIM(ISNULL(PMA_PART_ONLY, ''))) <> ''
GROUP BY LTRIM(RTRIM(PMA_PART_ONLY));

SELECT 'COUNT' AS grid, ptype, COUNT(*) AS parts
FROM   #t
WHERE  ptype LIKE 'CO%' OR ptype LIKE 'C/O%'
GROUP BY ptype
ORDER BY COUNT(*) DESC;

SELECT CASE WHEN ptype IN ('CO', 'CO MTC', 'CO GM') THEN 'CO' ELSE 'CHECK' END AS grid, code, ptype
FROM   #t
WHERE  ptype LIKE 'CO%' OR ptype LIKE 'C/O%'
ORDER BY 1, code;

SELECT 'CHECK' AS grid, 'done' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;
