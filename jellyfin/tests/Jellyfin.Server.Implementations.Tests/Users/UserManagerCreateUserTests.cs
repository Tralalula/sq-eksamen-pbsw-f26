using System;
using System.Collections.Generic;
using System.Data.Common;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using Jellyfin.Database.Implementations;
using Jellyfin.Database.Implementations.Locking;
using Jellyfin.Database.Providers.Sqlite;
using Jellyfin.Server.Implementations.Users;
using MediaBrowser.Common;
using MediaBrowser.Common.Net;
using MediaBrowser.Controller;
using MediaBrowser.Controller.Configuration;
using MediaBrowser.Controller.Drawing;
using MediaBrowser.Controller.Events;
using MediaBrowser.Model.Cryptography;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Diagnostics;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace Jellyfin.Server.Implementations.Tests.Users;

public sealed class UserManagerCreateUserTests : IDisposable
{
    private readonly string _dbPath;
    private readonly string _connectionString;
    private readonly MaxInternalIdRaceInterceptor _raceInterceptor;
    private readonly DbContextOptions<JellyfinDbContext> _dbOptions;
    private readonly UserManager _userManager;

    public UserManagerCreateUserTests()
    {
        _dbPath = Path.Combine(Path.GetTempPath(), $"jf-user-create-test-{Guid.NewGuid():N}.db");
        _connectionString = new SqliteConnectionStringBuilder
        {
            DataSource = _dbPath,
            Pooling = false
        }.ToString();

        _raceInterceptor = new MaxInternalIdRaceInterceptor();
        _dbOptions = new DbContextOptionsBuilder<JellyfinDbContext>()
            .UseSqlite(_connectionString)
            .AddInterceptors(_raceInterceptor)
            .Options;

        using (var ctx = CreateDbContext())
        {
            ctx.Database.EnsureCreated();
            ctx.Database.ExecuteSqlRaw("PRAGMA journal_mode=WAL;");
            ctx.Database.ExecuteSqlRaw("PRAGMA busy_timeout=5000;");
        }

        var factory = new Mock<IDbContextFactory<JellyfinDbContext>>();
        factory.Setup(f => f.CreateDbContext()).Returns(CreateDbContext);
        factory.Setup(f => f.CreateDbContextAsync(It.IsAny<CancellationToken>()))
            .ReturnsAsync(CreateDbContext);

        var cryptoProvider = new Mock<ICryptoProvider>();
        var configManager = new Mock<IServerConfigurationManager>();
        var appPaths = new Mock<IServerApplicationPaths>();
        appPaths.Setup(x => x.ProgramDataPath).Returns(Path.GetTempPath());
        configManager.Setup(x => x.ApplicationPaths).Returns(appPaths.Object);

        var appHost = new Mock<IApplicationHost>();

        var defaultAuthProvider = new DefaultAuthenticationProvider(
            NullLogger<DefaultAuthenticationProvider>.Instance,
            cryptoProvider.Object);
        var invalidAuthProvider = new InvalidAuthProvider();
        var defaultPasswordResetProvider = new DefaultPasswordResetProvider(
            configManager.Object,
            appHost.Object);

        _userManager = new UserManager(
            factory.Object,
            new NoopEventManager(),
            new Mock<INetworkManager>().Object,
            appHost.Object,
            new Mock<IImageProcessor>().Object,
            NullLogger<UserManager>.Instance,
            configManager.Object,
            [defaultPasswordResetProvider],
            [defaultAuthProvider, invalidAuthProvider]);
    }

    public void Dispose()
    {
        _userManager.Dispose();
        SqliteConnection.ClearAllPools();

        foreach (var suffix in new[] { string.Empty, "-wal", "-shm" })
        {
            var path = _dbPath + suffix;
            if (File.Exists(path))
            {
                try
                {
                    File.Delete(path);
                }
                catch (IOException)
                {
                    // Best-effort cleanup of temp SQLite files.
                }
            }
        }
    }

    [Fact]
    public async Task CreateUserAsync_WhenInvokedConcurrently_AssignsUniqueInternalIds()
    {
        // Seed an initial user so CreateUserInternalAsync enters the MAX(InternalId) branch.
        var admin = await _userManager.CreateUserAsync("seed_admin");
        Assert.Equal(1, admin.InternalId);

        _raceInterceptor.Arm(participants: 2, timeout: TimeSpan.FromMilliseconds(250));

        var taskA = Task.Run(() => _userManager.CreateUserAsync("concurrent_a"), TestContext.Current.CancellationToken);
        var taskB = Task.Run(() => _userManager.CreateUserAsync("concurrent_b"), TestContext.Current.CancellationToken);

        var created = await Task.WhenAll(taskA, taskB);

        Assert.NotEqual(created[0].InternalId, created[1].InternalId);

        await using var ctx = CreateDbContext();
        var persistedIds = await ctx.Users
            .OrderBy(u => u.InternalId)
            .Select(u => u.InternalId)
            .ToListAsync(TestContext.Current.CancellationToken);

        Assert.Equal([1L, 2L, 3L], persistedIds);
    }

    [Fact]
    public async Task CreateUserAsync_ConcurrentBatch_AssignsStrictlyDistinctInternalIds()
    {
        const int Count = 8;
        var tasks = Enumerable.Range(0, Count)
            .Select(i => Task.Run(() => _userManager.CreateUserAsync($"batch_user_{i}"), TestContext.Current.CancellationToken))
            .ToArray();

        var users = await Task.WhenAll(tasks);

        Assert.Equal(Count, users.Select(u => u.InternalId).Distinct().Count());

        await using var ctx = CreateDbContext();
        var persistedIds = await ctx.Users
            .Select(u => u.InternalId)
            .ToListAsync(TestContext.Current.CancellationToken);

        Assert.Equal(Count, persistedIds.Count);
        Assert.Equal(Count, persistedIds.Distinct().Count());
    }

    private JellyfinDbContext CreateDbContext()
    {
        return new JellyfinDbContext(
            _dbOptions,
            NullLogger<JellyfinDbContext>.Instance,
            new SqliteDatabaseProvider(null!, NullLogger<SqliteDatabaseProvider>.Instance),
            new NoLockBehavior(NullLogger<NoLockBehavior>.Instance));
    }

    private sealed class MaxInternalIdRaceInterceptor : DbCommandInterceptor
    {
        private int _remaining;
        private TimeSpan _timeout;
        private TaskCompletionSource? _allArrived;

        public void Arm(int participants, TimeSpan timeout)
        {
            _remaining = participants;
            _timeout = timeout;
            _allArrived = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        }

        public override async ValueTask<DbDataReader> ReaderExecutedAsync(
            DbCommand command,
            CommandExecutedEventData eventData,
            DbDataReader result,
            CancellationToken cancellationToken = default)
        {
            var tcs = _allArrived;
            if (tcs is not null && command.CommandText.Contains("MAX(", StringComparison.OrdinalIgnoreCase))
            {
                if (Interlocked.Decrement(ref _remaining) == 0)
                {
                    tcs.TrySetResult();
                }
                else
                {
                    await Task.WhenAny(tcs.Task, Task.Delay(_timeout, cancellationToken)).ConfigureAwait(false);
                }
            }

            return result;
        }
    }

    private sealed class NoopEventManager : IEventManager
    {
        public void Publish<T>(T eventArgs)
            where T : EventArgs
        {
        }

        public Task PublishAsync<T>(T eventArgs)
            where T : EventArgs
            => Task.CompletedTask;
    }
}
