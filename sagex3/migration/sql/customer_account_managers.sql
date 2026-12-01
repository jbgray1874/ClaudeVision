-- customer_account_managers.sql - READ ONLY, changes nothing (1 Dec 2026, data action MIG-AM).
-- James: "a list from Access Supply Chain of Customers and how they are attached to Account Managers. We will need
-- to map these to Sage X3." In X3 an account manager is the customer's sales rep; the reports add up by it.
--
-- Access has two places that tie a customer to an account manager, and this lists both:
--   CRM     the CRM account view (dbo.AA_CRM_ACCOUNT_VIEW): every column, one row per account - its account manager /
--           analysis field (e.g. "Other - N. Garrish"), status and the rest
--   LABEL   the "Account Manager" label the sales views give each customer - the label the Daily Sales report adds
--           up by: per customer and label, how many invoice lines (and when) and open order lines carry it
-- plus
--   COLUMN  the CRM view's columns, so its rows can be read by name
--   XREF    the migration's cross-reference, Access customer code -> Sage X3 customer code (migration.XREF_SAGE_BPC)
--   CHECK   as at, and any part that could not be read (with SQL Server's message) - the other parts still run
-- 1 Dec, first run: the CRM part stopped on "Target string size is too small to represent the XML instance" (an XML
-- column). XML, binary and image columns are now left out, and text is cut to 400 characters after converting.
--
-- Run in SSMS against SDILive, Results To File (tab delimited), saved as customer_account_managers.txt.
-- scripts/build_account_manager_map.py turns it into the mapping workbook. The output holds customer names: it is
-- not for git.
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS item, CONVERT(varchar(19), GETDATE(), 120) AS value;

DECLARE @sql nvarchar(max), @cols nvarchar(max);

-- COLUMN and CRM: the CRM account view, every column, text cleaned of tabs and line breaks
BEGIN TRY
    IF OBJECT_ID('dbo.AA_CRM_ACCOUNT_VIEW') IS NULL
        SELECT 'CHECK' AS grid, 'missing' AS item, 'dbo.AA_CRM_ACCOUNT_VIEW' AS value;
    ELSE
    BEGIN
        SELECT 'COLUMN' AS grid, 'CRM' AS label, c.column_id, c.name AS [column]
        FROM sys.columns c JOIN sys.types ty ON ty.user_type_id = c.user_type_id
        WHERE c.object_id = OBJECT_ID('dbo.AA_CRM_ACCOUNT_VIEW')
          AND ty.name NOT IN ('xml', 'image', 'varbinary', 'binary', 'timestamp', 'sql_variant', 'geography', 'geometry', 'hierarchyid')
        ORDER BY c.column_id;
        SET @cols = STUFF((
            SELECT N', LEFT(LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(CONVERT(nvarchar(max), v.' + QUOTENAME(c.name)
                   + N'), CHAR(9), N'' ''), CHAR(13), N'' ''), CHAR(10), N'' ''))), 400) AS ' + QUOTENAME(c.name)
            FROM sys.columns c JOIN sys.types ty ON ty.user_type_id = c.user_type_id
            WHERE c.object_id = OBJECT_ID('dbo.AA_CRM_ACCOUNT_VIEW')
              AND ty.name NOT IN ('xml', 'image', 'varbinary', 'binary', 'timestamp', 'sql_variant', 'geography', 'geometry', 'hierarchyid')
            ORDER BY c.column_id
            FOR XML PATH(''), TYPE).value('.', 'nvarchar(max)'), 1, 2, N'');
        SET @sql = N'SELECT ''CRM'' AS grid, ' + @cols + N' FROM dbo.AA_CRM_ACCOUNT_VIEW v;';
        EXEC sp_executesql @sql;
    END
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'CRM not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- LABEL: the sales views' Account Manager label per customer
BEGIN TRY
    SET @sql = N'
    SELECT ''LABEL'' AS grid, ''invoiced'' AS source, LTRIM(RTRIM([Cuscode])) AS access_code,
           LTRIM(RTRIM([Account Manager])) AS account_manager, COUNT(*) AS lines,
           SUM(CASE WHEN [Date] >= DATEADD(month, -24, GETDATE()) THEN 1 ELSE 0 END) AS lines_24_months,
           CONVERT(varchar(10), MIN(CAST([Date] AS date)), 23) AS first_date,
           CONVERT(varchar(10), MAX(CAST([Date] AS date)), 23) AS last_date,
           MAX(LTRIM(RTRIM([Customer name]))) AS customer_name
    FROM dbo.UDEF_SALES_HISTORY_VIEW_V2
    GROUP BY LTRIM(RTRIM([Cuscode])), LTRIM(RTRIM([Account Manager]));';
    EXEC sp_executesql @sql;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'LABEL invoiced not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

BEGIN TRY
    SET @sql = N'
    SELECT ''LABEL'' AS grid, ''open orders'' AS source, LTRIM(RTRIM([Cus Code])) AS access_code,
           LTRIM(RTRIM([Account Manager])) AS account_manager, COUNT(*) AS lines, COUNT(*) AS lines_24_months,
           '''' AS first_date, '''' AS last_date, MAX(LTRIM(RTRIM([Customer Name]))) AS customer_name
    FROM dbo.UDEF_AOI_OUTSTANDING_SALES_ORDERS_V2
    GROUP BY LTRIM(RTRIM([Cus Code])), LTRIM(RTRIM([Account Manager]));';
    EXEC sp_executesql @sql;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'LABEL open orders not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- XREF: Access customer code -> Sage X3 customer code
BEGIN TRY
    SET @sql = N'SELECT ''XREF'' AS grid, LTRIM(RTRIM(ACCESS_CODE)) AS access_code, LTRIM(RTRIM(SAGE_CODE)) AS x3_code
                 FROM migration.XREF_SAGE_BPC;';
    EXEC sp_executesql @sql;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'XREF not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;
