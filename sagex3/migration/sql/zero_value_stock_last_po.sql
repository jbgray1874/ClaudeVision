-- zero_value_stock_last_po.sql  -  READ ONLY, changes nothing.  Run against SDILive, Results to file.
--
-- Simon Foister, 15 Dec ("Items with no value"): the stock lots with no value in Access should take a value, "sourced
-- from the last PO for each part code". Marc (Acuity) had asked whether the 421 zero-cost lots go into Sage X3 at zero
-- or at standard cost; this is SDI's answer, and the figures for it.
--
-- One row per part that has stock in a lot with no cost (LOT_PHYSICAL > 0 and no material, labour, overhead or other
-- cost on the lot), with:
--   * the part master's unit and costs (for comparison);
--   * the LAST priced PO line for the part (newest order date, then PO number, then line), any status;
--   * the last priced PO line that was actually delivered (some goods booked in), which is usually the safer price.
-- Prices: gbp_each = POR_UOP_PRICE / POR_UOP_PRICE_PER (sterling, per purchase unit - the rule the migration views use);
-- price_in_currency = POR_FORN_PRICE as Access holds it. po_uom against stock_uom shows where the units differ.
--
-- Grids: CHECK (as at), PART.

SET NOCOUNT ON;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

IF OBJECT_ID('tempdb..#z') IS NOT NULL DROP TABLE #z;
SELECT UPPER(LTRIM(RTRIM(REPLACE(LOT_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT AS part,
       COUNT(*)                                   AS zero_lots,
       CAST(SUM(LOT_PHYSICAL) AS decimal(18, 4))  AS zero_qty
INTO   #z
FROM   dbo.ASC_LOT_TBL
WHERE  LOT_PHYSICAL > 0
  AND  LTRIM(RTRIM(ISNULL(LOT_PART_ONLY, ''))) <> ''
  AND  ISNULL(LOT_COST_EACH, 0) + ISNULL(LOT_LAB_COST_EACH, 0) + ISNULL(LOT_OHD_COST_EA, 0) + ISNULL(LOT_OTHER_COST_EA, 0) = 0
GROUP BY UPPER(LTRIM(RTRIM(REPLACE(LOT_PART_ONLY, CHAR(160), ' '))));
CREATE CLUSTERED INDEX ix_z ON #z(part);

IF OBJECT_ID('tempdb..#po') IS NOT NULL DROP TABLE #po;
SELECT UPPER(LTRIM(RTRIM(REPLACE(p.POR_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT AS part,
       LTRIM(RTRIM(CAST(p.POR_NUMBER AS varchar(20)))) COLLATE DATABASE_DEFAULT                  AS po,
       p.POR_LINE_NO                                                                         AS line,
       p.POR_ORDER_DATE                                                                      AS order_date,
       LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, ''))) COLLATE DATABASE_DEFAULT                      AS supplier,
       LTRIM(RTRIM(ISNULL(p.POR_CURR_CODE, ''))) COLLATE DATABASE_DEFAULT                     AS currency,
       LTRIM(RTRIM(ISNULL(p.POR_UOM, ''))) COLLATE DATABASE_DEFAULT                           AS po_uom,
       CAST(ISNULL(p.POR_QTY_ORDERED, 0) AS decimal(18, 4))                                  AS qty_ordered,
       CAST(ISNULL(p.POR_QTY_DELIVERED, 0) AS decimal(18, 4))                                AS qty_delivered,
       CAST(ISNULL(p.POR_UOP_PRICE, 0) / NULLIF(CAST(NULLIF(p.POR_UOP_PRICE_PER, 0) AS decimal(18, 6)), 0)
            AS decimal(18, 5))                                                               AS gbp_each,
       CAST(ISNULL(p.POR_UOP_PRICE_PER, 0) AS decimal(18, 4))                                AS price_per,
       CAST(ISNULL(p.POR_FORN_PRICE, 0) AS decimal(18, 5))                                   AS price_in_currency
INTO   #po
FROM   dbo.ASC_POR_TBL p
JOIN   #z z ON z.part = UPPER(LTRIM(RTRIM(REPLACE(p.POR_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT
WHERE  ISNULL(p.POR_UOP_PRICE, 0) <> 0 OR ISNULL(p.POR_FORN_PRICE, 0) <> 0;

IF OBJECT_ID('tempdb..#r') IS NOT NULL DROP TABLE #r;
SELECT *,
       ROW_NUMBER() OVER (PARTITION BY part ORDER BY order_date DESC, po DESC, line DESC) AS rn_last,
       ROW_NUMBER() OVER (PARTITION BY part ORDER BY CASE WHEN qty_delivered > 0 THEN 0 ELSE 1 END,
                                                     order_date DESC, po DESC, line DESC) AS rn_dlv,
       COUNT(*) OVER (PARTITION BY part)                                                 AS priced_po_lines
INTO   #r
FROM   #po;

IF OBJECT_ID('tempdb..#pm') IS NOT NULL DROP TABLE #pm;
SELECT UPPER(LTRIM(RTRIM(REPLACE(PMA_PART_ONLY, CHAR(160), ' ')))) COLLATE DATABASE_DEFAULT AS part,
       MAX(LTRIM(RTRIM(ISNULL(PMA_UOM, ''))))               AS stock_uom,
       MAX(CAST(ISNULL(PMA_COST, 0) AS decimal(18, 5)))     AS access_cost,
       MAX(ISNULL(PMA_COST_PER, 0))                         AS access_cost_per,
       MAX(CAST(ISNULL(PMA_COST_MAT, 0) AS decimal(18, 5))) AS access_material_cost,
       MAX(ISNULL(PMA_COST_MAT_PER, 0))                     AS access_material_cost_per,
       MAX(CAST(ISNULL(PMA_WORKS_COST, 0) AS decimal(18, 5))) AS access_works_cost
INTO   #pm
FROM   dbo.ASC_PMA_TBL
WHERE  LTRIM(RTRIM(ISNULL(PMA_PART_ONLY, ''))) <> ''
GROUP BY UPPER(LTRIM(RTRIM(REPLACE(PMA_PART_ONLY, CHAR(160), ' '))));

SELECT 'PART' AS grid, z.part, z.zero_lots, z.zero_qty,
       ISNULL(pm.stock_uom, '') AS stock_uom, ISNULL(pm.access_cost, 0) AS access_cost,
       ISNULL(pm.access_cost_per, 0) AS access_cost_per, ISNULL(pm.access_material_cost, 0) AS access_material_cost,
       ISNULL(pm.access_material_cost_per, 0) AS access_material_cost_per, ISNULL(pm.access_works_cost, 0) AS access_works_cost,
       ISNULL(a.priced_po_lines, 0) AS priced_po_lines,
       ISNULL(a.po, '') AS last_po, ISNULL(a.line, 0) AS last_po_line,
       ISNULL(CONVERT(char(8), a.order_date, 112), '') AS last_po_date, ISNULL(a.supplier, '') AS last_po_supplier,
       ISNULL(a.currency, '') AS last_po_currency, ISNULL(a.po_uom, '') AS last_po_uom,
       ISNULL(a.qty_ordered, 0) AS last_po_qty_ordered, ISNULL(a.qty_delivered, 0) AS last_po_qty_delivered,
       ISNULL(a.gbp_each, 0) AS last_po_gbp_each, ISNULL(a.price_per, 0) AS last_po_price_per,
       ISNULL(a.price_in_currency, 0) AS last_po_price_in_currency,
       ISNULL(b.po, '') AS dlv_po, ISNULL(CONVERT(char(8), b.order_date, 112), '') AS dlv_po_date,
       ISNULL(b.qty_delivered, 0) AS dlv_qty_delivered, ISNULL(b.gbp_each, 0) AS dlv_gbp_each,
       ISNULL(b.currency, '') AS dlv_currency, ISNULL(b.price_in_currency, 0) AS dlv_price_in_currency
FROM   #z z
LEFT JOIN #r  a  ON a.part = z.part AND a.rn_last = 1
LEFT JOIN #r  b  ON b.part = z.part AND b.rn_dlv = 1 AND b.qty_delivered > 0
LEFT JOIN #pm pm ON pm.part = z.part
ORDER BY z.part;
