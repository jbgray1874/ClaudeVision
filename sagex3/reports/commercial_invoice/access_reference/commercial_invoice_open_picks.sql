-- commercial_invoice_open_picks.sql - READ ONLY. The same customer's OTHER pick notes that are picked and not yet
-- invoiced (REP-27; 1 Dec 2026). Access's commercial invoice works this way from one "From pick note number": the
-- 21 Sep sample invoice 40015356 held pick note 40015356 (17 Sep) and 40015386 (21 Sep) - the customer's picked lines
-- not yet invoiced - but not 40015315 (11 Sep, already invoiced). The portal offers these for the user to add; it
-- adds none by itself. Picked = status 3 or 4; not invoiced = ordered > invoiced (as UDEF_COMMERCIAL_INVOICE);
-- the last 90 days only, so long-forgotten lines don't crowd the list.
-- The portal puts one parameter marker per pick note in place of each PICKS marker below. (No question marks or the
-- marker itself in these comments: they would count.)
SELECT p.SPCK_NUMBER AS pick,
       MIN(CONVERT(varchar(10), p.SPCK_CREATED, 23)) AS pick_date,
       MIN(LTRIM(RTRIM(c.COR_OUR_NUMBER))) AS so,
       COUNT(*) AS lines,
       MIN(LTRIM(RTRIM(c.COR_CUSTOMER_CODE))) AS customer
FROM dbo.SO_PICKNOTE p
JOIN dbo.COR_TBL c ON c.COR_UNIQUE = p.SPCK_COR_UNIQUE
WHERE c.COR_CUSTOMER_CODE IN (SELECT c2.COR_CUSTOMER_CODE FROM dbo.SO_PICKNOTE p2
                              JOIN dbo.COR_TBL c2 ON c2.COR_UNIQUE = p2.SPCK_COR_UNIQUE
                              WHERE p2.SPCK_NUMBER IN (/*PICKS*/))
  AND p.SPCK_NUMBER NOT IN (/*PICKS*/)
  AND p.SPCK_STATUS IN (3, 4)
  AND c.COR_QTY_ORDERED > c.COR_QTY_INVOICED
  AND ISNULL(c.COR_ORDER_TYPE, '') <> 'SBAR'
  AND p.SPCK_CREATED >= DATEADD(day, -90, GETDATE())
GROUP BY p.SPCK_NUMBER
ORDER BY p.SPCK_NUMBER;
