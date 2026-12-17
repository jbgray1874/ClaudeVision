-- access_slow_query_check.sql - READ ONLY. Run on SDILive in SSMS (Results to File) and upload the output.
-- 17 Dec: is the Period 11 bank reconciliation timeout (NM 161000) fragmentation, stale statistics, or Access's own
-- SQL? This reads what SQL Server already knows, from its own views, and changes nothing:
--   STATS       each statistic on SL_PL_NL_DETAIL: when last updated, rows sampled, rows changed since (stale = a bad plan risk)
--   IDXUSE      how each index on the table is used: seeks (good) against scans (whole-index reads), and updates
--   MISSINGIDX  indexes SQL Server itself says would help queries on this table
--   TOPSQL      the slowest statements in the plan cache that touch SL_PL_NL_DETAIL - Access's reconciliation posting
--               should be among them: how often, average and worst time, reads, and the statement itself
--   QUERYSTORE  whether Query Store is on (if so, it holds the history of the posting's plans and timings)
-- The plan cache only goes back to SQL Server's last start (SERVER grid) and drops old entries, so TOPSQL may not
-- reach back to 3 Dec; run it again straight after the next timeout for the best picture.
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'SERVER' AS grid, @@SERVERNAME AS server_name, DB_NAME() AS database_name,
       CAST(SERVERPROPERTY('ProductVersion') AS varchar(32)) AS version,
       CONVERT(varchar(19), (SELECT sqlserver_start_time FROM sys.dm_os_sys_info), 120) AS sql_started,
       CONVERT(varchar(19), GETDATE(), 120) AS as_at;

SELECT 'STATS' AS grid, s.name AS stat_name, s.auto_created, CONVERT(varchar(19), sp.last_updated, 120) AS last_updated,
       sp.rows, sp.rows_sampled, sp.modification_counter AS rows_changed_since
FROM sys.stats s
CROSS APPLY sys.dm_db_stats_properties(s.object_id, s.stats_id) sp
WHERE s.object_id = OBJECT_ID('dbo.SL_PL_NL_DETAIL')
ORDER BY sp.modification_counter DESC;

SELECT 'IDXUSE' AS grid, i.name AS index_name, i.type_desc AS index_type,
       us.user_seeks, us.user_scans, us.user_lookups, us.user_updates,
       CONVERT(varchar(19), us.last_user_seek, 120) AS last_seek, CONVERT(varchar(19), us.last_user_scan, 120) AS last_scan
FROM sys.indexes i
LEFT JOIN sys.dm_db_index_usage_stats us ON us.object_id = i.object_id AND us.index_id = i.index_id AND us.database_id = DB_ID()
WHERE i.object_id = OBJECT_ID('dbo.SL_PL_NL_DETAIL');

SELECT 'MISSINGIDX' AS grid, CAST(gs.avg_user_impact AS decimal(5, 1)) AS est_improvement_pct, gs.user_seeks, gs.user_scans,
       CONVERT(varchar(19), gs.last_user_seek, 120) AS last_wanted, d.equality_columns, d.inequality_columns, d.included_columns
FROM sys.dm_db_missing_index_details d
JOIN sys.dm_db_missing_index_groups g ON g.index_handle = d.index_handle
JOIN sys.dm_db_missing_index_group_stats gs ON gs.group_handle = g.index_group_handle
WHERE d.database_id = DB_ID() AND d.object_id = OBJECT_ID('dbo.SL_PL_NL_DETAIL')
ORDER BY gs.avg_user_impact * (gs.user_seeks + gs.user_scans) DESC;

SELECT TOP 25 'TOPSQL' AS grid, qs.execution_count,
       CAST(qs.total_elapsed_time / 1000.0 / qs.execution_count AS decimal(14, 1)) AS avg_ms,
       CAST(qs.max_elapsed_time / 1000.0 AS decimal(14, 1)) AS worst_ms,
       qs.total_logical_reads / qs.execution_count AS avg_reads, qs.max_logical_reads AS worst_reads,
       CONVERT(varchar(19), qs.last_execution_time, 120) AS last_run,
       OBJECT_NAME(st.objectid, st.dbid) AS procedure_name,
       LEFT(REPLACE(REPLACE(REPLACE(SUBSTRING(st.text, qs.statement_start_offset / 2 + 1,
            (CASE WHEN qs.statement_end_offset = -1 THEN DATALENGTH(st.text) ELSE qs.statement_end_offset END
             - qs.statement_start_offset) / 2 + 1), CHAR(13), ' '), CHAR(10), ' '), CHAR(9), ' '), 3000) AS statement_text
FROM sys.dm_exec_query_stats qs
CROSS APPLY sys.dm_exec_sql_text(qs.sql_handle) st
WHERE st.text LIKE '%SL[_]PL[_]NL[_]DETAIL%'
ORDER BY qs.max_elapsed_time DESC;

IF EXISTS (SELECT 1 FROM sys.all_objects WHERE name = 'database_query_store_options')
    EXEC (N'SELECT ''QUERYSTORE'' AS grid, actual_state_desc AS state, CAST(current_storage_size_mb AS int) AS used_mb FROM sys.database_query_store_options;');
ELSE
    SELECT 'QUERYSTORE' AS grid, 'not available on this version' AS state;

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS finished;
