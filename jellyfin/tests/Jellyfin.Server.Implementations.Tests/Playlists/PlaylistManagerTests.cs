using System;
using System.Threading.Tasks;
using Emby.Server.Implementations.Playlists;
using Jellyfin.Database.Implementations.Entities;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.Playlists;
using MediaBrowser.Controller.Providers;
using MediaBrowser.Model.IO;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace Jellyfin.Server.Implementations.Tests.Playlists;

public class PlaylistManagerTests
{
    [Fact]
    public void DetermineAdjustedIndexMoveToFirstPositionNoPriorInAllList()
    {
        var priorIndexAllChildren = 0;
        var newIndex = 0;

        var adjustedIndex = PlaylistManager.DetermineAdjustedIndex(priorIndexAllChildren, newIndex);

        Assert.Equal(0, adjustedIndex);
    }

    [Fact]
    public void DetermineAdjustedIndexPriorInMiddleOfAllList()
    {
        var priorIndexAllChildren = 2;
        var newIndex = 0;

        var adjustedIndex = PlaylistManager.DetermineAdjustedIndex(priorIndexAllChildren, newIndex);

        Assert.Equal(1, adjustedIndex);
    }

    [Fact]
    public void DetermineAdjustedIndexMoveMiddleOfPlaylist()
    {
        var priorIndexAllChildren = 2;
        var newIndex = 1;

        var adjustedIndex = PlaylistManager.DetermineAdjustedIndex(priorIndexAllChildren, newIndex);

        Assert.Equal(3, adjustedIndex);
    }

    [Fact]
    public async Task RemovePlaylistsAsync_WhenOwnerAlreadyDeleted_RemovesOnlyOwnedPrivatePlaylists()
    {
        var deletedUserId = Guid.NewGuid();
        var survivingUserId = Guid.NewGuid();

        var deletedUserPlaylist = new Playlist
        {
            Id = Guid.NewGuid(),
            Name = "DeletedUserPrivateMix",
            OwnerUserId = deletedUserId,
            OpenAccess = false,
            Shares = []
        };

        var survivingUserPlaylist = new Playlist
        {
            Id = Guid.NewGuid(),
            Name = "SurvivingUserPrivateMix",
            OwnerUserId = survivingUserId,
            OpenAccess = false,
            Shares = []
        };

        var mockLibraryManager = new Mock<ILibraryManager>();
        var rootFolder = new AggregateFolder
        {
            Children = [new PlaylistsFolder()]
        };
        mockLibraryManager.SetupGet(m => m.RootFolder).Returns(rootFolder);
        mockLibraryManager
            .Setup(m => m.GetItemList(It.IsAny<InternalItemsQuery>()))
            .Returns([deletedUserPlaylist, survivingUserPlaylist]);

        var mockUserManager = new Mock<IUserManager>();
        mockUserManager.Setup(m => m.GetUserById(deletedUserId)).Returns((User?)null);

        var manager = new PlaylistManager(
            mockLibraryManager.Object,
            Mock.Of<IFileSystem>(),
            Mock.Of<ILibraryMonitor>(),
            NullLogger<PlaylistManager>.Instance,
            mockUserManager.Object,
            Mock.Of<IProviderManager>(),
            Mock.Of<IConfiguration>());

        await manager.RemovePlaylistsAsync(deletedUserId);

        mockLibraryManager.Verify(
            m => m.DeleteItem(deletedUserPlaylist, It.IsAny<DeleteOptions>(), It.IsAny<BaseItem>(), false),
            Times.Once);
        mockLibraryManager.Verify(
            m => m.DeleteItem(survivingUserPlaylist, It.IsAny<DeleteOptions>(), It.IsAny<BaseItem>(), false),
            Times.Never);
    }
}
