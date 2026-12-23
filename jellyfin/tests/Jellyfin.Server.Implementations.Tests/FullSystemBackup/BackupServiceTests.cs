using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Jellyfin.Database.Implementations;
using Jellyfin.Database.Implementations.Entities;
using Jellyfin.Database.Implementations.Locking;
using Jellyfin.Database.Providers.Sqlite;
using Jellyfin.Server.Implementations.FullSystemBackup;
using MediaBrowser.Controller;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.SystemBackupService;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;
using BaseItemKind = Jellyfin.Data.Enums.BaseItemKind;

namespace Jellyfin.Server.Implementations.Tests.FullSystemBackup;

/// <summary>
/// Tests for <see cref="BackupService"/>, in particular that a single row of corrupt
/// <see cref="KeyframeData"/> (e.g. malformed <c>KeyframeTicks</c> JSON) does not abort
/// an otherwise healthy backup. See https://github.com/jellyfin/jellyfin/issues/17216.
/// </summary>
public sealed class BackupServiceTests : IDisposable
{
    private readonly SqliteConnection _connection;
    private readonly DbContextOptions<JellyfinDbContext> _dbOptions;
    private readonly string _testRoot;
    private readonly string _backupPath;
    private readonly string _configurationDirectoryPath;

    public BackupServiceTests()
    {
        _connection = new SqliteConnection("Data Source=:memory:");
        _connection.Open();

        _dbOptions = new DbContextOptionsBuilder<JellyfinDbContext>()
            .UseSqlite(_connection)
            .Options;

        using (var ctx = CreateDbContext())
        {
            ctx.Database.EnsureCreated();
        }

        // Use the test assembly's own output directory instead of Path.GetTempPath(). On GitHub-hosted
        // windows-latest runners, the system temp directory lives on the constrained C: drive, which can have
        // less than the 5GiB BackupService requires free, causing spurious failures. AppContext.BaseDirectory
        // is under the repo checkout (the much larger D: drive on Windows runners) on all platforms.
        _testRoot = Path.Combine(AppContext.BaseDirectory, "jellyfin-backup-service-tests-" + Guid.NewGuid().ToString("N"));
        _backupPath = Path.Combine(_testRoot, "Backup");
        _configurationDirectoryPath = Path.Combine(_testRoot, "Config");
        Directory.CreateDirectory(_backupPath);
        Directory.CreateDirectory(_configurationDirectoryPath);
    }

    public void Dispose()
    {
        _connection.Dispose();

        if (Directory.Exists(_testRoot))
        {
            Directory.Delete(_testRoot, true);
        }
    }

    [Fact]
    public async Task CreateBackupAsync_WithCorruptKeyframeDataRow_SkipsRowAndCompletesBackup()
    {
        var cancellationToken = TestContext.Current.CancellationToken;
        var validItemId = Guid.Parse("11111111-1111-1111-1111-111111111111");
        var corruptItemId = Guid.Parse("22222222-2222-2222-2222-222222222222");

        await using (var ctx = CreateDbContext())
        {
            // A healthy item + keyframe row, written the normal way.
            ctx.BaseItems.Add(CreateMovieEntity(validItemId, "Good Movie"));
            ctx.BaseItems.Add(CreateMovieEntity(corruptItemId, "Corrupt Movie"));
            await ctx.SaveChangesAsync(cancellationToken).ConfigureAwait(true);

            ctx.KeyframeData.Add(new KeyframeData
            {
                ItemId = validItemId,
                TotalDuration = 60_000,
                KeyframeTicks = [0, 1000, 2000]
            });
            await ctx.SaveChangesAsync(cancellationToken).ConfigureAwait(true);

            // Simulate a corrupted database row: truncated JSON array for KeyframeTicks,
            // written directly via SQL to bypass EF's normal (well-formed) write path.
            await ctx.Database.ExecuteSqlInterpolatedAsync(
                $"INSERT INTO KeyframeData (ItemId, TotalDuration, KeyframeTicks) VALUES ({corruptItemId.ToString()}, {5000L}, {"[1,2,3"})",
                cancellationToken).ConfigureAwait(true);
        }

        var backupService = CreateBackupService();

        var manifest = await backupService.CreateBackupAsync(new BackupOptionsDto()).ConfigureAwait(true);

        Assert.True(File.Exists(manifest.Path));

        using var archive = await ZipFile.OpenReadAsync(manifest.Path, cancellationToken).ConfigureAwait(true);
        var keyframeEntry = archive.GetEntry("Database/KeyframeData.json");
        Assert.NotNull(keyframeEntry);

        await using var entryStream = await keyframeEntry!.OpenAsync(cancellationToken).ConfigureAwait(true);
        using var document = await JsonDocument.ParseAsync(entryStream, cancellationToken: cancellationToken).ConfigureAwait(true);

        var rows = document.RootElement.EnumerateArray().ToList();

        // The corrupt row must be skipped, but the valid row must still make it into the backup.
        var singleRow = Assert.Single(rows);
        Assert.Equal(validItemId, singleRow.GetProperty("ItemId").GetGuid());
    }

    [Fact]
    public async Task RestoreBackupAsync_WhenHistoryRowMissing_LeavesConfigAndDatabaseUntouched()
    {
        var ct = TestContext.Current.CancellationToken;
        var goodZip = await CreateSeededBackupArchiveAsync(ct).ConfigureAwait(true);
        var noHistoryZip = DeriveArchive(goodZip, "no-history.zip", dropEntry: "Database/HistoryRow.json");

        await SeedLiveStateAsync(ct).ConfigureAwait(true);
        var backupService = CreateBackupService(useRealSqliteProvider: true);

        await Assert.ThrowsAsync<InvalidOperationException>(() => backupService.RestoreBackupAsync(noHistoryZip)).ConfigureAwait(true);

        Assert.Contains("LiveBox", await File.ReadAllTextAsync(Path.Combine(_configurationDirectoryPath, "system.xml"), ct).ConfigureAwait(true), StringComparison.Ordinal);
        await using var ctx = CreateDbContext();
        Assert.Equal(["live_admin"], await ctx.Users.Select(u => u.Username).ToListAsync(ct).ConfigureAwait(true));
        Assert.Contains("Live Movie", await ctx.BaseItems.Select(i => i.Name).ToListAsync(ct).ConfigureAwait(true));
    }

    [Fact]
    public async Task RestoreBackupAsync_WhenBaseItemsTruncated_PreservesLiveConfigAndDatabase()
    {
        var ct = TestContext.Current.CancellationToken;
        var goodZip = await CreateSeededBackupArchiveAsync(ct).ConfigureAwait(true);
        var truncatedZip = DeriveArchive(goodZip, "trunc-items.zip", truncateEntry: "Database/BaseItems.json");

        await SeedLiveStateAsync(ct).ConfigureAwait(true);
        var backupService = CreateBackupService(useRealSqliteProvider: true);

        await Assert.ThrowsAnyAsync<JsonException>(() => backupService.RestoreBackupAsync(truncatedZip)).ConfigureAwait(true);

        await using var ctx = CreateDbContext();
        Assert.Equal(["live_admin"], await ctx.Users.Select(u => u.Username).ToListAsync(ct).ConfigureAwait(true));
        Assert.Contains("Live Movie", await ctx.BaseItems.Select(i => i.Name).ToListAsync(ct).ConfigureAwait(true));
        Assert.Contains("LiveBox", await File.ReadAllTextAsync(Path.Combine(_configurationDirectoryPath, "system.xml"), ct).ConfigureAwait(true), StringComparison.Ordinal);
    }

    [Fact]
    public async Task RestoreBackupAsync_WhenBaseItemsOmittedWithDependentRows_RollsBackDatabaseAndPreservesLiveConfig()
    {
        var ct = TestContext.Current.CancellationToken;
        var goodZip = await CreateSeededBackupArchiveAsync(ct).ConfigureAwait(true);
        var omittedZip = DeriveArchive(goodZip, "omit-items.zip", dropEntry: "Database/BaseItems.json");

        await SeedLiveStateAsync(ct).ConfigureAwait(true);
        var backupService = CreateBackupService(useRealSqliteProvider: true);

        await Assert.ThrowsAnyAsync<Exception>(() => backupService.RestoreBackupAsync(omittedZip)).ConfigureAwait(true);

        await using var ctx = CreateDbContext();
        Assert.Equal(["live_admin"], await ctx.Users.Select(u => u.Username).ToListAsync(ct).ConfigureAwait(true));
        Assert.Contains("Live Movie", await ctx.BaseItems.Select(i => i.Name).ToListAsync(ct).ConfigureAwait(true));
        Assert.Contains("LiveBox", await File.ReadAllTextAsync(Path.Combine(_configurationDirectoryPath, "system.xml"), ct).ConfigureAwait(true), StringComparison.Ordinal);
    }

    [Fact]
    public async Task RestoreBackupAsync_WhenArchiveValid_ReplacesConfigAndDatabaseAtomically()
    {
        var ct = TestContext.Current.CancellationToken;
        var goodZip = await CreateSeededBackupArchiveAsync(ct).ConfigureAwait(true);

        await SeedLiveStateAsync(ct).ConfigureAwait(true);
        var backupService = CreateBackupService(useRealSqliteProvider: true);

        await backupService.RestoreBackupAsync(goodZip).ConfigureAwait(true);

        Assert.Contains("BackupBox", await File.ReadAllTextAsync(Path.Combine(_configurationDirectoryPath, "system.xml"), ct).ConfigureAwait(true), StringComparison.Ordinal);
        await using var ctx = CreateDbContext();
        Assert.Equal(["backup_admin"], await ctx.Users.Select(u => u.Username).ToListAsync(ct).ConfigureAwait(true));
        var itemNames = await ctx.BaseItems.Select(i => i.Name).ToListAsync(ct).ConfigureAwait(true);
        Assert.Contains("Backup Movie", itemNames);
        Assert.DoesNotContain("Live Movie", itemNames);
        Assert.Equal(1, await ctx.KeyframeData.CountAsync(ct).ConfigureAwait(true));
    }

    private async Task<string> CreateSeededBackupArchiveAsync(CancellationToken ct)
    {
        var backupItemId = Guid.Parse("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa");
        await File.WriteAllTextAsync(
            Path.Combine(_configurationDirectoryPath, "system.xml"),
            "<ServerConfiguration><ServerName>BackupBox</ServerName></ServerConfiguration>",
            ct).ConfigureAwait(true);

        await using (var ctx = CreateDbContext())
        {
            await ctx.Database.ExecuteSqlRawAsync(
                "CREATE TABLE IF NOT EXISTS \"__EFMigrationsHistory\" (\"MigrationId\" TEXT NOT NULL PRIMARY KEY, \"ProductVersion\" TEXT NOT NULL);",
                ct).ConfigureAwait(true);
            await ctx.Database.ExecuteSqlRawAsync(
                "INSERT OR IGNORE INTO \"__EFMigrationsHistory\" (\"MigrationId\", \"ProductVersion\") VALUES ('20260101000000_Init', '10.0.0');",
                ct).ConfigureAwait(true);

            var backupUser = new User("backup_admin", "AuthProvider", "ResetProvider") { InternalId = 1 };
            ctx.Users.Add(backupUser);
            ctx.BaseItems.Add(CreateMovieEntity(backupItemId, "Backup Movie"));
            ctx.KeyframeData.Add(new KeyframeData
            {
                ItemId = backupItemId,
                TotalDuration = 60_000,
                KeyframeTicks = [0, 1000]
            });
            await ctx.SaveChangesAsync(ct).ConfigureAwait(true);
        }

        var backupService = CreateBackupService(useRealSqliteProvider: true);
        var manifest = await backupService.CreateBackupAsync(new BackupOptionsDto { Database = true }).ConfigureAwait(true);
        return manifest.Path;
    }

    private async Task SeedLiveStateAsync(CancellationToken ct)
    {
        var liveItemId = Guid.Parse("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb");
        await File.WriteAllTextAsync(
            Path.Combine(_configurationDirectoryPath, "system.xml"),
            "<ServerConfiguration><ServerName>LiveBox</ServerName></ServerConfiguration>",
            ct).ConfigureAwait(true);

        await using var ctx = CreateDbContext();
        await ctx.Database.ExecuteSqlRawAsync("PRAGMA foreign_keys = OFF; DELETE FROM KeyframeData; DELETE FROM BaseItems; DELETE FROM Users; PRAGMA foreign_keys = ON;", ct).ConfigureAwait(true);

        var liveUser = new User("live_admin", "AuthProvider", "ResetProvider") { InternalId = 1 };
        ctx.Users.Add(liveUser);
        ctx.BaseItems.Add(CreateMovieEntity(liveItemId, "Live Movie"));
        ctx.KeyframeData.Add(new KeyframeData
        {
            ItemId = liveItemId,
            TotalDuration = 90_000,
            KeyframeTicks = [0, 2000]
        });
        await ctx.SaveChangesAsync(ct).ConfigureAwait(true);
    }

    private string DeriveArchive(string srcZip, string name, string? dropEntry = null, string? truncateEntry = null)
    {
        var dstZip = Path.Combine(_testRoot, name);
        using var zin = ZipFile.OpenRead(srcZip);
        using var zout = ZipFile.Open(dstZip, ZipArchiveMode.Create);
        foreach (var entry in zin.Entries)
        {
            var norm = entry.FullName.Replace('\\', '/');
            if (dropEntry is not null && string.Equals(norm, dropEntry, StringComparison.Ordinal))
            {
                continue;
            }

            using var inStream = entry.Open();
            using var ms = new MemoryStream();
            inStream.CopyTo(ms);
            var bytes = ms.ToArray();

            if (truncateEntry is not null && string.Equals(norm, truncateEntry, StringComparison.Ordinal))
            {
                bytes = bytes[..Math.Max(16, bytes.Length / 2)];
            }

            var outEntry = zout.CreateEntry(entry.FullName);
            using var outStream = outEntry.Open();
            outStream.Write(bytes, 0, bytes.Length);
        }

        return dstZip;
    }

    private BackupService CreateBackupService(bool useRealSqliteProvider = false)
    {
        var factory = new Mock<IDbContextFactory<JellyfinDbContext>>();
        factory.Setup(f => f.CreateDbContext()).Returns(CreateDbContext);
        factory.Setup(f => f.CreateDbContextAsync(It.IsAny<CancellationToken>())).ReturnsAsync(CreateDbContext);

        var applicationHost = new Mock<IServerApplicationHost>();
        applicationHost.Setup(a => a.ApplicationVersion).Returns(new Version(10, 11, 0));

        var dataPath = Path.Combine(_testRoot, "Data");
        var cachePath = Path.Combine(_testRoot, "Cache");
        Directory.CreateDirectory(dataPath);
        Directory.CreateDirectory(cachePath);

        var applicationPaths = new Mock<IServerApplicationPaths>();
        applicationPaths.Setup(a => a.BackupPath).Returns(_backupPath);
        applicationPaths.Setup(a => a.ConfigurationDirectoryPath).Returns(_configurationDirectoryPath);
        applicationPaths.Setup(a => a.DataPath).Returns(dataPath);
        applicationPaths.Setup(a => a.CachePath).Returns(cachePath);
        applicationPaths.Setup(a => a.ProgramDataPath).Returns(_testRoot);
        applicationPaths.Setup(a => a.RootFolderPath).Returns(Path.Combine(_testRoot, "Root"));
        applicationPaths.Setup(a => a.InternalMetadataPath).Returns(Path.Combine(_testRoot, "Metadata"));
        applicationPaths.Setup(a => a.DefaultInternalMetadataPath).Returns(Path.Combine(_testRoot, "MetadataDefault"));

        IJellyfinDatabaseProvider dbProvider;
        if (useRealSqliteProvider)
        {
            var realProvider = new SqliteDatabaseProvider(null!, NullLogger<SqliteDatabaseProvider>.Instance);
            var mockProvider = new Mock<IJellyfinDatabaseProvider>();
            mockProvider.Setup(p => p.RunScheduledOptimisation(It.IsAny<CancellationToken>())).Returns(Task.CompletedTask);
            mockProvider
                .Setup(p => p.PurgeDatabase(It.IsAny<JellyfinDbContext>(), It.IsAny<System.Collections.Generic.IEnumerable<string>>()))
                .Returns((JellyfinDbContext ctx, System.Collections.Generic.IEnumerable<string>? tables) => realProvider.PurgeDatabase(ctx, tables));
            dbProvider = mockProvider.Object;
        }
        else
        {
            var jellyfinDatabaseProvider = new Mock<IJellyfinDatabaseProvider>();
            jellyfinDatabaseProvider.Setup(p => p.RunScheduledOptimisation(It.IsAny<CancellationToken>())).Returns(Task.CompletedTask);
            jellyfinDatabaseProvider.Setup(p => p.PurgeDatabase(It.IsAny<JellyfinDbContext>(), It.IsAny<System.Collections.Generic.IEnumerable<string>>())).Returns(Task.CompletedTask);
            dbProvider = jellyfinDatabaseProvider.Object;
        }

        var applicationLifetime = new Mock<IHostApplicationLifetime>();

        var libraryManager = new Mock<ILibraryManager>();
        libraryManager.Setup(l => l.IsScanRunning).Returns(false);

        return new BackupService(
            NullLogger<BackupService>.Instance,
            factory.Object,
            applicationHost.Object,
            applicationPaths.Object,
            dbProvider,
            applicationLifetime.Object,
            libraryManager.Object);
    }

    private static BaseItemEntity CreateMovieEntity(Guid id, string name)
    {
        return new BaseItemEntity
        {
            Id = id,
            Type = "Movie",
            Name = name,
            PresentationUniqueKey = id.ToString("N"),
            MediaType = "Video",
            IsMovie = true,
            IsFolder = false,
            IsVirtualItem = false
        };
    }

    private JellyfinDbContext CreateDbContext()
    {
        return new JellyfinDbContext(
            _dbOptions,
            NullLogger<JellyfinDbContext>.Instance,
            new SqliteDatabaseProvider(null!, NullLogger<SqliteDatabaseProvider>.Instance),
            new NoLockBehavior(NullLogger<NoLockBehavior>.Instance));
    }
}
