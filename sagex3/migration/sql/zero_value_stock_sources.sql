-- zero_value_stock_sources.sql  -  READ ONLY, changes nothing.  Run against SDILive, Results to file.
--
-- 15 Dec (James: "are we sure there are no prices for these? Have we confirmed that these are pre 2023? can we do a more
-- detailed s/sheet together"). zero_value_stock_last_po.sql found a last PO price for only part of the stock lots that
-- carry no cost in Access. This looks for a price in EVERY place Access keeps one, for each of those parts - and, for a
-- CO part (code ending CO), for the part it was copied from (the same code without CO):
--   PO      every purchase order line for the part: how many, first and last date, the last priced one (PO currency)
--   LOT     earlier stock lots of the part that DID carry a cost (material + labour + overhead + other, sterling each)
--   PMA     the part master's costs (cost, material cost, works cost)
--   STK     the stock master's base price
--   WO      completed works orders: booked material + labour + subcontract cost / good quantity
--   SO      the last sales order line price (what SDI sells it for - a ceiling, not a cost)
--   BOM     one level of the part's bill of materials, each component at its last costed lot, else its part master
--           material cost, else its last sterling PO price
-- Plus two checks on the claim "Access only holds POs from about May 2023":
--   HIST    purchase order lines by year, over the whole PO table
--   TABLES  every table or view in the database with a PO part-number column (an archive of older POs would show here)
--
-- Grids: CHECK, HIST, TABLES, SRC.

SET NOCOUNT ON;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

SELECT 'HIST' AS grid, YEAR(POR_ORDER_DATE) AS order_year, COUNT(*) AS po_lines,
       SUM(CASE WHEN ISNULL(POR_UOP_PRICE, 0) <> 0 OR ISNULL(POR_FORN_PRICE, 0) <> 0 THEN 1 ELSE 0 END) AS priced_lines,
       CONVERT(char(8), MIN(POR_ORDER_DATE), 112) AS first_date, CONVERT(char(8), MAX(POR_ORDER_DATE), 112) AS last_date,
       COUNT(DISTINCT POR_NUMBER) AS pos
FROM   dbo.ASC_POR_TBL
GROUP BY YEAR(POR_ORDER_DATE)
ORDER BY order_year;

SELECT 'TABLES' AS grid, c.TABLE_NAME, t.TABLE_TYPE, c.COLUMN_NAME
FROM   INFORMATION_SCHEMA.COLUMNS c
JOIN   INFORMATION_SCHEMA.TABLES t ON t.TABLE_SCHEMA = c.TABLE_SCHEMA AND t.TABLE_NAME = c.TABLE_NAME
WHERE  c.COLUMN_NAME IN ('POR_PART_ONLY', 'POR_ORDER_DATE', 'POR_NUMBER')
ORDER BY c.TABLE_NAME, c.COLUMN_NAME;

-- ---- the parts: stock in a lot with no cost ---------------------------------------------------------------------
IF OBJECT_ID('tempdb..#z') IS NOT NULL DROP TABLE #z;
SELECT part, zero_lots, zero_qty,
       CASE WHEN part LIKE '%CO' AND LEN(part) > 3 THEN RTRIM(LEFT(part, LEN(part) - 2)) END AS base
INTO   #z
FROM  (SELECT UPPER(LTRIM(RTRIM(REPLACE(LOT_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT AS part,
              COUNT(*) AS zero_lots, CAST(SUM(LOT_PHYSICAL) AS decimal(18, 4)) AS zero_qty
       FROM   dbo.ASC_LOT_TBL
       WHERE  LOT_PHYSICAL > 0 AND LTRIM(RTRIM(ISNULL(LOT_PART_ONLY, ''))) <> ''
         AND  ISNULL(LOT_COST_EACH, 0) + ISNULL(LOT_LAB_COST_EACH, 0) + ISNULL(LOT_OHD_COST_EA, 0) + ISNULL(LOT_OTHER_COST_EA, 0) = 0
       GROUP BY UPPER(LTRIM(RTRIM(REPLACE(LOT_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT) x;

IF OBJECT_ID('tempdb..#c') IS NOT NULL DROP TABLE #c;
SELECT part AS code INTO #c FROM #z
UNION SELECT base FROM #z WHERE base IS NOT NULL AND base <> '';
CREATE CLUSTERED INDEX ix_c ON #c(code);

-- ---- PO ---------------------------------------------------------------------------------------------------------
IF OBJECT_ID('tempdb..#pol') IS NOT NULL DROP TABLE #pol;
SELECT c.code,
       LTRIM(RTRIM(CAST(p.POR_NUMBER AS varchar(20)))) COLLATE DATABASE_DEFAULT AS po,
       p.POR_ORDER_DATE AS d,
       CASE WHEN LTRIM(RTRIM(ISNULL(p.POR_CURR_CODE, ''))) IN ('EUR', 'USD')
            THEN LTRIM(RTRIM(p.POR_CURR_CODE)) ELSE 'GBP' END COLLATE DATABASE_DEFAULT AS cur,
       CAST(ISNULL(p.POR_UOP_PRICE, 0) / NULLIF(CAST(NULLIF(p.POR_UOP_PRICE_PER, 0) AS decimal(18, 6)), 0) AS decimal(18, 5)) AS price,
       CAST(ISNULL(p.POR_QTY_DELIVERED, 0) AS decimal(18, 4)) AS dlv
INTO   #pol
FROM   dbo.ASC_POR_TBL p
JOIN   #c c ON c.code = UPPER(LTRIM(RTRIM(REPLACE(p.POR_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT;

IF OBJECT_ID('tempdb..#pa') IS NOT NULL DROP TABLE #pa;
SELECT code, COUNT(*) AS po_lines, SUM(CASE WHEN price > 0 THEN 1 ELSE 0 END) AS po_priced,
       MIN(d) AS po_first, MAX(d) AS po_last
INTO   #pa FROM #pol GROUP BY code;

IF OBJECT_ID('tempdb..#pl') IS NOT NULL DROP TABLE #pl;
SELECT code, po, d, cur, price, dlv INTO #pl
FROM  (SELECT *, ROW_NUMBER() OVER (PARTITION BY code ORDER BY d DESC, po DESC) AS rn FROM #pol WHERE price > 0) x
WHERE  rn = 1;

-- ---- LOT: earlier lots of the part that carried a cost ----------------------------------------------------------
IF OBJECT_ID('tempdb..#lt') IS NOT NULL DROP TABLE #lt;
SELECT c.code,
       TRY_CAST(CAST(l.LOT_NUM AS varchar(30)) AS decimal(20, 2)) AS lot,
       CAST(ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0) + ISNULL(l.LOT_OHD_COST_EA, 0)
            + ISNULL(l.LOT_OTHER_COST_EA, 0) AS decimal(18, 5)) AS each
INTO   #lt
FROM   dbo.ASC_LOT_TBL l
JOIN   #c c ON c.code = UPPER(LTRIM(RTRIM(REPLACE(l.LOT_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
WHERE  ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0) + ISNULL(l.LOT_OHD_COST_EA, 0) + ISNULL(l.LOT_OTHER_COST_EA, 0) > 0;

IF OBJECT_ID('tempdb..#ll') IS NOT NULL DROP TABLE #ll;
SELECT code, lot, each, n INTO #ll
FROM  (SELECT *, ROW_NUMBER() OVER (PARTITION BY code ORDER BY lot DESC) AS rn, COUNT(*) OVER (PARTITION BY code) AS n FROM #lt) x
WHERE  rn = 1;

-- ---- PMA / STK --------------------------------------------------------------------------------------------------
IF OBJECT_ID('tempdb..#pm') IS NOT NULL DROP TABLE #pm;
SELECT c.code,
       MAX(CAST(ISNULL(m.PMA_COST, 0) AS decimal(18, 5)) / NULLIF(CAST(NULLIF(m.PMA_COST_PER, 0) AS decimal(18, 6)), 0))         AS cost_each,
       MAX(CAST(ISNULL(m.PMA_COST_MAT, 0) AS decimal(18, 5)) / NULLIF(CAST(NULLIF(m.PMA_COST_MAT_PER, 0) AS decimal(18, 6)), 0)) AS mat_each,
       MAX(CAST(ISNULL(m.PMA_WORKS_COST, 0) AS decimal(18, 5)))                                                                   AS works_cost,
       MAX(LTRIM(RTRIM(ISNULL(m.PMA_UOM, ''))))                                                                                  AS uom
INTO   #pm
FROM   dbo.ASC_PMA_TBL m
JOIN   #c c ON c.code = UPPER(LTRIM(RTRIM(REPLACE(m.PMA_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
GROUP BY c.code;

IF OBJECT_ID('tempdb..#sk') IS NOT NULL DROP TABLE #sk;
SELECT c.code, MAX(CAST(ISNULL(s.STK_BASEPRICE, 0) AS decimal(18, 5))) AS base_price
INTO   #sk
FROM   dbo.STK_STOCK s
JOIN   #c c ON c.code = UPPER(LTRIM(RTRIM(REPLACE(s.STKCODE, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
GROUP BY c.code;

-- ---- WO: completed works orders ---------------------------------------------------------------------------------
IF OBJECT_ID('tempdb..#wol') IS NOT NULL DROP TABLE #wol;
SELECT c.code,
       LTRIM(RTRIM(CAST(w.WOR_ORDER AS varchar(20)))) COLLATE DATABASE_DEFAULT AS wo,
       w.WOR_DONE_DATE AS d,
       CAST(ISNULL(w.WOR_GOOD_QTY, 0) AS decimal(18, 4)) AS good,
       CAST(ISNULL(w.WOR_BOOKED_MAT_COST, 0) + ISNULL(w.WOR_BOOKED_LAB_COST, 0) + ISNULL(w.WOR_BOOKED_SC_COST, 0) AS decimal(18, 2)) AS booked
INTO   #wol
FROM   dbo.ASC_WOR_TBL w
JOIN   #c c ON c.code = UPPER(LTRIM(RTRIM(REPLACE(w.WOR_ITEM_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
WHERE  w.WOR_STATUS = 'C';

IF OBJECT_ID('tempdb..#wl') IS NOT NULL DROP TABLE #wl;
SELECT code, wo, d, good, booked, n INTO #wl
FROM  (SELECT *, ROW_NUMBER() OVER (PARTITION BY code ORDER BY d DESC, wo DESC) AS rn, COUNT(*) OVER (PARTITION BY code) AS n
       FROM #wol WHERE good > 0 AND booked > 0) x
WHERE  rn = 1;

-- ---- SO: the last sales order line price ------------------------------------------------------------------------
IF OBJECT_ID('tempdb..#sl') IS NOT NULL DROP TABLE #sl;
SELECT code, d, cur, price INTO #sl
FROM  (SELECT c.code, o.COR_ORDER_DATE AS d,
              CASE WHEN LTRIM(RTRIM(ISNULL(o.COR_CURRENCY, ''))) IN ('EUR', 'USD')
                   THEN LTRIM(RTRIM(o.COR_CURRENCY)) ELSE 'GBP' END COLLATE DATABASE_DEFAULT AS cur,
              CAST(COALESCE(
                  CASE WHEN ISNULL(o.COR_DISC_PRICE, 0) <> 0
                       THEN o.COR_DISC_PRICE / NULLIF(CAST(o.COR_DISC_PRICE_PER AS decimal(18, 6)), 0) END,
                  CASE WHEN ISNULL(o.COR_ORIG_PRICE, 0) <> 0
                       THEN o.COR_ORIG_PRICE / NULLIF(CAST(o.COR_ORIG_PRICE_PER AS decimal(18, 6)), 0) END, 0) AS decimal(18, 5)) AS price,
              ROW_NUMBER() OVER (PARTITION BY c.code ORDER BY o.COR_ORDER_DATE DESC, o.COR_UNIQUE DESC) AS rn
       FROM   dbo.ASC_COR_TBL o
       JOIN   #c c ON c.code = UPPER(LTRIM(RTRIM(REPLACE(o.COR_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
       WHERE  ISNULL(o.COR_DISC_PRICE, 0) <> 0 OR ISNULL(o.COR_ORIG_PRICE, 0) <> 0) x
WHERE  rn = 1;

-- ---- BOM: one level, each component at its own cost -------------------------------------------------------------
IF OBJECT_ID('tempdb..#bom') IS NOT NULL DROP TABLE #bom;
SELECT c.code,
       UPPER(LTRIM(RTRIM(REPLACE(b.BOM_OWNED_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT AS comp,
       CAST(ISNULL(b.BOM_QTY_USED, 0) AS decimal(18, 6)) AS qty
INTO   #bom
FROM   dbo.ASC_BOM_TBL b
JOIN   #c c ON c.code = UPPER(LTRIM(RTRIM(REPLACE(b.BOM_PARENT_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
WHERE  LTRIM(RTRIM(ISNULL(b.BOM_OWNED_PART_ONLY, ''))) <> ''
  AND  (b.BOM_EFFECT_OFF_DATE IS NULL OR b.BOM_EFFECT_OFF_DATE < '19000102' OR b.BOM_EFFECT_OFF_DATE > GETDATE());

IF OBJECT_ID('tempdb..#cc') IS NOT NULL DROP TABLE #cc;
SELECT DISTINCT comp INTO #cc FROM #bom;
CREATE CLUSTERED INDEX ix_cc ON #cc(comp);

IF OBJECT_ID('tempdb..#cl') IS NOT NULL DROP TABLE #cl;
SELECT comp, each INTO #cl
FROM  (SELECT k.comp,
              CAST(ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0) + ISNULL(l.LOT_OHD_COST_EA, 0)
                   + ISNULL(l.LOT_OTHER_COST_EA, 0) AS decimal(18, 5)) AS each,
              ROW_NUMBER() OVER (PARTITION BY k.comp ORDER BY TRY_CAST(CAST(l.LOT_NUM AS varchar(30)) AS decimal(20, 2)) DESC) AS rn
       FROM   dbo.ASC_LOT_TBL l
       JOIN   #cc k ON k.comp = UPPER(LTRIM(RTRIM(REPLACE(l.LOT_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
       WHERE  ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0) + ISNULL(l.LOT_OHD_COST_EA, 0) + ISNULL(l.LOT_OTHER_COST_EA, 0) > 0) x
WHERE  rn = 1;

IF OBJECT_ID('tempdb..#cm') IS NOT NULL DROP TABLE #cm;
SELECT k.comp,
       MAX(CAST(ISNULL(m.PMA_COST_MAT, 0) AS decimal(18, 5)) / NULLIF(CAST(NULLIF(m.PMA_COST_MAT_PER, 0) AS decimal(18, 6)), 0)) AS mat_each
INTO   #cm
FROM   dbo.ASC_PMA_TBL m
JOIN   #cc k ON k.comp = UPPER(LTRIM(RTRIM(REPLACE(m.PMA_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
GROUP BY k.comp;

IF OBJECT_ID('tempdb..#cp') IS NOT NULL DROP TABLE #cp;
SELECT comp, price INTO #cp
FROM  (SELECT k.comp,
              CAST(ISNULL(p.POR_UOP_PRICE, 0) / NULLIF(CAST(NULLIF(p.POR_UOP_PRICE_PER, 0) AS decimal(18, 6)), 0) AS decimal(18, 5)) AS price,
              ROW_NUMBER() OVER (PARTITION BY k.comp ORDER BY p.POR_ORDER_DATE DESC, p.POR_NUMBER DESC) AS rn
       FROM   dbo.ASC_POR_TBL p
       JOIN   #cc k ON k.comp = UPPER(LTRIM(RTRIM(REPLACE(p.POR_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
       WHERE  ISNULL(p.POR_UOP_PRICE, 0) <> 0
         AND  LTRIM(RTRIM(ISNULL(p.POR_CURR_CODE, ''))) NOT IN ('EUR', 'USD')) x
WHERE  rn = 1;

IF OBJECT_ID('tempdb..#br') IS NOT NULL DROP TABLE #br;
SELECT b.code, COUNT(*) AS bom_lines,
       SUM(CASE WHEN COALESCE(NULLIF(cl.each, 0), NULLIF(cm.mat_each, 0), NULLIF(cp.price, 0)) IS NOT NULL THEN 1 ELSE 0 END) AS bom_priced,
       CAST(SUM(b.qty * ISNULL(COALESCE(NULLIF(cl.each, 0), NULLIF(cm.mat_each, 0), NULLIF(cp.price, 0)), 0)) AS decimal(18, 5)) AS bom_rollup
INTO   #br
FROM   #bom b
LEFT JOIN #cl cl ON cl.comp = b.comp
LEFT JOIN #cm cm ON cm.comp = b.comp
LEFT JOIN #cp cp ON cp.comp = b.comp
GROUP BY b.code;

-- ---- SRC: one row per part, its own sources and (for a CO part) the base part's -------------------------------------
SELECT 'SRC' AS grid, z.part, ISNULL(z.base, '') AS base, z.zero_lots, z.zero_qty, ISNULL(pm.uom, '') AS uom,
       -- the part itself
       ISNULL(pa.po_lines, 0) AS po_lines, ISNULL(pa.po_priced, 0) AS po_priced,
       ISNULL(CONVERT(char(8), pa.po_first, 112), '') AS po_first, ISNULL(CONVERT(char(8), pa.po_last, 112), '') AS po_last,
       ISNULL(pl.po, '') AS po_priced_last, ISNULL(CONVERT(char(8), pl.d, 112), '') AS po_priced_date,
       ISNULL(pl.cur, '') AS po_cur, ISNULL(pl.price, 0) AS po_price, ISNULL(pl.dlv, 0) AS po_dlv,
       ISNULL(ll.n, 0) AS costed_lots, ISNULL(ll.lot, 0) AS last_costed_lot, ISNULL(ll.each, 0) AS last_lot_each,
       ISNULL(pm.cost_each, 0) AS pma_cost_each, ISNULL(pm.mat_each, 0) AS pma_mat_each, ISNULL(pm.works_cost, 0) AS pma_works_cost,
       ISNULL(sk.base_price, 0) AS stk_base_price,
       ISNULL(wl.n, 0) AS wo_costed, ISNULL(wl.wo, '') AS wo_last, ISNULL(CONVERT(char(8), wl.d, 112), '') AS wo_date,
       ISNULL(wl.good, 0) AS wo_good, ISNULL(wl.booked, 0) AS wo_booked,
       ISNULL(CAST(wl.booked / NULLIF(wl.good, 0) AS decimal(18, 5)), 0) AS wo_each,
       ISNULL(CONVERT(char(8), sl.d, 112), '') AS so_date, ISNULL(sl.cur, '') AS so_cur, ISNULL(sl.price, 0) AS so_price,
       ISNULL(br.bom_lines, 0) AS bom_lines, ISNULL(br.bom_priced, 0) AS bom_priced, ISNULL(br.bom_rollup, 0) AS bom_rollup,
       -- the base part (CO parts only)
       ISNULL(bpa.po_lines, 0) AS b_po_lines, ISNULL(bpl.po, '') AS b_po, ISNULL(CONVERT(char(8), bpl.d, 112), '') AS b_po_date,
       ISNULL(bpl.cur, '') AS b_po_cur, ISNULL(bpl.price, 0) AS b_po_price,
       ISNULL(bll.each, 0) AS b_last_lot_each, ISNULL(bpm.mat_each, 0) AS b_pma_mat_each, ISNULL(bpm.works_cost, 0) AS b_pma_works_cost,
       ISNULL(CAST(bwl.booked / NULLIF(bwl.good, 0) AS decimal(18, 5)), 0) AS b_wo_each, ISNULL(CONVERT(char(8), bwl.d, 112), '') AS b_wo_date,
       ISNULL(bsl.price, 0) AS b_so_price, ISNULL(bsl.cur, '') AS b_so_cur, ISNULL(bbr.bom_rollup, 0) AS b_bom_rollup,
       ISNULL(bbr.bom_lines, 0) AS b_bom_lines, ISNULL(bbr.bom_priced, 0) AS b_bom_priced
FROM   #z z
LEFT JOIN #pa pa ON pa.code = z.part
LEFT JOIN #pl pl ON pl.code = z.part
LEFT JOIN #ll ll ON ll.code = z.part
LEFT JOIN #pm pm ON pm.code = z.part
LEFT JOIN #sk sk ON sk.code = z.part
LEFT JOIN #wl wl ON wl.code = z.part
LEFT JOIN #sl sl ON sl.code = z.part
LEFT JOIN #br br ON br.code = z.part
LEFT JOIN #pa bpa ON bpa.code = z.base
LEFT JOIN #pl bpl ON bpl.code = z.base
LEFT JOIN #ll bll ON bll.code = z.base
LEFT JOIN #pm bpm ON bpm.code = z.base
LEFT JOIN #wl bwl ON bwl.code = z.base
LEFT JOIN #sl bsl ON bsl.code = z.base
LEFT JOIN #br bbr ON bbr.code = z.base
ORDER BY z.part;
