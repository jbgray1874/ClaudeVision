-- access_backup_copy_only.sql - writes a backup FILE; changes nothing in the database.
-- 16 Dec: the full backup to take before access_rebuild_sl_pl_nl_detail.sql. COPY_ONLY, so it doesn't disturb any
-- backups IT already schedules. Run from the command line with sqlcmd, giving the folder on the database server
-- (it needs free space of roughly the database's size, less with compression, and the SQL Server service account
-- must be able to write there):
--   sqlcmd -S <server> -E -d SDILive -I -b -v BackupDir="D:\SQLBackups" -i access_backup_copy_only.sql -o backup_output.txt
-- Compression is used where the edition and version allow it. The file is verified (RESTORE VERIFYONLY) afterwards.
SET NOCOUNT ON;

DECLARE @dir nvarchar(400) = N'$(BackupDir)';
IF UPPER(DB_NAME()) <> 'SDILIVE'
BEGIN
    RAISERROR('Stopped: not connected to SDILive. Nothing was written.', 16, 1);
    RETURN;
END
IF RIGHT(@dir, 1) = N'\' SET @dir = LEFT(@dir, LEN(@dir) - 1);

DECLARE @stamp nvarchar(20) = REPLACE(REPLACE(REPLACE(CONVERT(nvarchar(16), GETDATE(), 120), N'-', N''), N':', N''), N' ', N'_');
DECLARE @file nvarchar(500) = @dir + N'\SDILive_copy_only_' + @stamp + N'.bak';
DECLARE @eng int = CAST(SERVERPROPERTY('EngineEdition') AS int);                                      -- 2 Standard, 3 Enterprise, 4 Express
DECLARE @major int = CAST(PARSENAME(CAST(SERVERPROPERTY('ProductVersion') AS varchar(32)), 4) AS int);  -- 11 = SQL Server 2012
DECLARE @compress bit = CASE WHEN @eng = 3 OR (@eng = 2 AND @major >= 11) THEN 1 ELSE 0 END;

DECLARE @sql nvarchar(max) = N'BACKUP DATABASE ' + QUOTENAME(DB_NAME()) + N' TO DISK = @f WITH COPY_ONLY, CHECKSUM, STATS = 10'
                           + CASE WHEN @compress = 1 THEN N', COMPRESSION' ELSE N'' END + N';';
SELECT 'START' AS grid, @file AS backup_file, @compress AS compressed, CONVERT(varchar(19), GETDATE(), 120) AS started;
EXEC sp_executesql @sql, N'@f nvarchar(500)', @f = @file;

RESTORE VERIFYONLY FROM DISK = @file WITH CHECKSUM;

SELECT TOP 1 'BACKUP' AS grid, b.database_name, CONVERT(varchar(19), b.backup_finish_date, 120) AS finished, b.is_copy_only,
       CAST(b.backup_size / 1048576.0 AS decimal(12, 1)) AS size_mb,
       CAST(b.compressed_backup_size / 1048576.0 AS decimal(12, 1)) AS file_mb, m.physical_device_name AS backup_file
FROM msdb.dbo.backupset b
JOIN msdb.dbo.backupmediafamily m ON m.media_set_id = b.media_set_id
WHERE b.database_name = DB_NAME() AND b.type = 'D'
ORDER BY b.backup_finish_date DESC;
