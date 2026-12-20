"""Tiny Jellyfin client for the trial: first-run setup, library and subtitle requests."""
import json
import sys
import time
import urllib.error
import urllib.request

AUTH = 'MediaBrowser Client="trial", Device="trial", DeviceId="trial", Version="1"'
SERVERS = {"stable": "http://127.0.0.1:18124"}


class Jf:
    def __init__(self, version):
        self.version, self.base, self.token = version, SERVERS[version], None

    def call(self, method, path, body=None, timeout=600, raw=False):
        auth = AUTH + (f', Token="{self.token}"' if self.token else "")
        data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Authorization": auth, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = r.read()
        return out if raw else (json.loads(out) if out else None)

    def wait(self):
        for _ in range(120):
            try:
                if urllib.request.urlopen(self.base + "/health", timeout=3).read() == b"Healthy":
                    return
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(1)
        raise SystemExit(f"{self.version} never became healthy")

    def login(self):
        r = self.call("POST", "/Users/AuthenticateByName", {"Username": "trial", "Pw": "trial"})
        self.token, self.user = r["AccessToken"], r["User"]
        return self

    def setup(self):
        self.wait()
        for _ in range(30):  # the startup API can lag behind /health
            try:
                self.call("GET", "/Startup/User")
                break
            except urllib.error.HTTPError:
                time.sleep(1)
        self.call("POST", "/Startup/Configuration", {"UICulture": "en-US", "MetadataCountryCode": "US", "PreferredMetadataLanguage": "en"})
        self.call("POST", "/Startup/User", {"Name": "trial", "Password": "trial"})
        self.call("POST", "/Startup/RemoteAccess", {"EnableRemoteAccess": True, "EnableAutomaticPortMapping": False})
        self.call("POST", "/Startup/Complete")
        self.login()
        off = [{"Type": t, "MetadataFetchers": [], "MetadataFetcherOrder": [], "ImageFetchers": [], "ImageFetcherOrder": []}
               for t in ("Series", "Season", "Episode")]
        self.call("POST", "/Library/VirtualFolders?name=Shows&collectionType=tvshows&refreshLibrary=true",
                  {"LibraryOptions": {"EnableInternetProviders": False, "PathInfos": [{"Path": "/media"}], "TypeOptions": off,
                                      "ExtractTrickplayImagesDuringLibraryScan": False}})

    def episodes(self):
        for _ in range(120):
            r = self.call("GET", f"/Users/{self.user['Id']}/Items?recursive=true&includeItemTypes=Episode&fields=MediaStreams,MediaSources&sortBy=IndexNumber")
            if len(r["Items"]) == 4 and all(i.get("MediaStreams") for i in r["Items"]):
                return r["Items"]
            time.sleep(1)
        raise SystemExit(f"{self.version}: episodes never appeared")

jf = Jf("stable")
jf.wait()
info = jf.call("GET", "/System/Info/Public")
print(info["Version"], flush=True)
if not info["StartupWizardCompleted"]:
    jf.setup()
else:
    jf.login()
jf.call("POST", "/Library/Refresh")
print([e['IndexNumber'] for e in jf.episodes()])

import os
if os.getenv("SQ_MUSIC"):
    libraries = jf.call("GET", "/Library/VirtualFolders")
    if not any(lib["Name"] == "Records" for lib in libraries):
        off = [{"Type": kind, "MetadataFetchers": [], "MetadataFetcherOrder": [],
                "ImageFetchers": [], "ImageFetcherOrder": []}
               for kind in ("MusicArtist", "MusicAlbum", "Audio")]
        jf.call("POST", "/Library/VirtualFolders?name=Records&collectionType=music&refreshLibrary=true",
                {"LibraryOptions": {"EnableInternetProviders": False, "PathInfos": [{"Path": "/music"}],
                                    "TypeOptions": off}})
    for _ in range(120):
        tracks = jf.call("GET", "/Items?recursive=true&includeItemTypes=Audio")["Items"]
        if len(tracks) == 12 and all(t.get("AlbumId") for t in tracks):
            print("Indexed twelve tracks")
            break
        time.sleep(1)
    else:
        raise SystemExit("Music indexing incomplete")
