-- Regional Revenue: 2025 and 2026 from Access - the plain way (James, 7 Dec). READ ONLY: SELECTs and #temp tables.
-- Paste into SSMS, press F5. ONE grid comes back. Right-click it > Save Results As > Text (Tab delimited) >
-- C:\SDI_X3\regional_revenue_history.txt. Then regional_revenue_history.ps1 -From that file (converts and copies).
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

DECLARE @Y1 int = 2025, @Y2 int = 2026;
DECLARE @PO_FROM date = '20230101';

IF OBJECT_ID('tempdb..#l') IS NOT NULL DROP TABLE #l;
SELECT CONVERT(varchar(10), CAST(v.[Date] AS date), 23) AS d,
       LTRIM(RTRIM(ISNULL(CAST(v.[Type] AS varchar(20)), ''))) COLLATE DATABASE_DEFAULT AS typ,
       LTRIM(RTRIM(ISNULL(CAST(v.[Reference] AS varchar(40)), ''))) COLLATE DATABASE_DEFAULT AS ref,
       LTRIM(RTRIM(ISNULL(CAST(v.[Cuscode] AS varchar(40)), ''))) COLLATE DATABASE_DEFAULT AS cus_access,
       UPPER(LTRIM(RTRIM(ISNULL(CAST(v.[Part code] AS varchar(60)), '')))) COLLATE DATABASE_DEFAULT AS part,
       LTRIM(RTRIM(ISNULL(CAST(v.[SO Number] AS varchar(30)), ''))) COLLATE DATABASE_DEFAULT AS so,
       CAST(v.[Adjusted Nett] AS decimal(18, 2)) AS net,
       CAST(v.[Year] AS varchar(4)) AS yr,
       LTRIM(RTRIM(ISNULL(CAST(v.[Period year] AS varchar(10)), ''))) COLLATE DATABASE_DEFAULT AS py
INTO #l
FROM dbo.UDEF_SALES_HISTORY_VIEW_V2 v
WHERE v.[Year] BETWEEN @Y1 AND @Y2;

IF OBJECT_ID('tempdb..#w') IS NOT NULL DROP TABLE #w;
SELECT LTRIM(RTRIM(CAST(w.WOR_ORDER AS varchar(30)))) COLLATE DATABASE_DEFAULT AS wo,
       UPPER(LTRIM(RTRIM(CAST(w.WOR_ITEM_ONLY AS varchar(60))))) COLLATE DATABASE_DEFAULT AS part,
       LTRIM(RTRIM(CAST(w.WOR_SALORD AS varchar(30)))) COLLATE DATABASE_DEFAULT AS so
INTO #w
FROM dbo.ASC_WOR_TBL w
WHERE LTRIM(RTRIM(ISNULL(CAST(w.WOR_SALORD AS varchar(30)), ''))) COLLATE DATABASE_DEFAULT IN (SELECT so FROM #l WHERE so <> '');

-- one grid, built row-set by row-set into #g (inserting converts every value to #g's columns, so no collation clash)
IF OBJECT_ID('tempdb..#g') IS NOT NULL DROP TABLE #g;
CREATE TABLE #g (grid varchar(12) COLLATE DATABASE_DEFAULT, c1 varchar(200) COLLATE DATABASE_DEFAULT,
  c2 varchar(200) COLLATE DATABASE_DEFAULT, c3 varchar(200) COLLATE DATABASE_DEFAULT, c4 varchar(200) COLLATE DATABASE_DEFAULT,
  c5 varchar(200) COLLATE DATABASE_DEFAULT, c6 varchar(200) COLLATE DATABASE_DEFAULT, c7 varchar(200) COLLATE DATABASE_DEFAULT,
  c8 varchar(200) COLLATE DATABASE_DEFAULT, c9 varchar(200) COLLATE DATABASE_DEFAULT);

-- CHECK: what the view holds for each year, by its Period year flag
INSERT INTO #g (grid, c1, c2, c3, c4)
SELECT 'CHECK', CAST(v.[Year] AS varchar(10)), CAST(v.[Period year] AS varchar(10)), CAST(COUNT(*) AS varchar(20)),
       CAST(CAST(SUM(v.[Adjusted Nett]) AS decimal(18, 2)) AS varchar(30))
FROM dbo.UDEF_SALES_HISTORY_VIEW_V2 v WHERE v.[Year] BETWEEN @Y1 AND @Y2 GROUP BY v.[Year], v.[Period year];

-- LINES: date, type, invoice, customer (Sage X3 code where cross-referenced), part, sales order, net, year, flag
INSERT INTO #g (grid, c1, c2, c3, c4, c5, c6, c7, c8, c9)
SELECT 'LINES', l.d, l.typ, l.ref, COALESCE(NULLIF(LTRIM(RTRIM(x.SAGE_CODE)), ''), l.cus_access), l.part, l.so,
       CAST(l.net AS varchar(30)), l.yr, l.py
FROM #l l
OUTER APPLY (SELECT TOP 1 c.SAGE_CODE FROM migration.XREF_SAGE_BPC c
             WHERE LTRIM(RTRIM(c.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = l.cus_access) x;

-- WOS: works order, part, the sales order it was made for
INSERT INTO #g (grid, c1, c2, c3) SELECT 'WOS', wo, part, so FROM #w;

-- POS: purchase order lines for those parts, or costed to those works orders (POR_COST_WO)
INSERT INTO #g (grid, c1, c2, c3, c4, c5, c6)
SELECT 'POS', LTRIM(RTRIM(ISNULL(CAST(p.POR_NUMBER AS varchar(30)), ''))),
       UPPER(LTRIM(RTRIM(ISNULL(CAST(p.POR_PART_ONLY AS varchar(60)), '')))),
       ISNULL(NULLIF(LTRIM(RTRIM(xs.SAGE_CODE)), ''), LTRIM(RTRIM(CAST(p.POR_SUP_CODE AS varchar(30))))),
       CONVERT(varchar(10), CAST(p.POR_ORDER_DATE AS date), 23),
       LTRIM(RTRIM(ISNULL(CAST(p.POR_SO_NO AS varchar(30)), ''))),
       LTRIM(RTRIM(ISNULL(CAST(p.POR_COST_WO AS varchar(30)), '')))
FROM dbo.POR_TBL p
OUTER APPLY (SELECT TOP 1 s.SAGE_CODE FROM migration.XREF_SAGE_BPS s
             WHERE LTRIM(RTRIM(s.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT) xs
WHERE CAST(p.POR_ORDER_DATE AS date) >= @PO_FROM
  AND (UPPER(LTRIM(RTRIM(ISNULL(CAST(p.POR_PART_ONLY AS varchar(60)), '')))) COLLATE DATABASE_DEFAULT IN (SELECT part FROM #l WHERE part <> '')
       OR LTRIM(RTRIM(ISNULL(CAST(p.POR_COST_WO AS varchar(30)), ''))) COLLATE DATABASE_DEFAULT IN (SELECT wo FROM #w));

-- POA: the same parts' purchases from ASC_POR_TBL (part, supplier, date)
INSERT INTO #g (grid, c1, c2, c3)
SELECT 'POA', UPPER(LTRIM(RTRIM(CAST(p.POR_PART_ONLY AS varchar(60))))),
       ISNULL(NULLIF(LTRIM(RTRIM(xs.SAGE_CODE)), ''), LTRIM(RTRIM(CAST(p.POR_SUP_CODE AS varchar(30))))),
       CONVERT(varchar(10), CAST(p.POR_ORDER_DATE AS date), 23)
FROM dbo.ASC_POR_TBL p
OUTER APPLY (SELECT TOP 1 s.SAGE_CODE FROM migration.XREF_SAGE_BPS s
             WHERE LTRIM(RTRIM(s.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT) xs
WHERE CAST(p.POR_ORDER_DATE AS date) >= @PO_FROM
  AND UPPER(LTRIM(RTRIM(ISNULL(CAST(p.POR_PART_ONLY AS varchar(60)), '')))) COLLATE DATABASE_DEFAULT IN (SELECT part FROM #l WHERE part <> '');

-- SUPPLIERS: Sage X3 code, country (blank = GB), Sage X3 name
INSERT INTO #g (grid, c1, c2, c3)
SELECT 'SUPPLIERS', ISNULL(NULLIF(LTRIM(RTRIM(xs.SAGE_CODE)), ''), LTRIM(RTRIM(CAST(a.SUCODE AS varchar(30))))),
       ISNULL(NULLIF(UPPER(LTRIM(RTRIM(CAST(a.SU_COUNTRY_CODE AS varchar(10))))), ''), 'GB'),
       REPLACE(ISNULL(LTRIM(RTRIM(CAST(xs.SAGE_NAME AS varchar(200)))), ''), CHAR(9), ' ')
FROM dbo.PL_ACCOUNTS a
OUTER APPLY (SELECT TOP 1 s.SAGE_CODE, s.SAGE_NAME FROM migration.XREF_SAGE_BPS s
             WHERE LTRIM(RTRIM(s.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = LTRIM(RTRIM(a.SUCODE)) COLLATE DATABASE_DEFAULT) xs
WHERE LTRIM(RTRIM(ISNULL(CAST(a.SUCODE AS varchar(30)), ''))) <> '';

-- the one grid (blanks, never NULL, so the saved file has no "NULL" text)
SELECT grid, ISNULL(c1, '') AS c1, ISNULL(c2, '') AS c2, ISNULL(c3, '') AS c3, ISNULL(c4, '') AS c4, ISNULL(c5, '') AS c5,
       ISNULL(c6, '') AS c6, ISNULL(c7, '') AS c7, ISNULL(c8, '') AS c8, ISNULL(c9, '') AS c9
FROM #g;
