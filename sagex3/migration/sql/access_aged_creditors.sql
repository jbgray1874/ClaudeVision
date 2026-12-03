-- access_aged_creditors.sql  -  READ ONLY, changes nothing. Takes seconds to a minute.
--
-- Access aged creditors with transactions (every open supplier item, every account), as at the moment it runs.
-- One of three (access_aged_debtors / access_aged_creditors / access_stock_valuation); access_finance_reports.sql
-- runs all three at once. Results To File (Ctrl+Shift+F), tab delimited, then
--   python scripts/access_finance_reports.py <output file(s)> --out <folder>
-- makes the workbook(s) in Access's layout.
USE SDILive;
GO
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS [check], CONVERT(varchar(19), GETDATE(), 120) AS value;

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
