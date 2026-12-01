-- check_access_saves_invoice.sql - READ ONLY, changes nothing (1 Dec 2026, REP-27 / SCRUM-366).
-- James: "does Access SupplyChain save these / anything else to the Access SC database, or are we good to save them
-- down to here (K:\Logistics\Commercial Invoices)?"
-- Reference only, like the other files in this folder: it looks at Access to understand today's process. Nothing in
-- the portal reads Access.
--
-- It lists only table and column NAMES, row counts and when tables were last written - no customer, part or price data.
--   OBJECT   what dbo.UDEF_COMMERCIAL_INVOICE is (a view stores nothing) and the tables it reads
--   COLUMN   every table or view with a column named like the report's options: EORI, pallets, shipped by, raised
--            by, Incoterms, commercial invoice - with its row count
--   TABLE    tables named like a commercial invoice, a report log, a print log or an audit
--   WRITTEN  of the tables above, when each was last written (since SQL Server last started) - needs VIEW SERVER STATE;
--            if not allowed, CHECK says so and the rest still runs
--   CHECK    as at, and any part that could not be read
--
-- Best run straight after Lee prints a commercial invoice in Access: if printing saves anything, a table in WRITTEN
-- shows a "last written" time within a minute or two of it.
--
-- Run in SSMS against SDILive, Results To File (tab delimited), saved as check_access_saves_invoice.txt.
USE SDILive;
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'CHECK' AS grid, 'as at' AS item, CONVERT(varchar(19), GETDATE(), 120) AS value;

-- OBJECT: the report's source, and what it reads
BEGIN TRY
    SELECT 'OBJECT' AS grid, o.name AS object_name, o.type_desc, CONVERT(varchar(19), o.modify_date, 120) AS modified,
           ISNULL(r.referenced_schema_name + '.', '') + r.referenced_entity_name AS reads_from
    FROM sys.objects o
    LEFT JOIN sys.sql_expression_dependencies r ON r.referencing_id = o.object_id
    WHERE o.name LIKE 'UDEF_COMMERCIAL%'
    ORDER BY o.name, reads_from;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'OBJECT not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- COLUMN: where the report's options could be kept
BEGIN TRY
    SELECT 'COLUMN' AS grid, s.name AS schema_name, o.name AS object_name, o.type_desc, c.name AS column_name,
           ty.name AS data_type,
           (SELECT SUM(p.rows) FROM sys.partitions p WHERE p.object_id = o.object_id AND p.index_id IN (0, 1)) AS table_rows
    FROM sys.columns c
    JOIN sys.objects o ON o.object_id = c.object_id
    JOIN sys.schemas s ON s.schema_id = o.schema_id
    JOIN sys.types ty ON ty.user_type_id = c.user_type_id
    WHERE o.type IN ('U', 'V')
      AND (c.name LIKE '%EORI%' OR c.name LIKE '%PALLET%' OR c.name LIKE '%SHIPPED%' OR c.name LIKE '%SHIP[_]BY%'
           OR c.name LIKE '%RAISED%' OR c.name LIKE '%INCOTERM%' OR c.name LIKE '%COMM%INV%'
           OR c.name LIKE '%COMMERCIAL%')
    ORDER BY o.type_desc, o.name, c.column_id;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'COLUMN not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- TABLE: tables that could hold a record of invoices printed
BEGIN TRY
    SELECT 'TABLE' AS grid, s.name AS schema_name, t.name AS table_name, CONVERT(varchar(19), t.create_date, 120) AS created,
           (SELECT SUM(p.rows) FROM sys.partitions p WHERE p.object_id = t.object_id AND p.index_id IN (0, 1)) AS table_rows
    FROM sys.tables t
    JOIN sys.schemas s ON s.schema_id = t.schema_id
    WHERE t.name LIKE '%COMMERCIAL%' OR t.name LIKE '%CINV%' OR t.name LIKE '%COMM[_]INV%' OR t.name LIKE '%EXPORT%INV%'
       OR t.name LIKE '%REPORT%LOG%' OR t.name LIKE '%REP[_]LOG%' OR t.name LIKE '%PRINT%' OR t.name LIKE '%AUDIT%'
       OR t.name LIKE '%REPORT%HIST%'
    ORDER BY t.name;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'TABLE not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;

-- WRITTEN: when those tables (and the ones with option-like columns) were last written
BEGIN TRY
    SELECT 'WRITTEN' AS grid, s.name AS schema_name, t.name AS table_name,
           CONVERT(varchar(19), MAX(u.last_user_update), 120) AS last_written,
           (SELECT CONVERT(varchar(19), sqlserver_start_time, 120) FROM sys.dm_os_sys_info) AS sql_started
    FROM sys.tables t
    JOIN sys.schemas s ON s.schema_id = t.schema_id
    LEFT JOIN sys.dm_db_index_usage_stats u ON u.object_id = t.object_id AND u.database_id = DB_ID()
    WHERE t.name LIKE '%COMMERCIAL%' OR t.name LIKE '%CINV%' OR t.name LIKE '%COMM[_]INV%' OR t.name LIKE '%EXPORT%INV%'
       OR t.name LIKE '%REPORT%LOG%' OR t.name LIKE '%REP[_]LOG%' OR t.name LIKE '%PRINT%' OR t.name LIKE '%AUDIT%'
       OR t.name LIKE '%REPORT%HIST%'
       OR EXISTS (SELECT 1 FROM sys.columns c WHERE c.object_id = t.object_id
                  AND (c.name LIKE '%EORI%' OR c.name LIKE '%PALLET%' OR c.name LIKE '%SHIPPED%' OR c.name LIKE '%SHIP[_]BY%'
                       OR c.name LIKE '%RAISED%' OR c.name LIKE '%INCOTERM%' OR c.name LIKE '%COMM%INV%'
                       OR c.name LIKE '%COMMERCIAL%'))
    GROUP BY s.name, t.name
    ORDER BY MAX(u.last_user_update) DESC;
END TRY
BEGIN CATCH
    SELECT 'CHECK' AS grid, 'WRITTEN not read' AS item, ERROR_MESSAGE() AS value;
END CATCH;
