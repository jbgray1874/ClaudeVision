-- daily_sales_view_definitions.sql - READ-ONLY. Prints how the three Access views behind the Daily Sales &
-- Invoice Report work out their figures, so the X3 version uses the same rules (29 Nov 2026):
--   * OS Value: quantity x which price, and is a EUR order's value in pounds or euros?
--   * Account Manager: which field on the customer (or order) gives the label the Summary adds up by?
--   * Adjusted Nett (the Invoiced tab's NET Value): what is adjusted, compared with Nett?
--   * Del Status: what makes a line 'DNI' / 'IN PROGRESS'? Del Year / Del Month: which date?
-- Run in SSMS against SDILive with Results to Text (Query > Results To > Results to Text), and set
-- Tools > Options > Query Results > Results to Text > Maximum characters = 8192, or the text is cut short.
-- Save the result as  daily_sales_view_definitions.txt  - it holds no customer data, only the view code.
USE SDILive;
SELECT 'UDEF_AOI_OUTSTANDING_SALES_ORDERS_V2' AS view_name,
       OBJECT_DEFINITION(OBJECT_ID('dbo.UDEF_AOI_OUTSTANDING_SALES_ORDERS_V2')) AS definition
UNION ALL
SELECT 'UDEF_SALES_HISTORY_VIEW_V2', OBJECT_DEFINITION(OBJECT_ID('dbo.UDEF_SALES_HISTORY_VIEW_V2'))
UNION ALL
SELECT 'UDEF_DNI', OBJECT_DEFINITION(OBJECT_ID('dbo.UDEF_DNI'));
