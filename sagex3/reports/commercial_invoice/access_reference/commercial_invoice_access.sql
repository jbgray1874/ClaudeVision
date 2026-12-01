-- commercial_invoice_access.sql - READ ONLY. The lines of the pick notes typed on the portal's Commercial Invoices
-- screen, read from SDILive the way Access SupplyChain's commercial invoice does (REP-27, Jira SCRUM-366; written 1 Dec
-- 2026 from find_commercial_invoice_query.sql and the check_pick_*.sql results):
--   * a pick note is SO_PICKNOTE.SPCK_NUMBER: one sales order, one row per order line (SPCK_COR_UNIQUE -> COR_TBL)
--   * quantity: what was despatched, else confirmed, else picked (all equal once despatched)
--   * unit value: COR_FOREIGN_PRICE (the order currency; every picked line is priced per 1), currency COR_CURRENCY
--     (COR_PRICE_PER is the GBP equivalent - not what the invoice shows)
--   * from the part (as dbo.UDEF_COMMERCIAL_INVOICE): description PMA_DESC_3, commodity code PMA_COMMODITY_CODE,
--     country of origin PMA_ANAL_FIELD5, weight per PMA_WEIGHT, Metal / Joinery / Acrylic = PMA_ANAL_FIELD1 / 2 / 3
--   * delivery address: the order's CORDEL record; invoice address: the customer's CUS_TBL record
-- The portal puts one parameter marker per pick note in place of the PICKS marker in the WHERE clause. Address parts are
-- joined, and currencies named, in Python. (No question marks or the marker itself in these comments: they would count.)
SELECT
    p.SPCK_NUMBER                                   AS pick,
    LTRIM(RTRIM(c.COR_OUR_NUMBER))                  AS so,
    LTRIM(RTRIM(c.COR_CUSTOMER_ORDER))              AS customer_po,
    c.COR_LINE_NUM                                  AS line_no,
    LTRIM(RTRIM(c.COR_PART_ONLY))                   AS part,
    LTRIM(RTRIM(m.PMA_DESC_3))                      AS description,
    LTRIM(RTRIM(m.PMA_COMMODITY_CODE))              AS commodity,
    LTRIM(RTRIM(m.PMA_ANAL_FIELD5))                 AS origin,
    CASE WHEN ISNULL(p.SPCK_QTY_DESPATCHED, 0) > 0 THEN p.SPCK_QTY_DESPATCHED
         WHEN ISNULL(p.SPCK_QTY_CONFIRMED, 0) > 0 THEN p.SPCK_QTY_CONFIRMED
         ELSE p.SPCK_QTY END                        AS qty,
    m.PMA_WEIGHT                                    AS weight_per,
    LTRIM(RTRIM(c.COR_CURRENCY))                    AS currency,
    c.COR_FOREIGN_PRICE                             AS unit_price,
    c.COR_FORN_PRI_PER                              AS price_per,
    LTRIM(RTRIM(c.COR_CUSTOMER_CODE))               AS customer,
    LTRIM(RTRIM(u.CUS_INV_NAME))                    AS customer_name,
    CONVERT(varchar(10), p.SPCK_CREATED, 23)        AS pick_date,
    p.SPCK_STATUS                                   AS pick_status,
    m.PMA_ANAL_FIELD1 AS mat_metal, m.PMA_ANAL_FIELD2 AS mat_joinery, m.PMA_ANAL_FIELD3 AS mat_acrylic,
    d.NAME AS del_name, d.ADD1 AS del_1, d.ADD2 AS del_2, d.ADD3 AS del_3, d.ADD4 AS del_4,
    d.POSTCODE AS del_postcode, d.COUNTRY AS del_country,
    u.CUS_INV_NAME AS inv_name, u.CUS_INV_ADD_1 AS inv_1, u.CUS_INV_ADD_2 AS inv_2, u.CUS_INV_ADD_3 AS inv_3,
    u.CUS_INV_ADD_4 AS inv_4, u.CUS_INV_POSTCODE AS inv_postcode, u.CUS_INV_COUNTRY AS inv_country,
    LTRIM(RTRIM(u.CUS_VAT_NUMBER))                  AS vat_no,
    LTRIM(RTRIM(u.CUS_DEL_TERMS))                   AS incoterms
FROM dbo.SO_PICKNOTE p
JOIN dbo.COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE
LEFT JOIN dbo.PMA_TBL m ON m.PMA_PART_ONLY = c.COR_PART_ONLY AND m.PMA_PART_REV = c.COR_PART_REV
LEFT JOIN dbo.CUS_TBL u ON u.CUS_CODE COLLATE DATABASE_DEFAULT = c.COR_CUSTOMER_CODE COLLATE DATABASE_DEFAULT
LEFT JOIN dbo.CORDEL d ON d.OUR COLLATE DATABASE_DEFAULT = c.COR_OUR_NUMBER COLLATE DATABASE_DEFAULT
WHERE p.SPCK_NUMBER IN (/*PICKS*/)
ORDER BY p.SPCK_NUMBER, c.COR_LINE_NUM;
