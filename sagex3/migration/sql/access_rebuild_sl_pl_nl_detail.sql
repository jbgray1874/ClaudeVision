-- access_rebuild_sl_pl_nl_detail.sql - NOT READ ONLY: SQL Server maintenance. To run on SDILive (a login with db_owner or sysadmin),
-- OUT OF HOURS, with everyone out of Access Accounts and Supply Chain, after a full backup.
-- 16 Dec: Access support's fix for ticket #162226297 (cash book reconciliation NM 161000, Period 11, timing out):
--     ALTER INDEX ALL ON SL_PL_NL_DETAIL REBUILD;  UPDATE STATISTICS SL_PL_NL_DETAIL;
-- This runs exactly those two commands, with checks either side. It changes no data - it rebuilds the table's
-- indexes and refreshes its statistics - but it locks the table while it runs.
-- It stops by itself, doing nothing, if:
--   * it isn't connected to SDILive;
--   * the login can't rebuild the table (ALTER) or can't see other connections (VIEW SERVER STATE);
--   * there is no full backup of the database in the last 24 hours;
--   * anyone else is connected to the database (the list is shown) - set @force_with_others = 1 only once you're
--     sure those connections are idle services, not people.
-- Output: BEFORE (each index's fragmentation), then AFTER. Keep the output and send it to Access support.
-- From the command line on the database server:
--   sqlcmd -S <server> -E -d SDILive -I -b -i access_rebuild_sl_pl_nl_detail.sql -o rebuild_output.txt
SET NOCOUNT ON;
-- the session settings an index rebuild needs (SSMS has them on; plain sqlcmd needs -I or these)
SET ANSI_NULLS ON; SET ANSI_PADDING ON; SET ANSI_WARNINGS ON; SET ARITHABORT ON; SET CONCAT_NULL_YIELDS_NULL ON;
SET QUOTED_IDENTIFIER ON; SET NUMERIC_ROUNDABORT OFF;

DECLARE @force_with_others bit = 0;
DECLARE @db sysname = DB_NAME();

IF UPPER(@db) <> 'SDILIVE'
BEGIN
    RAISERROR('Stopped: connected to %s, not SDILive. Nothing was changed.', 16, 1, @db);
    RETURN;
END

IF ISNULL(HAS_PERMS_BY_NAME('dbo.SL_PL_NL_DETAIL', 'OBJECT', 'ALTER'), 0) <> 1
BEGIN
    RAISERROR('Stopped: this login cannot rebuild dbo.SL_PL_NL_DETAIL (needs ALTER on the table: db_owner, db_ddladmin or sysadmin). Nothing was changed.', 16, 1);
    RETURN;
END
IF ISNULL(HAS_PERMS_BY_NAME(NULL, NULL, 'VIEW SERVER STATE'), 0) <> 1
BEGIN
    RAISERROR('Stopped: this login cannot see other connections (needs VIEW SERVER STATE), so it cannot check that everyone is out of Access. Nothing was changed.', 16, 1);
    RETURN;
END

DECLARE @last_full datetime = (SELECT MAX(backup_finish_date) FROM msdb.dbo.backupset WHERE database_name = @db AND type = 'D');
IF @last_full IS NULL OR @last_full < DATEADD(hour, -24, GETDATE())
BEGIN
    DECLARE @lf varchar(19) = ISNULL(CONVERT(varchar(19), @last_full, 120), 'never');
    RAISERROR('Stopped: the last full backup of SDILive was %s - take a full backup first. Nothing was changed.', 16, 1, @lf);
    RETURN;
END

IF OBJECT_ID('dbo.SL_PL_NL_DETAIL') IS NULL
BEGIN
    RAISERROR('Stopped: dbo.SL_PL_NL_DETAIL not found. Nothing was changed.', 16, 1);
    RETURN;
END

DECLARE @others int = (SELECT COUNT(*) FROM sys.dm_exec_sessions
                       WHERE database_id = DB_ID() AND session_id <> @@SPID AND is_user_process = 1);
IF @others > 0
BEGIN
    SELECT 'CONNECTED' AS grid, session_id, login_name, host_name, program_name, status,
           CONVERT(varchar(19), last_request_end_time, 120) AS last_request_end
    FROM sys.dm_exec_sessions
    WHERE database_id = DB_ID() AND session_id <> @@SPID AND is_user_process = 1;
    IF @force_with_others = 0
    BEGIN
        RAISERROR('Stopped: %d other connection(s) to SDILive (listed). Ask users to log out, or set @force_with_others = 1 if they are idle services. Nothing was changed.', 16, 1, @others);
        RETURN;
    END
END

SELECT 'BEFORE' AS grid, i.name AS index_name, CAST(ips.avg_fragmentation_in_percent AS decimal(5, 1)) AS fragmentation_pct,
       ips.page_count, CONVERT(varchar(19), STATS_DATE(i.object_id, i.index_id), 120) AS stats_updated,
       CONVERT(varchar(19), @last_full, 120) AS last_full_backup, CONVERT(varchar(19), GETDATE(), 120) AS started
FROM sys.dm_db_index_physical_stats(DB_ID(), OBJECT_ID('dbo.SL_PL_NL_DETAIL'), NULL, NULL, 'LIMITED') ips
JOIN sys.indexes i ON i.object_id = ips.object_id AND i.index_id = ips.index_id;

ALTER INDEX ALL ON dbo.SL_PL_NL_DETAIL REBUILD;
UPDATE STATISTICS dbo.SL_PL_NL_DETAIL;

SELECT 'AFTER' AS grid, i.name AS index_name, CAST(ips.avg_fragmentation_in_percent AS decimal(5, 1)) AS fragmentation_pct,
       ips.page_count, CONVERT(varchar(19), STATS_DATE(i.object_id, i.index_id), 120) AS stats_updated,
       CONVERT(varchar(19), GETDATE(), 120) AS finished
FROM sys.dm_db_index_physical_stats(DB_ID(), OBJECT_ID('dbo.SL_PL_NL_DETAIL'), NULL, NULL, 'LIMITED') ips
JOIN sys.indexes i ON i.object_id = ips.object_id AND i.index_id = ips.index_id;
