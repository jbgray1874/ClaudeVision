-- check_refused_works_orders.sql (31 Dec 2026, SCRUM-429). READ-ONLY: SELECTs only, nothing is changed.
-- Acuity refused 14 works orders on 30 December. Is each one still real work? One grid, all of it: the 14 themselves,
-- then the parent works orders, purchase orders and sales orders they were raised for.
-- status: works orders, C = complete and blank = open.
USE SDILive;
GO
SET NOCOUNT ON;
SELECT '1 works order' AS what, LTRIM(RTRIM(WOR_ORDER)) AS number, LTRIM(RTRIM(WOR_ITEM_ONLY)) AS product,
       CAST(WOR_ORIG_QTY AS decimal(18, 2)) AS ordered, CAST(WOR_GOOD_QTY AS decimal(18, 2)) AS done,
       RTRIM(ISNULL(WOR_STATUS, '')) AS status, CONVERT(varchar(10), WOR_CREATED_DATE, 120) AS created,
       CONVERT(varchar(10), WOR_DONE_DATE, 120) AS finished
FROM dbo.ASC_WOR_TBL
WHERE LTRIM(RTRIM(WOR_ORDER)) IN ('SC5021447/01', 'SC5021286/01', 'SC5021286/02', 'SC5021286/03', 'SC5021286/04',
      'SC5021286/05', 'SC5021286/06', '70019105', '70020863', '70020805/01', '70021084', '70021085', '70021245', '70021096',
      -- five that loaded, but whose sales order or parent works order is no longer open
      '70019850', '70019851', '70019188', '70021470', '70021304/01')
UNION ALL
SELECT '2 parent works order', LTRIM(RTRIM(WOR_ORDER)), LTRIM(RTRIM(WOR_ITEM_ONLY)), CAST(WOR_ORIG_QTY AS decimal(18, 2)),
       CAST(WOR_GOOD_QTY AS decimal(18, 2)), RTRIM(ISNULL(WOR_STATUS, '')), CONVERT(varchar(10), WOR_CREATED_DATE, 120),
       CONVERT(varchar(10), WOR_DONE_DATE, 120)
FROM dbo.ASC_WOR_TBL
WHERE LTRIM(RTRIM(WOR_ORDER)) IN ('70020805', '70021304')
UNION ALL
SELECT '3 purchase order', LTRIM(RTRIM(CAST(POR_NUMBER AS varchar(20)))) + '/' + CAST(POR_LINE_NO AS varchar(10)),
       LTRIM(RTRIM(POR_PART_ONLY)), CAST(POR_QTY_ORDERED AS decimal(18, 2)), CAST(ISNULL(POR_QTY_DELIVERED, 0) AS decimal(18, 2)),
       '', CONVERT(varchar(10), POR_ORDER_DATE, 120), ''
FROM dbo.ASC_POR_TBL
WHERE LTRIM(RTRIM(CAST(POR_NUMBER AS varchar(20)))) IN ('5021286', '5021447')
   OR (LTRIM(RTRIM(POR_PART_ONLY)) = 'SUBMETAL198')
UNION ALL
SELECT '4 sales order', LTRIM(RTRIM(COR_OUR_NUMBER)) + '/' + CAST(COR_LINE_NUM AS varchar(10)), LTRIM(RTRIM(COR_PART_ONLY)),
       CAST(COR_QTY_ORDERED AS decimal(18, 2)), CAST(ISNULL(COR_QTY_DELIVERED, 0) AS decimal(18, 2)),
       RTRIM(ISNULL(COR_ORDER_STATUS, '')), CONVERT(varchar(10), COR_ORDER_DATE, 120), ''
FROM dbo.ASC_COR_TBL
WHERE LTRIM(RTRIM(COR_OUR_NUMBER)) IN ('0000010016584', '0000010014784', '0000010013258', '0000010016842')
ORDER BY what, number;
