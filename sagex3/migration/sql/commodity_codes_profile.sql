-- commodity_codes_profile.sql - READ ONLY, changes nothing (15 Dec 2026, SCRUM-374).
-- James Ryan: commodity codes for TTI, and moving them across to Sage X3. Access holds a part's commodity code in
-- ASC_PMA_TBL.PMA_COMMODITY_CODE and its country of origin in PMA_ANAL_FIELD5 (what Access's commercial invoice prints -
-- reports/commercial_invoice/access_reference). The product load (ZSDIITM) carries neither today. This counts how many
-- parts have them: all parts, the parts each customer bought in the last 12 months, and TTI's (Sage X3 accounts TEC...).
-- Codes and counts only - no names. Run in SSMS against SDILive, Results To File (tab delimited), and send the output.
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

IF OBJECT_ID('tempdb..#p') IS NOT NULL DROP TABLE #p;
SELECT LTRIM(RTRIM(PMA_PART_ONLY)) COLLATE DATABASE_DEFAULT AS part,
       MAX(LTRIM(RTRIM(ISNULL(PMA_COMMODITY_CODE, '')))) COLLATE DATABASE_DEFAULT AS cc,
       MAX(LTRIM(RTRIM(ISNULL(PMA_ANAL_FIELD5, '')))) COLLATE DATABASE_DEFAULT AS origin
INTO #p
FROM dbo.ASC_PMA_TBL
WHERE LTRIM(RTRIM(ISNULL(PMA_PART_ONLY, ''))) <> ''
GROUP BY LTRIM(RTRIM(PMA_PART_ONLY));

IF OBJECT_ID('tempdb..#s') IS NOT NULL DROP TABLE #s;
SELECT DISTINCT LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT AS acc,
       LTRIM(RTRIM(c.COR_PART_ONLY)) COLLATE DATABASE_DEFAULT AS part
INTO #s
FROM dbo.ASC_COR_TBL c
WHERE c.COR_ORDER_DATE >= DATEADD(month, -12, GETDATE())
  AND LTRIM(RTRIM(ISNULL(c.COR_PART_ONLY, ''))) <> '';

-- 1. All parts: how many carry a commodity code / a country of origin
SELECT 'PARTS' AS grid, COUNT(*) AS parts,
       SUM(CASE WHEN cc <> '' THEN 1 ELSE 0 END) AS with_commodity,
       SUM(CASE WHEN origin <> '' THEN 1 ELSE 0 END) AS with_origin
FROM #p;

-- 2. The codes' shape: length, how many, lowest and highest (8 digits = the UK/EU tariff heading; 10 = the full code)
SELECT 'FORMAT' AS grid, LEN(cc) AS length, COUNT(*) AS parts, MIN(cc) AS lowest, MAX(cc) AS highest,
       SUM(CASE WHEN cc LIKE '%[^0-9 ]%' THEN 1 ELSE 0 END) AS not_all_digits
FROM #p WHERE cc <> '' GROUP BY LEN(cc) ORDER BY COUNT(*) DESC;

-- 3. Countries of origin as Access holds them
SELECT 'ORIGIN' AS grid, origin, COUNT(*) AS parts FROM #p WHERE origin <> '' GROUP BY origin ORDER BY COUNT(*) DESC;

-- 4. TTI (Sage X3 accounts TEC...): the parts sold to them in the last 12 months
SELECT 'TTI' AS grid, COUNT(DISTINCT s.part) AS parts,
       COUNT(DISTINCT CASE WHEN p.cc <> '' THEN s.part END) AS with_commodity,
       COUNT(DISTINCT CASE WHEN p.origin <> '' THEN s.part END) AS with_origin,
       COUNT(DISTINCT s.acc) AS access_accounts
FROM #s s
JOIN migration.XREF_SAGE_BPC x ON x.ACCESS_CODE = s.acc COLLATE DATABASE_DEFAULT
LEFT JOIN #p p ON p.part = s.part
WHERE x.SAGE_CODE LIKE 'TEC%';

-- 5. By customer: the 40 buying the most different parts in the last 12 months
SELECT TOP 40 'BYCUST' AS grid, s.acc AS access_account, ISNULL(x.SAGE_CODE, '') AS sage_code, COUNT(*) AS parts,
       SUM(CASE WHEN p.cc <> '' THEN 1 ELSE 0 END) AS with_commodity,
       SUM(CASE WHEN p.origin <> '' THEN 1 ELSE 0 END) AS with_origin
FROM #s s
LEFT JOIN #p p ON p.part = s.part
LEFT JOIN migration.XREF_SAGE_BPC x ON x.ACCESS_CODE = s.acc COLLATE DATABASE_DEFAULT
GROUP BY s.acc, x.SAGE_CODE
ORDER BY COUNT(*) DESC;

-- 6. TTI parts sold in the last 12 months with NO commodity code (part codes only)
SELECT DISTINCT 'TTI_MISSING' AS grid, s.part
FROM #s s
JOIN migration.XREF_SAGE_BPC x ON x.ACCESS_CODE = s.acc COLLATE DATABASE_DEFAULT
LEFT JOIN #p p ON p.part = s.part
WHERE x.SAGE_CODE LIKE 'TEC%' AND ISNULL(p.cc, '') = ''
ORDER BY s.part;

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS as_at;
