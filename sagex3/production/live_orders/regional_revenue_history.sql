-- regional_revenue_history.sql  -  READ ONLY: SELECTs and #temp tables only; nothing in SDILive is changed.
--
-- Regional Revenue Generation: 2026 from Access, so the board has comparisons with last year from day one
-- (James Ryan, 7 Dec 2026: "BRING 2026 IN FROM ACCESS - YES"). 7 Dec (James Gray: "make the extract take both years"):
-- 2025 and 2026, so 2026 can be compared with 2025 on the screen now. Both years' lines come out with the view's
-- [Year] and [Period year]; the converter keeps 2026's 'C' lines (as the Daily Sales report does) and, for 2025, the
-- one Period year flag the view uses for it - if there's more than one it stops and asks (never guessed).
--
-- Run against SDILive in SSMS, Results To File, tab delimited (as the migration extracts). Then, on the PC:
--     python regional_revenue_history.py <the results file> access_history.json
-- and copy access_history.json to the Sage X3 exports folder the screen reads (runbook, 7 Dec).
--
-- Every field here is one an existing extract already reads:
--   UDEF_SALES_HISTORY_VIEW_V2  the invoiced lines, filtered exactly as the Daily Sales report's Invoiced tab
--                               (daily_sales_access.sql): [Period year] = 'C' AND [Year] = the year
--   ASC_WOR_TBL                 works orders and the sales order each was made for (works_orders_extract.sql)
--   POR_TBL                     purchase order lines with the sales order / works order they were raised for
--                               (daily_sales_access.sql); ASC_POR_TBL for part / supplier / date
--                               (products_by_supplier_country.sql)
--   PL_ACCOUNTS                 the supplier's country, blank = GB (products_by_supplier_country.sql)
--   migration.XREF_SAGE_BPC / BPS   Access customer / supplier code -> Sage X3 code (the migration's cross-references)
--
-- Grids (first column the label): CHECK, LINES, WOS, POS, POA, SUPPLIERS. Supplier names are in SUPPLIERS: the
-- output file stays on the PC / server, never in git.

USE SDILive;                             -- 7 Dec: as every other Access script (without it SSMS ran it in its default
                                         -- database: "Invalid object name 'dbo.UDEF_SALES_HISTORY_VIEW_V2'")
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

DECLARE @Y1 int = 2025, @Y2 int = 2026;   -- 7 Dec: both years
DECLARE @PO_FROM date = '20230101';      -- purchase orders from here, so a 2025 sale finds its latest purchase

-- ===== CHECK: what the sales history view holds for each year, by its Period year flag =====
SELECT 'CHECK' AS grid, v.[Year], v.[Period year], COUNT(*) AS lines, CAST(SUM(v.[Adjusted Nett]) AS decimal(18, 2)) AS net
FROM dbo.UDEF_SALES_HISTORY_VIEW_V2 v
WHERE v.[Year] BETWEEN @Y1 AND @Y2
GROUP BY v.[Year], v.[Period year]
ORDER BY v.[Year], v.[Period year];

-- ===== both years' invoiced lines (every Period year flag: the converter picks, see the top) =====
IF OBJECT_ID('tempdb..#l') IS NOT NULL DROP TABLE #l;
SELECT CONVERT(varchar(10), CAST(v.[Date] AS date), 23)                                         AS d,
       LTRIM(RTRIM(ISNULL(CAST(v.[Type] AS varchar(20)), ''))) COLLATE DATABASE_DEFAULT          AS typ,
       LTRIM(RTRIM(ISNULL(CAST(v.[Reference] AS varchar(40)), ''))) COLLATE DATABASE_DEFAULT     AS ref,
       LTRIM(RTRIM(ISNULL(CAST(v.[Cuscode] AS varchar(40)), ''))) COLLATE DATABASE_DEFAULT       AS cus_access,
       UPPER(LTRIM(RTRIM(ISNULL(CAST(v.[Part code] AS varchar(60)), '')))) COLLATE DATABASE_DEFAULT AS part,
       LTRIM(RTRIM(ISNULL(CAST(v.[SO Number] AS varchar(30)), ''))) COLLATE DATABASE_DEFAULT     AS so,
       CAST(v.[Adjusted Nett] AS decimal(18, 2))                                               AS net,
       CAST(v.[Year] AS varchar(4))                                                            AS yr,
       LTRIM(RTRIM(ISNULL(CAST(v.[Period year] AS varchar(10)), ''))) COLLATE DATABASE_DEFAULT  AS py
INTO #l
FROM dbo.UDEF_SALES_HISTORY_VIEW_V2 v
WHERE v.[Year] BETWEEN @Y1 AND @Y2;

SELECT 'LINES' AS grid, l.d, l.typ, l.ref,
       COALESCE(NULLIF(LTRIM(RTRIM(x.SAGE_CODE)), ''), l.cus_access) AS cus,
       l.part, l.so, l.net, l.yr, l.py
FROM #l l
OUTER APPLY (SELECT TOP 1 c.SAGE_CODE FROM migration.XREF_SAGE_BPC c
             WHERE LTRIM(RTRIM(c.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = l.cus_access) x
ORDER BY l.d, l.ref;

-- ===== works orders made for those sales orders =====
IF OBJECT_ID('tempdb..#w') IS NOT NULL DROP TABLE #w;
SELECT LTRIM(RTRIM(CAST(w.WOR_ORDER AS varchar(30)))) COLLATE DATABASE_DEFAULT             AS wo,
       UPPER(LTRIM(RTRIM(CAST(w.WOR_ITEM_ONLY AS varchar(60))))) COLLATE DATABASE_DEFAULT   AS part,
       LTRIM(RTRIM(CAST(w.WOR_SALORD AS varchar(30)))) COLLATE DATABASE_DEFAULT            AS so
INTO #w
FROM dbo.ASC_WOR_TBL w
WHERE LTRIM(RTRIM(ISNULL(CAST(w.WOR_SALORD AS varchar(30)), ''))) COLLATE DATABASE_DEFAULT
      IN (SELECT so FROM #l WHERE so <> '');

SELECT 'WOS' AS grid, wo, part, so FROM #w ORDER BY so, part;

-- ===== purchase order lines: for those products, or raised against their works orders =====
SELECT 'POS' AS grid,
       LTRIM(RTRIM(ISNULL(CAST(p.POR_NUMBER AS varchar(30)), '')))                         AS po,
       UPPER(LTRIM(RTRIM(ISNULL(CAST(p.POR_PART_ONLY AS varchar(60)), ''))))               AS part,
       COALESCE(NULLIF(LTRIM(RTRIM(xs.SAGE_CODE)), ''), LTRIM(RTRIM(p.POR_SUP_CODE)))     AS sup,
       CONVERT(varchar(10), CAST(p.POR_ORDER_DATE AS date), 23)                             AS d,
       LTRIM(RTRIM(ISNULL(CAST(p.POR_SO_NO AS varchar(30)), '')))                          AS so,
       LTRIM(RTRIM(ISNULL(CAST(p.POR_COST_WO AS varchar(30)), '')))                        AS wo
FROM dbo.POR_TBL p
OUTER APPLY (SELECT TOP 1 s.SAGE_CODE FROM migration.XREF_SAGE_BPS s
             WHERE LTRIM(RTRIM(s.ACCESS_CODE)) COLLATE DATABASE_DEFAULT
                   = LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT) xs
WHERE CAST(p.POR_ORDER_DATE AS date) >= @PO_FROM
  AND (UPPER(LTRIM(RTRIM(ISNULL(CAST(p.POR_PART_ONLY AS varchar(60)), '')))) COLLATE DATABASE_DEFAULT
           IN (SELECT part FROM #l WHERE part <> '')
       OR LTRIM(RTRIM(ISNULL(CAST(p.POR_COST_WO AS varchar(30)), ''))) COLLATE DATABASE_DEFAULT
           IN (SELECT wo FROM #w));

-- ===== the same products' purchases from ASC_POR_TBL (part, supplier, date), in case POR_TBL doesn't hold them all =====
SELECT 'POA' AS grid,
       UPPER(LTRIM(RTRIM(CAST(p.POR_PART_ONLY AS varchar(60)))))                           AS part,
       COALESCE(NULLIF(LTRIM(RTRIM(xs.SAGE_CODE)), ''), LTRIM(RTRIM(p.POR_SUP_CODE)))     AS sup,
       CONVERT(varchar(10), CAST(p.POR_ORDER_DATE AS date), 23)                             AS d
FROM dbo.ASC_POR_TBL p
OUTER APPLY (SELECT TOP 1 s.SAGE_CODE FROM migration.XREF_SAGE_BPS s
             WHERE LTRIM(RTRIM(s.ACCESS_CODE)) COLLATE DATABASE_DEFAULT
                   = LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT) xs
WHERE CAST(p.POR_ORDER_DATE AS date) >= @PO_FROM
  AND UPPER(LTRIM(RTRIM(ISNULL(CAST(p.POR_PART_ONLY AS varchar(60)), '')))) COLLATE DATABASE_DEFAULT
      IN (SELECT part FROM #l WHERE part <> '');

-- ===== suppliers: Sage X3 code, country (blank = GB), Sage X3 name =====
SELECT 'SUPPLIERS' AS grid,
       COALESCE(NULLIF(LTRIM(RTRIM(xs.SAGE_CODE)), ''), LTRIM(RTRIM(a.SUCODE)))           AS sup,
       COALESCE(NULLIF(UPPER(LTRIM(RTRIM(a.SU_COUNTRY_CODE))), ''), 'GB')                  AS country,
       ISNULL(LTRIM(RTRIM(xs.SAGE_NAME)), '')                                               AS name
FROM dbo.PL_ACCOUNTS a
OUTER APPLY (SELECT TOP 1 s.SAGE_CODE, s.SAGE_NAME FROM migration.XREF_SAGE_BPS s
             WHERE LTRIM(RTRIM(s.ACCESS_CODE)) COLLATE DATABASE_DEFAULT
                   = LTRIM(RTRIM(a.SUCODE)) COLLATE DATABASE_DEFAULT) xs
WHERE LTRIM(RTRIM(ISNULL(a.SUCODE, ''))) <> '';
