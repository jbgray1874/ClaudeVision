-- daily_sales_access.sql - the four tabs of the Daily Sales & Invoice Report, read from SDILive exactly as the
-- spreadsheet's Power Query reads them (29 Nov 2026). READ-ONLY: SELECTs only. daily_sales.py runs each "TAB:"
-- block in turn and puts its own year in place of @YEAR (the spreadsheet has 2026 typed into two of them).
-- Every Access document number the spreadsheet shows is kept: SO Number, Inv No, Order No / Order Number
-- (the customer's PO), PO Number, WO Number / WO Num, Project.

-- TAB: OS Orders
SELECT [Sales Year], [Sales Month], [Account Manager], [Cus Code], [Customer Name], [OS Value], [SO Number],
       [Order Qty], [Assigned], [Curr], [Order Number], [Part Code], [Description], [Project code], [WO Num],
       [Booked in], [Stock level], [Allocated], [Qty Delivered], [Balance],
       CAST([Customer Date] AS date) AS [Customer Date], [Del Status]
FROM dbo.UDEF_AOI_OUTSTANDING_SALES_ORDERS_V2;

-- TAB: Invoiced
SELECT [Period month] AS [Period], [Account Manager], [Cuscode] AS [Cus Code], [Customer name] AS [Customer Name],
       [Adjusted Nett] AS [NET Value], [Type], [Reference] AS [Inv No], [Part code] AS [Part Code], [SO Number],
       [Order no] AS [Order No], CAST([Date] AS date) AS [Date]
FROM dbo.UDEF_SALES_HISTORY_VIEW_V2
WHERE [Period year] = 'C' AND [Year] = @YEAR;

-- TAB: DNI
SELECT [Del Year], [Del Month], [Account Manager], [Cus Code], [Customer Name], [OS Value], [SO Number],
       [Order Number] AS [PO No], [Proc Code], [Part Code], [Order Qty], [Qty Delivered], [Qty Invoiced], [Balance],
       [Description], [Project code], [Customer Date], [OS Curr], [Del Status]
FROM dbo.UDEF_DNI
WHERE [Del Status] = 'DNI';

-- TAB: POR_TBL
SELECT POR_SO_NO AS [SO Number], POR_PROJECT AS [Project Number], POR_NUMBER AS [PO Number],
       POR_COST_WO AS [WO Number], CAST(POR_CREATED AS date) AS POR_CREATED,
       CAST(POR_DUE_DATE AS date) AS POR_DUE_DATE, POR_PART_ONLY, POR_C1, POR_C2, POR_VAL,
       POR_SUP_CODE AS [Supplier Code], POR_QTY_ORDERED, POR_QTY_DELIVERED,
       CAST(POR_ORDER_DATE AS date) AS POR_ORDER_DATE, POR_QTY_INVOICED, POR_CURR_CODE, POR_FORN_PRICE,
       POR_UOO_QTY_DELIVERED
FROM dbo.POR_TBL
WHERE CAST(POR_ORDER_DATE AS date) > DATEFROMPARTS(@YEAR, 1, 1);

-- TAB: XREF
-- The customer cross-reference the migration loaded with (Access code -> X3 code), so each X3 customer keeps the
-- Account Manager label Access gives it, and the X3 Summary adds up by the same report lines.
SELECT LTRIM(RTRIM(ACCESS_CODE)) AS ACCESS_CODE, LTRIM(RTRIM(SAGE_CODE)) AS SAGE_CODE
FROM migration.XREF_SAGE_BPC;
