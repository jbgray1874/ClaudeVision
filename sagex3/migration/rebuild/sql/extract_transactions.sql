-- 9 Dec (Ethan, Run 7: a PO line open for 0.00001 EA): an order line is open when at least 0.001 is left to
-- deliver / receive. Less is a rounding remainder Access left on a line delivered or received in full.
-- extract_transactions.sql  -  READ ONLY, changes nothing.
--
-- The live opening transactions for the six YA004 files, in one run, each grid labelled:
--   CHECK   new accounts in the cross-reference, rows whose account has no Sage code (7 Dec: in the extract on
--           the Access code, no longer dropped) and rows with a blank part / account code (not in the extract).
--           Every one must read 0 - the build and the rules check STOP otherwise (runbook 1f, section 9)
--   DROPPED each such row (account, reference, amount as held in Access), named one by one
--   AGEDDR  Access aged debtors with transactions: every open customer item, every account (3 Dec)
--   AGEDCR  Access aged creditors with transactions: every open supplier item, every account (3 Dec)
--   STOCKVAL Access stock valuation by warehouse: lots, quantity, material / labour / overhead / other / full
--   NLTABLES table names that look like a nominal ledger, to find the trial balance (names only)
--   TOTALS  control totals for the reconciliation: items and GBP per ledger, stock lots and value
--   SOH     open sales orders       -> YA004SOHPJ     (migration.vw_SOH_V2)
--   POH     open purchase orders    -> YA004POH       (migration.vw_POH_V2)
--   SMR     opening stock           -> YA004SMR       (migration.vw_SMR_V2)
--   BICX    customer open items     -> YA004BICY      (migration.vw_BICX_V2)
--   BISX    supplier open items     -> YA004BISY      (migration.vw_BISX_V2)
--   WOR     open works orders       -> YA004MFG       (ASC_WOR_TBL, as works_orders_extract.sql)
--
-- Before it, on the same morning (each changes only our own migration objects):
--   1. sql/add_new_accounts_to_xref.sql   - the 86 + 83 accounts added on 27 Oct (insert-only since 3 Dec)
--   1b. sql/add_new_accounts_2026-11-18.sql - the 32 + 35 accounts added on 18 Nov (CHECK 'new ... accounts'
--       below then reads 118 / 118; on 2 Dec it read 86 / 83 because script 1 had deleted them)
--   1c. sql/add_open_accounts_to_xref.sql - 7 Dec: a code for EVERY account with anything open (rule 1f)
--   2. sql/views_v2.sql                   - the views this reads, current definitions (7 Dec: drop no row)
--   then rebuild/sql/extract_accounts.sql (the customer / supplier files, new accounts included),
--   extract_products.sql, extract_routes.sql, and this
-- Every extract is taken from live data on the day of the run (runbook, rule 1).
--
-- Results To File, tab delimited, ONE file: <run>/extract/extract_transactions.txt.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value
UNION ALL
SELECT 'CHECK', 'new customer accounts in the cross-reference', CAST(COUNT(*) AS varchar(19))
FROM migration.XREF_SAGE_BPC WHERE MATCHED_BY = 'new account'
UNION ALL
SELECT 'CHECK', 'new supplier accounts in the cross-reference', CAST(COUNT(*) AS varchar(19))
FROM migration.XREF_SAGE_BPS WHERE MATCHED_BY = 'new account'
UNION ALL
SELECT 'CHECK', 'SOH lines with no Sage account (in the extract on the Access code)', CAST(COUNT(*) AS varchar(19))
FROM dbo.ASC_COR_TBL c
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT
WHERE c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001
  AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) <> '' AND xc.SAGE_CODE IS NULL
UNION ALL
SELECT 'CHECK', 'POH lines with no Sage account (in the extract on the Access code)', CAST(COUNT(*) AS varchar(19))
FROM dbo.ASC_POR_TBL p
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT
WHERE p.POR_QTY_ORDERED - ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) >= 0.001
  AND LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, ''))) <> '' AND xs.SAGE_CODE IS NULL
UNION ALL
SELECT 'CHECK', 'BICX items with no Sage account (in the extract on the Access code)', CAST(COUNT(*) AS varchar(19))
FROM dbo.SL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(t.ST_COPYCUST)) COLLATE DATABASE_DEFAULT
WHERE t.ST_UNALLOCATED <> 0 AND LTRIM(RTRIM(ISNULL(t.ST_COPYCUST, ''))) <> '' AND xc.SAGE_CODE IS NULL
UNION ALL
SELECT 'CHECK', 'BISX items with no Sage account (in the extract on the Access code)', CAST(COUNT(*) AS varchar(19))
FROM dbo.PL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT
WHERE t.PT_UNALLOCATED <> 0 AND LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))) <> '' AND xs.SAGE_CODE IS NULL
-- 7 Dec (rule 1f): the views leave out a line with a blank part or account code - counted here, never silently
UNION ALL
SELECT 'CHECK', 'SOH lines with no part code - not in the extract', CAST(COUNT(*) AS varchar(19))
FROM dbo.ASC_COR_TBL c
WHERE c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001
  AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND LTRIM(RTRIM(ISNULL(c.COR_PART_ONLY, ''))) = ''
UNION ALL
SELECT 'CHECK', 'SOH lines with no customer code - not in the extract', CAST(COUNT(*) AS varchar(19))
FROM dbo.ASC_COR_TBL c
WHERE c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001
  AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) = ''
UNION ALL
SELECT 'CHECK', 'POH lines with no part code - not in the extract', CAST(COUNT(*) AS varchar(19))
FROM dbo.ASC_POR_TBL p
WHERE p.POR_QTY_ORDERED - ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) >= 0.001
  AND LTRIM(RTRIM(ISNULL(p.POR_PART_ONLY, ''))) = ''
UNION ALL
SELECT 'CHECK', 'POH lines with no supplier code - not in the extract', CAST(COUNT(*) AS varchar(19))
FROM dbo.ASC_POR_TBL p
WHERE p.POR_QTY_ORDERED - ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) >= 0.001
  AND LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, ''))) = ''
UNION ALL
SELECT 'CHECK', 'BICX items with no customer code - not in the extract', CAST(COUNT(*) AS varchar(19))
FROM dbo.SL_TRANSACTIONS t
WHERE t.ST_UNALLOCATED <> 0 AND LTRIM(RTRIM(ISNULL(t.ST_COPYCUST, ''))) = ''
UNION ALL
SELECT 'CHECK', 'BISX items with no supplier code - not in the extract', CAST(COUNT(*) AS varchar(19))
FROM dbo.PL_TRANSACTIONS t
WHERE t.PT_UNALLOCATED <> 0 AND LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))) = ''
UNION ALL
-- for information: closed in Access (status C) with quantity still outstanding - not open, so not loaded
SELECT 'CHECK', 'SOH lines completed in Access (status C) with quantity outstanding - closed, for information',
       CAST(COUNT(*) AS varchar(19))
FROM dbo.ASC_COR_TBL c
WHERE c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001 AND ISNULL(c.COR_ORDER_STATUS, '') = 'C';

-- DROPPED (3 Dec): every row counted above, one by one, so the reconciliation walk from Access's aged reports to
-- what's loaded names each account and amount. 7 Dec (rule 1f): it should be EMPTY - every account with anything
-- open has a code (add_open_accounts_to_xref.sql), and a row with no code now comes through on its Access code
-- instead of being dropped. On 2 Dec it held 117 rows: the 18 Nov accounts, which script 1 had removed from the
-- cross-reference, and the accounts then left out on purpose. Amounts are as held in Access.
SELECT 'DROPPED' AS grid, 'customer item' AS what, LTRIM(RTRIM(t.ST_COPYCUST)) COLLATE DATABASE_DEFAULT AS access_account,
       LTRIM(RTRIM(ISNULL(t.ST_TRANTYPE, ''))) COLLATE DATABASE_DEFAULT AS tran_type,
       LTRIM(RTRIM(ISNULL(t.ST_HEADER_REF, ''))) COLLATE DATABASE_DEFAULT AS item_reference,
       CONVERT(varchar(8), t.ST_DATE, 112) AS item_date, CAST(t.ST_UNALLOCATED AS decimal(18, 2)) AS amount_or_qty,
       LTRIM(RTRIM(ISNULL(t.ST_CURRENCYCODE, ''))) COLLATE DATABASE_DEFAULT AS currency
FROM dbo.SL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(t.ST_COPYCUST)) COLLATE DATABASE_DEFAULT
WHERE t.ST_UNALLOCATED <> 0 AND LTRIM(RTRIM(ISNULL(t.ST_COPYCUST, ''))) <> '' AND xc.SAGE_CODE IS NULL
UNION ALL
SELECT 'DROPPED', 'supplier item', LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT,
       LTRIM(RTRIM(ISNULL(t.PT_TRANTYPE, ''))) COLLATE DATABASE_DEFAULT,
       LTRIM(RTRIM(ISNULL(t.PT_HEADER_REF, ''))) COLLATE DATABASE_DEFAULT, CONVERT(varchar(8), t.PT_DATE, 112),
       CAST(t.PT_UNALLOCATED AS decimal(18, 2)), LTRIM(RTRIM(ISNULL(t.PT_CURRENCYCODE, ''))) COLLATE DATABASE_DEFAULT
FROM dbo.PL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT
WHERE t.PT_UNALLOCATED <> 0 AND LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))) <> '' AND xs.SAGE_CODE IS NULL
UNION ALL
SELECT 'DROPPED', 'SO line (qty outstanding)', LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT,
       CAST(ISNULL(c.COR_ORDER_STATUS, '') AS varchar(10)) COLLATE DATABASE_DEFAULT,
       CAST(LTRIM(RTRIM(c.COR_OUR_NUMBER)) AS varchar(20)) COLLATE DATABASE_DEFAULT + '/' + CAST(c.COR_LINE_NUM AS varchar(10)), '',
       CAST(c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) AS decimal(18, 2)), ''
FROM dbo.ASC_COR_TBL c
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT
WHERE c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001
  AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) <> '' AND xc.SAGE_CODE IS NULL
UNION ALL
SELECT 'DROPPED', 'PO line (qty outstanding)', LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT, '',
       LTRIM(RTRIM(CAST(p.POR_NUMBER AS varchar(20)))) + '/' + CAST(p.POR_LINE_NO AS varchar(10)), '',
       CAST(p.POR_QTY_ORDERED - ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) AS decimal(18, 2)), ''
FROM dbo.ASC_POR_TBL p
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT
WHERE p.POR_QTY_ORDERED - ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) >= 0.001
  AND LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, ''))) <> '' AND xs.SAGE_CODE IS NULL
UNION ALL
SELECT 'DROPPED', 'SO line with no part / customer code', LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) COLLATE DATABASE_DEFAULT,
       CAST(ISNULL(c.COR_ORDER_STATUS, '') AS varchar(10)) COLLATE DATABASE_DEFAULT,
       CAST(LTRIM(RTRIM(c.COR_OUR_NUMBER)) AS varchar(20)) COLLATE DATABASE_DEFAULT + '/' + CAST(c.COR_LINE_NUM AS varchar(10)), '',
       CAST(c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) AS decimal(18, 2)), ''
FROM dbo.ASC_COR_TBL c
WHERE c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001
  AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND (LTRIM(RTRIM(ISNULL(c.COR_PART_ONLY, ''))) = '' OR LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) = '')
UNION ALL
SELECT 'DROPPED', 'PO line with no part / supplier code', LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, ''))) COLLATE DATABASE_DEFAULT, '',
       LTRIM(RTRIM(CAST(p.POR_NUMBER AS varchar(20)))) + '/' + CAST(p.POR_LINE_NO AS varchar(10)), '',
       CAST(p.POR_QTY_ORDERED - ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) AS decimal(18, 2)), ''
FROM dbo.ASC_POR_TBL p
WHERE p.POR_QTY_ORDERED - ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) >= 0.001
  AND (LTRIM(RTRIM(ISNULL(p.POR_PART_ONLY, ''))) = '' OR LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, ''))) = '')
ORDER BY what, access_account;

-- 3 Dec - Finance's reports, from the same data in the same run, so there is no timing difference at all
-- (James: "can we not run these?"). Every open item in Access, on every account (with or without a Sage
-- account), with its Sage code where it has one: the Access aged debtors / creditors "with transactions".
-- Amounts as held in Access: amount_gbp = ST / PT_UNALLOCATED (the GBP the views load), amount_currency =
-- ST / PT_CURR_UNAL. Ageing is done in the reconciliation workbook from date / due.
SELECT 'AGEDDR' AS grid, LTRIM(RTRIM(ISNULL(t.ST_COPYCUST, ''))) AS access_account, ISNULL(xc.SAGE_CODE, '') AS sage_code,
       ISNULL(n.name, '') AS name, LTRIM(RTRIM(ISNULL(t.ST_TRANTYPE, ''))) AS tran_type,
       LTRIM(RTRIM(ISNULL(t.ST_HEADER_REF, ''))) AS item_reference, CAST(t.ST_PRIMARY AS varchar(20)) AS access_number,
       CONVERT(varchar(8), t.ST_DATE, 112) AS item_date, CONVERT(varchar(8), t.ST_DUEDATE, 112) AS due_date,
       LTRIM(RTRIM(ISNULL(t.ST_CURRENCYCODE, ''))) AS currency, CAST(t.ST_CURR_UNAL AS decimal(18, 2)) AS amount_currency,
       CAST(t.ST_UNALLOCATED AS decimal(18, 2)) AS amount_gbp
FROM dbo.SL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(t.ST_COPYCUST)) COLLATE DATABASE_DEFAULT
OUTER APPLY (SELECT TOP 1 LTRIM(RTRIM(a.CUNAME)) AS name FROM dbo.SL_ACCOUNTS a
             WHERE LTRIM(RTRIM(a.CUCODE)) COLLATE DATABASE_DEFAULT = LTRIM(RTRIM(t.ST_COPYCUST)) COLLATE DATABASE_DEFAULT) n
WHERE t.ST_UNALLOCATED <> 0
ORDER BY access_account, item_date;

SELECT 'AGEDCR' AS grid, LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))) AS access_account, ISNULL(xs.SAGE_CODE, '') AS sage_code,
       ISNULL(n.name, '') AS name, LTRIM(RTRIM(ISNULL(t.PT_TRANTYPE, ''))) AS tran_type,
       LTRIM(RTRIM(ISNULL(t.PT_HEADER_REF, ''))) AS item_reference, CAST(t.PT_PRIMARY AS varchar(20)) AS access_number,
       CONVERT(varchar(8), t.PT_DATE, 112) AS item_date, CONVERT(varchar(8), t.PT_DUEDATE, 112) AS due_date,
       LTRIM(RTRIM(ISNULL(t.PT_CURRENCYCODE, ''))) AS currency, CAST(t.PT_CURR_UNAL AS decimal(18, 2)) AS amount_currency,
       CAST(t.PT_UNALLOCATED AS decimal(18, 2)) AS amount_gbp
FROM dbo.PL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT
OUTER APPLY (SELECT TOP 1 LTRIM(RTRIM(a.SUNAME)) AS name FROM dbo.PL_ACCOUNTS a
             WHERE LTRIM(RTRIM(a.SUCODE)) COLLATE DATABASE_DEFAULT = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT) n
WHERE t.PT_UNALLOCATED <> 0
ORDER BY access_account, item_date;

-- The stock valuation: every lot with stock (as the SMR view), by warehouse, with the cost split. Material alone
-- is what a material-only valuation shows; full = material + labour + overhead + other, what SMR loads.
SELECT 'STOCKVAL' AS grid, LTRIM(RTRIM(ISNULL(l.LOT_WH, ''))) AS warehouse, COUNT(*) AS lots,
       COUNT(DISTINCT l.LOT_PART_ONLY) AS parts, CAST(SUM(l.LOT_PHYSICAL) AS decimal(18, 2)) AS quantity,
       CAST(SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_COST_EACH, 0)) AS decimal(18, 2)) AS material,
       CAST(SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_LAB_COST_EACH, 0)) AS decimal(18, 2)) AS labour,
       CAST(SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_OHD_COST_EA, 0)) AS decimal(18, 2)) AS overhead,
       CAST(SUM(l.LOT_PHYSICAL * ISNULL(l.LOT_OTHER_COST_EA, 0)) AS decimal(18, 2)) AS other,
       CAST(SUM(l.LOT_PHYSICAL * (ISNULL(l.LOT_COST_EACH, 0) + ISNULL(l.LOT_LAB_COST_EACH, 0)
          + ISNULL(l.LOT_OHD_COST_EA, 0) + ISNULL(l.LOT_OTHER_COST_EA, 0))) AS decimal(18, 2)) AS full_cost
FROM dbo.ASC_LOT_TBL l
WHERE l.LOT_PHYSICAL >= 0.001                -- 10 Dec: as vw_SMR_V2 (a remainder is not stock)
GROUP BY LTRIM(RTRIM(ISNULL(l.LOT_WH, '')))
ORDER BY warehouse;

-- The trial balance: Access's nominal ledger table names aren't known yet (never guessed). This lists the tables
-- whose names suggest one - names only, read from SQL Server's own catalogue - so the next extract can read
-- the debtors control, creditors control and stock balances from confirmed names.
SELECT 'NLTABLES' AS grid, TABLE_SCHEMA AS table_schema, TABLE_NAME AS table_name, TABLE_TYPE AS table_type
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_NAME LIKE 'NL[_]%' OR TABLE_NAME LIKE 'GL[_]%' OR TABLE_NAME LIKE '%NOMINAL%' OR TABLE_NAME LIKE '%LEDGER%'
   OR TABLE_NAME LIKE '%TRIAL%' OR TABLE_NAME LIKE '%BALANCE%' OR TABLE_NAME LIKE 'NOM%'
ORDER BY table_name;

SELECT 'TOTALS' AS grid, 'customer open items' AS what, COUNT(*) AS items, CAST(SUM(GBPAmount) AS decimal(18, 2)) AS gbp
FROM migration.vw_BICX_V2
UNION ALL
SELECT 'TOTALS', 'supplier open items', COUNT(*), CAST(SUM(GBPAmount) AS decimal(18, 2)) FROM migration.vw_BISX_V2
UNION ALL
SELECT 'TOTALS', 'opening stock (lots, value)', COUNT(*), CAST(SUM(REF_LOT_VALUE) AS decimal(18, 2)) FROM migration.vw_SMR_V2
UNION ALL
SELECT 'TOTALS', 'open sales order lines', COUNT(*), NULL FROM migration.vw_SOH_V2
UNION ALL
SELECT 'TOTALS', 'open purchase order lines', COUNT(*), NULL FROM migration.vw_POH_V2;

SELECT 'SOH' AS grid, * FROM migration.vw_SOH_V2 ORDER BY REF_ORDER_NUMBER, SOPLIN;   -- 7 Dec: an order's lines together
-- 2 Jan 2027 (Customer Services): the open orders that are barred. Access marks them with the order TYPE SBAR; the STATUS
-- doesn't say (225 of the 608 had a blank status). The build leaves every order on this list out of the sales order load.
SELECT DISTINCT 'SBAR' AS grid, LTRIM(RTRIM(c.COR_OUR_NUMBER)) AS order_no
FROM dbo.COR_TBL c
WHERE LTRIM(RTRIM(ISNULL(c.COR_ORDER_TYPE, ''))) = 'SBAR' AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
  AND c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001
ORDER BY order_no;
SELECT 'POH' AS grid, * FROM migration.vw_POH_V2 ORDER BY REF_ORDER_NUMBER, POPLIN;
SELECT 'SMR' AS grid, * FROM migration.vw_SMR_V2;
SELECT 'BICX' AS grid, * FROM migration.vw_BICX_V2;
SELECT 'BISX' AS grid, * FROM migration.vw_BISX_V2;

SELECT 'WOR' AS grid,
       WOR_UNIQUE,
       LTRIM(RTRIM(WOR_ORDER))        AS works_order,
       LTRIM(RTRIM(WOR_PARENT_ORDER)) AS parent_order,
       LTRIM(RTRIM(WOR_ITEM_ONLY))    AS product,
       LTRIM(RTRIM(WOR_ITEM_REV))     AS rev,
       LTRIM(RTRIM(WOR_SALORD))       AS sales_order,
       LTRIM(RTRIM(WOR_CUSTOMER))     AS customer,
       RTRIM(WOR_ORDER_TYPE)          AS order_type,
       CAST(WOR_ORIG_QTY AS decimal(18, 3))     AS orig_qty,
       CAST(WOR_AMD_QTY AS decimal(18, 3))      AS amd_qty,
       CAST(WOR_GOOD_QTY AS decimal(18, 3))     AS good_qty,
       CAST(WOR_REJECTED_QTY AS decimal(18, 3)) AS rejected_qty,
       CAST(WOR_SCRAP_QTY AS decimal(18, 3))    AS scrap_qty,
       CONVERT(varchar(8), WOR_CREATED_DATE, 112)      AS created,
       CONVERT(varchar(8), WOR_FIRST_DATE, 112)        AS first_date,
       CONVERT(varchar(8), WOR_MRP_DATE, 112)          AS mrp_date,
       CONVERT(varchar(8), WOR_DATE_SCHED, 112)        AS scheduled,
       CONVERT(varchar(8), WOR_LAST_MAT_DUE_DATE, 112) AS last_mat_due,
       CONVERT(varchar(8), WOR_DONE_DATE, 112)         AS done_date,
       RTRIM(WOR_MAT_STAT)            AS mat_stat,
       CAST(WOR_BOOKED_MAT_COST AS decimal(18, 2)) AS booked_mat,
       CAST(WOR_BOOKED_LAB_COST AS decimal(18, 2)) AS booked_lab,
       CAST(WOR_BOOKED_SC_COST AS decimal(18, 2))  AS booked_subcon,
       LTRIM(RTRIM(WOR_DEST_WH))      AS dest_wh,
       LTRIM(RTRIM(WOR_DEST_BIN))     AS dest_bin
FROM dbo.ASC_WOR_TBL
WHERE LTRIM(RTRIM(ISNULL(WOR_STATUS, ''))) = ''
ORDER BY WOR_DATE_SCHED, WOR_ORDER;
GO

-- 10 Dec (SCRUM-398, Selina's "DNI to Migrate"): every sales order line delivered more than invoiced, open or closed,
-- as access_part_invoiced_check.sql reads it (the same columns and price rule as the load). The SO load carries only
-- what's left to deliver, so these lines aren't in Sage X3 as delivered; dni_exceptions.py matches Selina's list to
-- them, and lists the rest for Finance's accrual. Read-only.
SELECT 'SODNI' AS grid, LTRIM(RTRIM(c.COR_OUR_NUMBER)) AS order_no, c.COR_LINE_NUM AS line_no,
       LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) AS access_account, ISNULL(xc.SAGE_CODE, '') AS sage_code,
       LTRIM(RTRIM(ISNULL(c.COR_PART_ONLY, ''))) AS part, CONVERT(varchar(8), c.COR_ORDER_DATE, 112) AS order_date,
       ISNULL(c.COR_ORDER_STATUS, '') AS status,
       CASE WHEN LTRIM(RTRIM(ISNULL(c.COR_CURRENCY, ''))) IN ('EUR', 'USD') THEN LTRIM(RTRIM(c.COR_CURRENCY)) ELSE 'GBP' END
           AS currency,
       CAST(ISNULL(c.COR_QTY_ORDERED, 0) AS decimal(18, 5)) AS ordered,
       CAST(ISNULL(c.COR_QTY_DELIVERED, 0) AS decimal(18, 5)) AS delivered,
       CAST(ISNULL(c.COR_QTY_INVOICED, 0) AS decimal(18, 5)) AS invoiced,
       CAST(COALESCE(
            CASE WHEN ISNULL(c.COR_DISC_PRICE, 0) <> 0
                 THEN c.COR_DISC_PRICE / NULLIF(CAST(c.COR_DISC_PRICE_PER AS decimal(18, 6)), 0) END,
            CASE WHEN ISNULL(c.COR_ORIG_PRICE, 0) <> 0
                 THEN c.COR_ORIG_PRICE / NULLIF(CAST(c.COR_ORIG_PRICE_PER AS decimal(18, 6)), 0) END,
            0) AS decimal(18, 5)) AS unit_price
FROM dbo.ASC_COR_TBL c
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT
WHERE ISNULL(c.COR_QTY_DELIVERED, 0) > ISNULL(c.COR_QTY_INVOICED, 0)
  AND ISNULL(c.COR_QTY_ORDERED, 0) > 0 AND ISNULL(c.COR_QTY_INVOICED, 0) >= 0   -- 10 Dec: a credit line (negative quantity,
                       -- credit note issued) reads as delivered > invoiced but isn't despatched-not-invoiced
ORDER BY order_no, line_no;
GO
