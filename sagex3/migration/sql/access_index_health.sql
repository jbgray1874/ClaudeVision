-- access_index_health.sql - READ ONLY. Run on the Access SQL Server (SDILive) in SSMS, Results to File, upload the output.
-- 16 Dec: Access support (ticket #162226297) found the cash book reconciliation (NM 161000, Period 11) times out because
-- the indexes on SL_PL_NL_DETAIL are over 90% fragmented. This only LOOKS: the server and edition, the last backups,
-- the table's size, each of its indexes' fragmentation and when its statistics were last updated, who is connected,
-- whether any index maintenance job or plan exists, the database's size and the free space on the server's drives (room for the backup), and (last, can take a few minutes) the worst-fragmented indexes in
-- the whole database. Nothing is changed. Every result row starts with its grid name.
-- From the command line:  sqlcmd -S <server> -E -d SDILive -I -W -s "|" -i access_index_health.sql -o health_output.txt
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;

SELECT 'SERVER' AS grid, @@SERVERNAME AS server_name, DB_NAME() AS database_name,
       CAST(SERVERPROPERTY('Edition') AS varchar(128)) AS edition,
       CAST(SERVERPROPERTY('ProductVersion') AS varchar(32)) AS version,
       CAST(SERVERPROPERTY('EngineEdition') AS int) AS engine_edition,          -- 3 = Enterprise / Developer (online rebuild possible)
       CONVERT(varchar(19), GETDATE(), 120) AS as_at;

-- what this login can do: the rebuild needs ALTER on the table, and VIEW SERVER STATE to see who else is connected
SELECT 'PERMS' AS grid, SUSER_SNAME() AS login_name,
       IS_SRVROLEMEMBER('sysadmin') AS sysadmin, IS_MEMBER('db_owner') AS db_owner, IS_MEMBER('db_ddladmin') AS db_ddladmin,
       HAS_PERMS_BY_NAME('dbo.SL_PL_NL_DETAIL', 'OBJECT', 'ALTER') AS can_rebuild_table,
       HAS_PERMS_BY_NAME(NULL, NULL, 'VIEW SERVER STATE') AS can_see_all_connections,
       HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'BACKUP DATABASE') AS can_back_up;

SELECT 'BACKUP' AS grid, d.name AS database_name, d.recovery_model_desc AS recovery_model,
       CONVERT(varchar(19), MAX(CASE WHEN b.type = 'D' THEN b.backup_finish_date END), 120) AS last_full,
       CONVERT(varchar(19), MAX(CASE WHEN b.type = 'I' THEN b.backup_finish_date END), 120) AS last_differential,
       CONVERT(varchar(19), MAX(CASE WHEN b.type = 'L' THEN b.backup_finish_date END), 120) AS last_log
FROM sys.databases d
LEFT JOIN msdb.dbo.backupset b ON b.database_name = d.name
WHERE d.name = DB_NAME()
GROUP BY d.name, d.recovery_model_desc;

-- room for the backup: this database's files and how much of them is used (a full backup is about the used size,
-- less with compression), free space on every drive SQL Server keeps database files on, and where backups have gone
SELECT 'DBFILES' AS grid, f.name AS file_name, f.type_desc AS file_type, f.physical_name,
       CAST(f.size * 8 / 1024.0 AS decimal(12, 1)) AS size_mb,
       CAST(FILEPROPERTY(f.name, 'SpaceUsed') * 8 / 1024.0 AS decimal(12, 1)) AS used_mb
FROM sys.database_files f;

SELECT DISTINCT 'DRIVES' AS grid, vs.volume_mount_point AS drive, vs.logical_volume_name AS label,
       CAST(vs.total_bytes / 1073741824.0 AS decimal(12, 1)) AS total_gb,
       CAST(vs.available_bytes / 1073741824.0 AS decimal(12, 1)) AS free_gb
FROM sys.master_files mf
CROSS APPLY sys.dm_os_volume_stats(mf.database_id, mf.file_id) vs;

SELECT TOP 5 'BACKUPTO' AS grid, CONVERT(varchar(19), b.backup_finish_date, 120) AS finished, b.type, b.is_copy_only,
       CAST(b.backup_size / 1048576.0 AS decimal(12, 1)) AS size_mb,
       CAST(b.compressed_backup_size / 1048576.0 AS decimal(12, 1)) AS file_mb,
       m.physical_device_name AS backup_file                       -- a {GUID} here means a snapshot by backup software (e.g. a VM backup)
FROM msdb.dbo.backupset b
JOIN msdb.dbo.backupmediafamily m ON m.media_set_id = b.media_set_id
WHERE b.database_name = DB_NAME()
ORDER BY b.backup_finish_date DESC;

SELECT 'BACKUPDIR' AS grid, CAST(SERVERPROPERTY('InstanceDefaultBackupPath') AS nvarchar(400)) AS default_backup_folder;  -- SQL Server 2019 on; empty before

IF OBJECT_ID('dbo.SL_PL_NL_DETAIL') IS NULL
    SELECT 'TABLE' AS grid, 'dbo.SL_PL_NL_DETAIL not found in this database - check you are in SDILive' AS note;
ELSE
BEGIN
    SELECT 'TABLE' AS grid, 'dbo.SL_PL_NL_DETAIL' AS table_name,
           SUM(CASE WHEN ps.index_id IN (0, 1) THEN ps.row_count ELSE 0 END) AS row_count,
           CAST(SUM(ps.used_page_count) * 8 / 1024.0 AS decimal(12, 1)) AS used_mb
    FROM sys.dm_db_partition_stats ps
    WHERE ps.object_id = OBJECT_ID('dbo.SL_PL_NL_DETAIL');

    SELECT 'FRAG' AS grid, i.name AS index_name, ips.index_type_desc AS index_type,
           CAST(ips.avg_fragmentation_in_percent AS decimal(5, 1)) AS fragmentation_pct,
           ips.page_count, CONVERT(varchar(19), STATS_DATE(i.object_id, i.index_id), 120) AS stats_updated
    FROM sys.dm_db_index_physical_stats(DB_ID(), OBJECT_ID('dbo.SL_PL_NL_DETAIL'), NULL, NULL, 'LIMITED') ips
    JOIN sys.indexes i ON i.object_id = ips.object_id AND i.index_id = ips.index_id
    ORDER BY ips.avg_fragmentation_in_percent DESC;
END

SELECT 'SESSIONS' AS grid, s.session_id, s.login_name, s.host_name, s.program_name, s.status,
       CONVERT(varchar(19), s.last_request_end_time, 120) AS last_request_end
FROM sys.dm_exec_sessions s
WHERE s.database_id = DB_ID() AND s.session_id <> @@SPID AND s.is_user_process = 1
ORDER BY s.login_name;

-- index maintenance already in place? (needs read access to msdb; a permission error here only skips this grid)
SELECT 'JOBS' AS grid, j.name AS job_name, j.enabled,
       CONVERT(varchar(19), MAX(msdb.dbo.agent_datetime(h.run_date, h.run_time)), 120) AS last_run
FROM msdb.dbo.sysjobs j
LEFT JOIN msdb.dbo.sysjobhistory h ON h.job_id = j.job_id AND h.step_id = 0
WHERE j.name LIKE '%index%' OR j.name LIKE '%maint%' OR j.name LIKE '%optim%' OR j.name LIKE '%statist%'
GROUP BY j.name, j.enabled;
SELECT 'PLANS' AS grid, p.name AS maintenance_plan, CONVERT(varchar(19), p.create_date, 120) AS created
FROM msdb.dbo.sysmaintplan_plans p;

-- the worst-fragmented sizeable indexes in the whole database (can take a few minutes on a large database)
SELECT TOP 40 'DBFRAG' AS grid, OBJECT_SCHEMA_NAME(ips.object_id) + '.' + OBJECT_NAME(ips.object_id) AS table_name,
       i.name AS index_name, CAST(ips.avg_fragmentation_in_percent AS decimal(5, 1)) AS fragmentation_pct, ips.page_count,
       CONVERT(varchar(19), STATS_DATE(i.object_id, i.index_id), 120) AS stats_updated
FROM sys.dm_db_index_physical_stats(DB_ID(), NULL, NULL, NULL, 'LIMITED') ips
JOIN sys.indexes i ON i.object_id = ips.object_id AND i.index_id = ips.index_id
WHERE ips.page_count >= 1000 AND ips.avg_fragmentation_in_percent >= 30 AND i.index_id > 0
ORDER BY ips.page_count * ips.avg_fragmentation_in_percent DESC;

SELECT 'CHECK' AS grid, CONVERT(varchar(19), GETDATE(), 120) AS finished;
