using System;
using System.Collections.Generic;
using System.IO;
using System.Xml;
using System.Xml.Schema;
using System.Xml.Serialization;
using Emby.Server.Implementations;
using Emby.Server.Implementations.Configuration;
using Emby.Server.Implementations.Serialization;
using Jellyfin.Api.Controllers;
using MediaBrowser.Common.Configuration;
using MediaBrowser.Controller.Configuration;
using MediaBrowser.Controller.MediaEncoding;
using MediaBrowser.Model.Branding;
using MediaBrowser.Model.Configuration;
using MediaBrowser.Model.Serialization;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace Jellyfin.Server.Implementations.Tests.Configuration;

public sealed class ConfigurationPersistenceTests : IDisposable
{
    private readonly string _rootDir;
    private readonly ServerApplicationPaths _appPaths;

    public ConfigurationPersistenceTests()
    {
        _rootDir = Path.Combine(Path.GetTempPath(), $"jf-config-persist-{Guid.NewGuid():N}");
        Directory.CreateDirectory(_rootDir);

        _appPaths = new ServerApplicationPaths(
            _rootDir,
            Path.Combine(_rootDir, "log"),
            Path.Combine(_rootDir, "config"),
            Path.Combine(_rootDir, "cache"),
            Path.Combine(_rootDir, "web"));
    }

    public void Dispose()
    {
        if (Directory.Exists(_rootDir))
        {
            try
            {
                Directory.Delete(_rootDir, recursive: true);
            }
            catch (IOException)
            {
                // Best-effort cleanup of temp test directory.
            }
        }
    }

    [Fact]
    public void ReplaceConfiguration_WhenSerializeToFileThrowsIOException_PreservesPreviousCommonConfiguration()
    {
        var realSerializer = new MyXmlSerializer();
        var failWrites = false;
        var mockSerializer = new Mock<IXmlSerializer>();
        mockSerializer
            .Setup(s => s.DeserializeFromFile(It.IsAny<Type>(), It.IsAny<string>()))
            .Returns((Type t, string f) => realSerializer.DeserializeFromFile(t, f)!);
        mockSerializer
            .Setup(s => s.SerializeToFile(It.IsAny<object>(), It.IsAny<string>()))
            .Callback((object obj, string f) =>
            {
                if (failWrites)
                {
                    throw new IOException("No space left on device");
                }

                realSerializer.SerializeToFile(obj, f);
            });

        var manager = new ServerConfigurationManager(_appPaths, NullLoggerFactory.Instance, mockSerializer.Object);

        var baseline = new ServerConfiguration
        {
            ServerName = "Sentinel-Baseline",
            UICulture = "en-US",
            LibraryScanFanoutConcurrency = 3
        };
        manager.ReplaceConfiguration(baseline);
        Assert.Equal("Sentinel-Baseline", manager.Configuration.ServerName);

        var updatedEventCount = 0;
        manager.ConfigurationUpdated += (_, _) => updatedEventCount++;

        failWrites = true;
        var attempted = new ServerConfiguration
        {
            ServerName = "AgonyBox-ENOSPC-UNCOMMITTED",
            UICulture = "en-GB",
            LibraryScanFanoutConcurrency = 7
        };

        Assert.Throws<IOException>(() => manager.ReplaceConfiguration(attempted));

        Assert.Equal("Sentinel-Baseline", manager.Configuration.ServerName);
        Assert.Equal("en-US", manager.Configuration.UICulture);
        Assert.Equal(3, manager.Configuration.LibraryScanFanoutConcurrency);
        Assert.Equal(0, updatedEventCount);
    }

    [Fact]
    public void SaveNamedConfiguration_WhenSerializeToFileThrowsIOException_PreservesPreviousConfiguration()
    {
        var realSerializer = new MyXmlSerializer();
        var failWrites = false;
        var mockSerializer = new Mock<IXmlSerializer>();
        mockSerializer
            .Setup(s => s.DeserializeFromFile(It.IsAny<Type>(), It.IsAny<string>()))
            .Returns((Type t, string f) => realSerializer.DeserializeFromFile(t, f)!);
        mockSerializer
            .Setup(s => s.SerializeToFile(It.IsAny<object>(), It.IsAny<string>()))
            .Callback((object obj, string f) =>
            {
                if (failWrites)
                {
                    throw new IOException("No space left on device");
                }

                realSerializer.SerializeToFile(obj, f);
            });

        var manager = new ServerConfigurationManager(_appPaths, NullLoggerFactory.Instance, mockSerializer.Object);
        manager.RegisterConfiguration<TestNamedConfigurationFactory>();

        var baseline = new TestNamedOptions { Marker = "Named-Baseline" };
        manager.SaveConfiguration("testnamed", baseline);
        Assert.Equal("Named-Baseline", ((TestNamedOptions)manager.GetConfiguration("testnamed")).Marker);

        failWrites = true;
        var attempted = new TestNamedOptions { Marker = "Named-ENOSPC-UNCOMMITTED" };

        Assert.Throws<IOException>(() => manager.SaveConfiguration("testnamed", attempted));

        Assert.Equal("Named-Baseline", ((TestNamedOptions)manager.GetConfiguration("testnamed")).Marker);
    }

    [Fact]
    public void MyXmlSerializer_SerializeToFile_WhenSerializationFailsMidWrite_PreservesExistingFileIntact()
    {
        var serializer = new MyXmlSerializer();
        var configDir = _appPaths.ConfigurationDirectoryPath;
        Directory.CreateDirectory(configDir);
        var path = Path.Combine(configDir, "system.xml");

        var baseline = new ServerConfiguration
        {
            ServerName = "Sentinel-Baseline",
            UICulture = "en-US",
            LibraryScanFanoutConcurrency = 3
        };
        serializer.SerializeToFile(baseline, path);

        var failingPayload = new FailingMidWritePayload();
        var ex = Assert.Throws<InvalidOperationException>(() => serializer.SerializeToFile(failingPayload, path));
        Assert.IsType<IOException>(ex.InnerException);

        var reloaded = Assert.IsType<ServerConfiguration>(serializer.DeserializeFromFile(typeof(ServerConfiguration), path));
        Assert.Equal("Sentinel-Baseline", reloaded.ServerName);
        Assert.Equal("en-US", reloaded.UICulture);
        Assert.Equal(3, reloaded.LibraryScanFanoutConcurrency);
        Assert.Empty(Directory.GetFiles(configDir, "*.tmp"));
    }

    [Fact]
    public void MyXmlSerializer_SerializeToFile_WhenSuccessful_OverwritesAtomicallyWithoutTempArtifacts()
    {
        var serializer = new MyXmlSerializer();
        var configDir = _appPaths.ConfigurationDirectoryPath;
        Directory.CreateDirectory(configDir);
        var path = Path.Combine(configDir, "system.xml");

        serializer.SerializeToFile(new ServerConfiguration { ServerName = "First" }, path);
        serializer.SerializeToFile(new ServerConfiguration { ServerName = "Second", LibraryScanFanoutConcurrency = 5 }, path);

        var reloaded = Assert.IsType<ServerConfiguration>(serializer.DeserializeFromFile(typeof(ServerConfiguration), path));
        Assert.Equal("Second", reloaded.ServerName);
        Assert.Equal(5, reloaded.LibraryScanFanoutConcurrency);
        Assert.Empty(Directory.GetFiles(configDir, "*.tmp"));
    }

    [Fact]
    public void UpdateBrandingConfiguration_WhenSaveThrowsIOException_DoesNotMutateLiveBrandingOptions()
    {
        var liveBranding = new BrandingOptions
        {
            LoginDisclaimer = "Branding-Baseline",
            CustomCss = "body {}",
            SplashscreenEnabled = false,
            SplashscreenLocation = "/config/splashscreen.png"
        };

        var mockConfigManager = new Mock<IServerConfigurationManager>();
        mockConfigManager.Setup(m => m.GetConfiguration("branding")).Returns(liveBranding);
        mockConfigManager
            .Setup(m => m.SaveConfiguration("branding", It.IsAny<object>()))
            .Throws(new IOException("No space left on device"));

        var controller = new ConfigurationController(mockConfigManager.Object, Mock.Of<IMediaEncoder>());
        var dto = new BrandingOptionsDto
        {
            LoginDisclaimer = "Branding-ENOSPC-UNCOMMITTED",
            CustomCss = "body { color: red; }",
            SplashscreenEnabled = true
        };

        Assert.Throws<IOException>(() => controller.UpdateBrandingConfiguration(dto));

        Assert.Equal("Branding-Baseline", liveBranding.LoginDisclaimer);
        Assert.Equal("body {}", liveBranding.CustomCss);
        Assert.False(liveBranding.SplashscreenEnabled);
        Assert.Equal("/config/splashscreen.png", liveBranding.SplashscreenLocation);
    }

    public sealed class TestNamedOptions
    {
        public string Marker { get; set; } = string.Empty;
    }

    private sealed class TestNamedConfigurationFactory : IConfigurationFactory
    {
        public IEnumerable<ConfigurationStore> GetConfigurations()
        {
            yield return new ConfigurationStore
            {
                Key = "testnamed",
                ConfigurationType = typeof(TestNamedOptions)
            };
        }
    }

    public sealed class FailingMidWritePayload : IXmlSerializable
    {
        public XmlSchema? GetSchema() => null;

        public void ReadXml(XmlReader reader)
        {
        }

        public void WriteXml(XmlWriter writer)
        {
            writer.WriteStartElement("Partial");
            writer.WriteString("truncated-before-enospc");
            writer.Flush();
            throw new IOException("No space left on device");
        }
    }
}
