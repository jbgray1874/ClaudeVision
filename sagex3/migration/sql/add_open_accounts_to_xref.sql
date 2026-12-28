-- add_open_accounts_to_xref.sql  -  changes ONLY our own migration tables (migration.XREF_SAGE_BPC / XREF_SAGE_BPS)
--
-- 7 Dec (James: "we cannot leave rows out"; runbook rule 1f). Run AFTER scripts 1 (add_new_accounts_to_xref.sql)
-- and 1b (add_new_accounts_2026-11-18.sql), BEFORE views_v2.sql and the extracts.
--
-- Every Access customer or supplier with ANYTHING OPEN - an open sales / purchase order line, or an open sales /
-- purchase ledger item - that has no Sage code yet gets one, so the extract drops no row for want of an account.
-- Those two scripts are fixed lists (27 Oct, 18 Nov): accounts opened since, and the ones left out on purpose then
-- (intercompany, ledger, staff expense accounts), had no code, so their orders and items were dropped (117 rows on
-- 2 Dec). Nothing is left out on purpose any more: their rows load and are flagged for Finance.
--
-- The code follows the 18 Nov rule (build_customers_to_add.py / build_new_suppliers.py): the first three letters of
-- the name (a leading 'THE ' dropped, letters A-Z only, padded with X; the Access code's letters if there is no name)
-- and the first free number - from 100 for a customer, from 500 for a supplier (8 Dec: every SDI Mig supplier is
-- 5xx and every customer 1xx, and both share one code list in X3) - never a code either cross-reference holds.
--
-- 28 Dec (Claire): Access's EBA02 and EBA02PL shared EBA500. A supplier holds one tax rule and the two need different ones
-- (EBA02 delivers from Poland to the UK, EBA02PL charges Polish VAT), so EBA02PL gets its own code, EBA501. Our table only.
--
-- SAFE TO RE-RUN: insert-only apart from that one row, which changes once; an account already in the cross-reference is
-- otherwise never touched (0 / 0 on a re-run).
-- Explicit transaction and COMMIT (4 Nov: an implicit transaction rolled back when the tab closed).
-- Results To Grid is fine: the last grid lists every account added, with its new code - send it back.
USE SDILive;
GO
SET NOCOUNT ON;
SET IMPLICIT_TRANSACTIONS OFF;
SET XACT_ABORT ON;

-- EBA02PL: its own code (first, so that no new account can be given EBA501)
BEGIN TRANSACTION;
UPDATE x SET SAGE_CODE = 'EBA501'
FROM migration.XREF_SAGE_BPS x
WHERE LTRIM(RTRIM(x.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = 'EBA02PL'
  AND LTRIM(RTRIM(x.SAGE_CODE)) COLLATE DATABASE_DEFAULT = 'EBA500'
  AND NOT EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPS y WHERE LTRIM(RTRIM(y.SAGE_CODE)) COLLATE DATABASE_DEFAULT = 'EBA501');
COMMIT TRANSACTION;
SELECT 'EBA CODES' AS [check], LTRIM(RTRIM(ACCESS_CODE)) AS access_code, LTRIM(RTRIM(SAGE_CODE)) AS sage_code, 'EBA02 = EBA500, EBA02PL = EBA501' AS expected
FROM migration.XREF_SAGE_BPS
WHERE LTRIM(RTRIM(ACCESS_CODE)) COLLATE DATABASE_DEFAULT IN ('EBA02', 'EBA02PL');

IF OBJECT_ID('tempdb..#need') IS NOT NULL DROP TABLE #need;
CREATE TABLE #need (
    kind        char(1)       COLLATE DATABASE_DEFAULT NOT NULL,      -- C customer, S supplier
    access_code varchar(40)   COLLATE DATABASE_DEFAULT NOT NULL,
    name        nvarchar(100) COLLATE DATABASE_DEFAULT NULL,
    why         varchar(40)   COLLATE DATABASE_DEFAULT NOT NULL,
    sage_code   varchar(10)   COLLATE DATABASE_DEFAULT NULL);

-- customers with anything open and no Sage code (the same 'open' rules as views_v2.sql / extract_transactions.sql)
INSERT INTO #need (kind, access_code, name, why)
SELECT 'C', o.code, MAX(LEFT(LTRIM(RTRIM(a.CUNAME)), 100)), MIN(o.why)
FROM (
    SELECT LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT AS code, 'open sales order line' AS why
    FROM dbo.ASC_COR_TBL c
    WHERE c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) > 0
      AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
      AND LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) <> ''
    UNION ALL
    SELECT LTRIM(RTRIM(t.ST_COPYCUST)) COLLATE DATABASE_DEFAULT, 'open sales ledger item'
    FROM dbo.SL_TRANSACTIONS t
    WHERE t.ST_UNALLOCATED <> 0 AND LTRIM(RTRIM(ISNULL(t.ST_COPYCUST, ''))) <> ''
) o
LEFT JOIN dbo.SL_ACCOUNTS a ON LTRIM(RTRIM(a.CUCODE)) COLLATE DATABASE_DEFAULT = o.code
WHERE NOT EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPC x
                  WHERE LTRIM(RTRIM(x.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = o.code)
GROUP BY o.code;

-- suppliers, the same
INSERT INTO #need (kind, access_code, name, why)
SELECT 'S', o.code, MAX(LEFT(LTRIM(RTRIM(a.SUNAME)), 100)), MIN(o.why)
FROM (
    SELECT LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT AS code, 'open purchase order line' AS why
    FROM dbo.ASC_POR_TBL p
    WHERE p.POR_QTY_ORDERED - ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) > 0
      AND LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, ''))) <> ''
    UNION ALL
    SELECT LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT, 'open purchase ledger item'
    FROM dbo.PL_TRANSACTIONS t
    WHERE t.PT_UNALLOCATED <> 0 AND LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))) <> ''
) o
LEFT JOIN dbo.PL_ACCOUNTS a ON LTRIM(RTRIM(a.SUCODE)) COLLATE DATABASE_DEFAULT = o.code
WHERE NOT EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPS x
                  WHERE LTRIM(RTRIM(x.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = o.code)
GROUP BY o.code;

-- a code for each: three letters of the name + the first free number from 100
DECLARE @k char(1), @code varchar(40), @name nvarchar(100), @src nvarchar(100), @b varchar(3), @i int,
        @ch nchar(1), @n int, @new varchar(10);
DECLARE acc CURSOR LOCAL FAST_FORWARD FOR SELECT kind, access_code, name FROM #need ORDER BY kind, access_code;
OPEN acc;
FETCH NEXT FROM acc INTO @k, @code, @name;
WHILE @@FETCH_STATUS = 0
BEGIN
    SET @src = UPPER(LTRIM(RTRIM(ISNULL(NULLIF(LTRIM(RTRIM(@name)), N''), @code))));
    IF LEFT(@src, 4) = N'THE ' SET @src = SUBSTRING(@src, 5, 100);
    SET @b = '';
    SET @i = 1;
    WHILE @i <= LEN(@src) AND LEN(@b) < 3
    BEGIN
        SET @ch = SUBSTRING(@src, @i, 1);
        IF UNICODE(@ch) BETWEEN 65 AND 90 SET @b = @b + CAST(@ch AS char(1));
        SET @i = @i + 1;
    END;
    SET @b = LEFT(@b + 'XXX', 3);
    SET @n = CASE WHEN @k = 'S' THEN 500 ELSE 100 END;   -- 8 Dec: suppliers are 5xx, customers 1xx (one code list in X3)
    SET @new = @b + CAST(@n AS varchar(7));
    WHILE EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPC x WHERE LTRIM(RTRIM(x.SAGE_CODE)) COLLATE DATABASE_DEFAULT = @new)
       OR EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPS x WHERE LTRIM(RTRIM(x.SAGE_CODE)) COLLATE DATABASE_DEFAULT = @new)
       OR EXISTS (SELECT 1 FROM #need d WHERE d.sage_code = @new)
    BEGIN
        SET @n = @n + 1;
        SET @new = @b + CAST(@n AS varchar(7));
    END;
    UPDATE #need SET sage_code = @new WHERE kind = @k AND access_code = @code;
    FETCH NEXT FROM acc INTO @k, @code, @name;
END;
CLOSE acc;
DEALLOCATE acc;

BEGIN TRANSACTION;
INSERT INTO migration.XREF_SAGE_BPC (ACCESS_CODE, SAGE_CODE, ACCESS_NAME, SAGE_NAME, MATCHED_BY)
SELECT d.access_code, d.sage_code, d.name, d.name, 'new account'
FROM #need d
WHERE d.kind = 'C'
  AND NOT EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPC x
                  WHERE LTRIM(RTRIM(x.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = d.access_code);
DECLARE @c int = @@ROWCOUNT;

INSERT INTO migration.XREF_SAGE_BPS (ACCESS_CODE, SAGE_CODE, ACCESS_NAME, SAGE_NAME, MATCHED_BY)
SELECT d.access_code, d.sage_code, d.name, d.name, 'new account'
FROM #need d
WHERE d.kind = 'S'
  AND NOT EXISTS (SELECT 1 FROM migration.XREF_SAGE_BPS x
                  WHERE LTRIM(RTRIM(x.ACCESS_CODE)) COLLATE DATABASE_DEFAULT = d.access_code);
DECLARE @s int = @@ROWCOUNT;

COMMIT TRANSACTION;
SELECT 'ADDED' AS [check], @c AS customers_added, @s AS suppliers_added,
       'every account with anything open now has a code; 0 / 0 on a re-run' AS expected;
GO

-- after the commit, from the tables themselves
SELECT 'ADDED ACCOUNTS' AS grid, CASE d.kind WHEN 'C' THEN 'customer' ELSE 'supplier' END AS account_type,
       d.access_code, d.sage_code, d.name, d.why
FROM #need d
ORDER BY d.kind, d.access_code;
SELECT 'AFTER COMMIT' AS [check],
       (SELECT COUNT(*) FROM migration.XREF_SAGE_BPC) AS customers_in_xref,
       (SELECT COUNT(*) FROM migration.XREF_SAGE_BPS) AS suppliers_in_xref;
GO
