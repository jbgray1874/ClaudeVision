-- account_products.sql (24 Dec 2026, CSQ-51): every product the account asked about has ever ordered, with its last order.
-- Read-only: one SELECT, nothing is changed. Results To File, tab delimited, saved as account_products.txt.
-- scripts/sales_text_file.py --ordered reads it, so the list of the account's products doesn't rest on the words in a name.
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
SELECT 'ORDERED' AS grid,
       LTRIM(RTRIM(COR_PART_ONLY))                  AS product,
       COUNT(*)                                     AS order_lines,
       CONVERT(char(10), MAX(COR_ORDER_DATE), 120)  AS last_ordered
FROM dbo.ASC_COR_TBL
WHERE (COR_CUSTOMER_CODE LIKE 'TIE%' OR COR_CUSTOMER_CODE LIKE 'RYO%' OR COR_CUSTOMER_CODE LIKE 'TII%')
  AND LTRIM(RTRIM(ISNULL(COR_PART_ONLY, ''))) <> ''
GROUP BY LTRIM(RTRIM(COR_PART_ONLY))
ORDER BY product;
