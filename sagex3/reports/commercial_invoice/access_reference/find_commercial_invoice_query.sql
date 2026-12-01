-- find_commercial_invoice_query.sql - READ-ONLY. Finds the SQL behind Access SupplyChain's "Commercial invoice"
-- report (Report Options: From pick note number, No of Pallets, Shipped by, Raised By, EORI, Incoterms), so the
-- portal's Commercial Invoices page (REP-27, Jira SCRUM-366) reads exactly the same data - for several pick notes.
-- It only reads the database's own catalogue (object names, view / procedure code, column names). No customer data.
-- Run in SSMS against SDILive with Results to Text (Query > Results To > Results to Text), and set
-- Tools > Options > Query Results > Results to Text > Maximum characters = 8192, or the code is cut short.
-- Save the result as  commercial_invoice_query.txt  and send it to James / Claude.
USE SDILive;

-- 1. Views, procedures and functions whose name or code mentions the commercial invoice or its fields
SELECT o.type_desc AS kind, SCHEMA_NAME(o.schema_id) + '.' + o.name AS object_name, o.modify_date
FROM sys.objects o
JOIN sys.sql_modules m ON m.object_id = o.object_id
WHERE o.name LIKE '%COMM%INV%' OR o.name LIKE '%INCOTERM%' OR o.name LIKE '%EORI%' OR o.name LIKE '%PICK%'
   OR m.definition LIKE '%Commercial%Invoice%' OR m.definition LIKE '%INCOTERM%' OR m.definition LIKE '%EORI%'
   OR m.definition LIKE '%Regime 40%' OR m.definition LIKE '%Commodity%' OR m.definition LIKE '%CPC%'
ORDER BY o.type_desc, o.name;

-- 2. The full code of the best matches (commercial invoice / EORI / Incoterms / Regime 40)
SELECT SCHEMA_NAME(o.schema_id) + '.' + o.name AS object_name, m.definition
FROM sys.objects o
JOIN sys.sql_modules m ON m.object_id = o.object_id
WHERE o.name LIKE '%COMM%INV%' OR m.definition LIKE '%Commercial%Invoice%' OR m.definition LIKE '%EORI%'
   OR m.definition LIKE '%INCOTERM%' OR m.definition LIKE '%Regime 40%';

-- 3. Tables and columns that hold pick notes, commodity codes, country of origin and weights
SELECT c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE
FROM INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_NAME LIKE '%PICK%' OR c.TABLE_NAME LIKE '%DESP%' OR c.TABLE_NAME LIKE '%DELIV%'
   OR c.COLUMN_NAME LIKE '%PICK%' OR c.COLUMN_NAME LIKE '%COMMOD%' OR c.COLUMN_NAME LIKE '%TARIFF%'
   OR c.COLUMN_NAME LIKE '%ORIGIN%' OR c.COLUMN_NAME LIKE '%CPC%' OR c.COLUMN_NAME LIKE '%WEIGHT%'
   OR c.COLUMN_NAME LIKE '%EORI%' OR c.COLUMN_NAME LIKE '%INCOTERM%'
ORDER BY c.TABLE_NAME, c.ORDINAL_POSITION;
