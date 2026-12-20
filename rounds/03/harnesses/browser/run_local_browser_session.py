#!/usr/bin/env python3
"""
Round 3 Local Browser & Bombadil 0.9.0 Session Orchestrator for Jellyfin 12.4.0.

Scenarios:
  - b1_prop24: Shared playlist visibility-filtered reordering (`PROP-24`)
      arms: witness ([V1,H1,V2,V3] move 0->1), move_to_end ([V1,V2,H1,V3] move 0->2),
            control ([V1,V2,V3] all-visible move 0->1)
  - b2_prop03: Rejected sole-admin deletion UI reachability & side effects (`PROP-03` / `FAULT-07`)
      arms: witness (sole admin + 1 viewer), single_user (sole admin only),
            two_admins (2 admins, delete second admin control)
  - b3_prop11: BoxSet ordered-set idempotency & reload durability (`PROP-11`)
      arms: sequential_ui (split-call UI control), single_call_dup (ids=A,B,B,C control),
            double_click (rapid double-click modal probe)

Safety & Hygiene Guarantees:
  - Launches a fresh disposable `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
    container bound strictly to `127.0.0.1:<port>` with isolated temp `/config`, `/cache`, `/media`.
  - Pre-authenticates Chrome via Jellyfin's `jellyfin_credentials` localStorage injection
    STRICTLY BEFORE FFmpeg x11grab recording starts (zero credentials/passwords in video).
  - Never writes tokens or passwords into summary JSON, network logs, or tracked repo files.
  - Saves raw Bombadil traces, Chrome profiles, and MP4 captures under `.private/r3-browser/`
    (git-ignored) and ALWAYS tears down Docker, Chrome, FFmpeg, and Xvfb cleanly on exit.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

JELLYFIN_IMAGE = (
    "jellyfin/jellyfin@sha256:"
    "fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771"
)
REPO_ROOT = Path(__file__).resolve().parents[4]
HARNESS_DIR = Path(__file__).resolve().parent
BOMBADIL_BIN = REPO_ROOT / ".tools" / "bombadil"
CHROME_BIN = Path("/usr/bin/google-chrome")

SCENARIO_SPECS = {
    "b1_prop24": HARNESS_DIR / "prop24_playlist_spec.ts",
    "b2_prop03": HARNESS_DIR / "prop03_admin_delete_spec.ts",
    "b3_prop11": HARNESS_DIR / "prop11_boxset_spec.ts",
}

DEFAULT_ARMS = {
    "b1_prop24": "witness",
    "b2_prop03": "witness",
    "b3_prop11": "sequential_ui",
}


# ---------------------------------------------------------------------------
# Minimal RFC 6455 WebSocket + CDP client (Python stdlib only)
# ---------------------------------------------------------------------------


class SimpleCDPClient:
    """Minimal synchronous Chrome DevTools Protocol client over localhost WebSocket."""

    def __init__(self, ws_url: str, timeout: float = 15.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        self._msg_id = 0
        self._buf = bytearray()

        key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(handshake.encode("ascii"))
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise RuntimeError("CDP WebSocket handshake closed unexpectedly")
            response += chunk
        header, rest = response.split(b"\r\n\r\n", 1)
        if b"101" not in header.splitlines()[0]:
            raise RuntimeError(f"CDP WebSocket handshake failed: {header!r}")
        expected_accept = base64.b64encode(
            hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
            ).digest()
        ).decode("ascii")
        if expected_accept.encode("ascii") not in header:
            raise RuntimeError("CDP WebSocket Sec-WebSocket-Accept mismatch")
        self._buf.extend(rest)

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise RuntimeError("CDP WebSocket EOF")
            self._buf.extend(chunk)
        data = bytes(self._buf[:n])
        del self._buf[:n]
        return data

    def _send_frame(self, payload: bytes, opcode: int = 0x1) -> None:
        mask_key = os.urandom(4)
        length = len(payload)
        header = bytearray([0x80 | opcode])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def _recv_message(self) -> str:
        fragments: list[bytes] = []
        while True:
            b1, b2 = self._read_exact(2)
            fin = bool(b1 & 0x80)
            opcode = b1 & 0x0F
            masked = bool(b2 & 0x80)
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            mask_key = self._read_exact(4) if masked else b""
            payload = self._read_exact(length)
            if masked:
                payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
            if opcode == 0x8:
                raise RuntimeError("CDP WebSocket closed by peer")
            if opcode == 0x9:
                self._send_frame(payload, opcode=0xA)
                continue
            if opcode == 0xA:
                continue
            fragments.append(payload)
            if fin:
                return b"".join(fragments).decode("utf-8", errors="replace")

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._msg_id += 1
        req_id = self._msg_id
        msg = {"id": req_id, "method": method, "params": params or {}}
        self._send_frame(json.dumps(msg).encode("utf-8"))
        while True:
            raw = self._recv_message()
            data = json.loads(raw)
            if data.get("id") == req_id:
                if "error" in data:
                    raise RuntimeError(f"CDP error on {method}: {data['error']}")
                return data.get("result", {})

    def eval_js(self, expression: str, await_promise: bool = True) -> Any:
        res = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"CDP JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")


# ---------------------------------------------------------------------------
# Jellyfin HTTP API Client (stdlib only)
# ---------------------------------------------------------------------------


class JellyfinAPI:
    """Thin stdlib HTTP helper for disposable local Jellyfin fixture setup & oracle reads."""

    def __init__(self, base_url: str, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.device_id = f"sq-r3-browser-{uuid.uuid4().hex[:8]}"

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        auth = (
            f'MediaBrowser Client="sq-browser-harness", Device="local-chrome", '
            f'DeviceId="{self.device_id}", Version="1.0.0"'
        )
        if self.token:
            auth += f', Token="{self.token}"'
        headers = {
            "Authorization": auth,
            "Accept": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        query: dict[str, Any] | None = None,
        allow_errors: bool = False,
    ) -> tuple[int, Any]:
        url = f"{self.base_url}{path}"
        if query:
            qs = urllib.parse.urlencode(query, doseq=True)
            url = f"{url}?{qs}"
        data = None
        extra_headers: dict[str, str] = {}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            extra_headers["Content-Type"] = "application/json"
        req = urllib.request.Request(
            url, data=data, method=method, headers=self._headers(extra_headers)
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                if not raw:
                    return resp.status, None
                ctype = resp.headers.get("Content-Type", "")
                if "json" in ctype or raw.startswith((b"{", b"[")):
                    return resp.status, json.loads(raw.decode("utf-8"))
                return resp.status, raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            parsed: Any = raw.decode("utf-8", errors="replace")
            try:
                parsed = json.loads(parsed)
            except Exception:
                pass
            if allow_errors:
                return exc.code, parsed
            raise RuntimeError(f"HTTP {exc.code} on {method} {path}: {parsed}") from exc

    def wait_ready(self, timeout_s: float = 120.0) -> dict[str, Any]:
        deadline = time.time() + timeout_s
        last_err = ""
        streak = 0
        while time.time() < deadline:
            try:
                status, info = self.request("GET", "/System/Info/Public")
                if status == 200 and isinstance(info, dict) and info.get("Version"):
                    streak += 1
                    if streak >= 3:
                        return info
                    time.sleep(1.0)
                    continue
            except Exception as exc:
                last_err = str(exc)
            streak = 0
            time.sleep(1.0)
        raise TimeoutError(f"Jellyfin did not become ready within {timeout_s}s: {last_err}")

    def complete_wizard(self, admin_user: str, admin_password: str) -> None:
        self.request(
            "POST",
            "/Startup/Configuration",
            {
                "UICulture": "en-US",
                "MetadataCountryCode": "US",
                "PreferredMetadataLanguage": "en",
            },
        )
        self.request("GET", "/Startup/FirstUser")
        self.request(
            "POST",
            "/Startup/User",
            {"Name": admin_user, "Password": admin_password},
        )
        self.request(
            "POST",
            "/Startup/RemoteAccess",
            {"EnableRemoteAccess": False, "EnableAutomaticPortMapping": False},
        )
        self.request("POST", "/Startup/Complete")

    def authenticate(self, username: str, password: str) -> dict[str, Any]:
        status, data = self.request(
            "POST",
            "/Users/AuthenticateByName",
            {"Username": username, "Pw": password},
        )
        if status != 200 or not isinstance(data, dict):
            raise RuntimeError(f"Authentication failed for {username}: {status}")
        self.token = data["AccessToken"]
        return data

    def create_user(self, username: str, password: str, is_admin: bool = False) -> dict[str, Any]:
        _, user = self.request(
            "POST", "/Users/New", {"Name": username, "Password": password}
        )
        user_id = user["Id"]
        if is_admin:
            _, full_user = self.request("GET", f"/Users/{user_id}")
            policy = full_user["Policy"]
            policy["IsAdministrator"] = True
            self.request("POST", f"/Users/{user_id}/Policy", policy)
        return user

    def add_movie_library(self, name: str, container_path: str) -> None:
        self.request(
            "POST",
            "/Library/VirtualFolders",
            body={
                "LibraryOptions": {
                    "EnableRealtimeMonitor": False,
                    "SaveLocalMetadata": False,
                    "EnableInternetProviders": False,
                    "TypeOptions": [
                        {
                            "Type": "Movie",
                            "MetadataFetchers": [],
                            "ImageFetchers": [],
                        }
                    ],
                    "PathInfos": [{"Path": container_path}],
                }
            },
            query={
                "name": name,
                "collectionType": "movies",
                "paths": [container_path],
                "refreshLibrary": "true",
            },
        )

    def wait_for_movies(self, expected_names: list[str], timeout_s: float = 90.0) -> dict[str, str]:
        """Trigger refresh and wait until every synthetic movie file is indexed."""
        self.request("POST", "/Library/Refresh")
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            _, data = self.request(
                "GET",
                "/Items",
                query={"Recursive": "true", "IncludeItemTypes": "Movie"},
            )
            items = data.get("Items", []) if isinstance(data, dict) else []
            by_name = {item["Name"]: item["Id"] for item in items if "Name" in item}
            if all(name in by_name for name in expected_names):
                return by_name
            time.sleep(1.5)
        raise TimeoutError(
            f"Timed out waiting for synthetic movies {expected_names} to index"
        )

    def get_library_folder_ids(self) -> dict[str, str]:
        _, folders = self.request("GET", "/Library/VirtualFolders")
        return {f["Name"]: f["ItemId"] for f in folders if "ItemId" in f}

    def restrict_user_folders(self, user_id: str, allowed_folder_ids: list[str], blocked_tags: list[str] | None = None) -> None:
        _, user = self.request("GET", f"/Users/{user_id}")
        policy = user["Policy"]
        policy["EnableAllFolders"] = False
        policy["EnabledFolders"] = allowed_folder_ids
        if blocked_tags:
            policy["BlockedTags"] = blocked_tags
        self.request("POST", f"/Users/{user_id}/Policy", policy)

    def tag_item(self, admin_id: str, item_id: str, tags: list[str]) -> None:
        _, item = self.request("GET", f"/Users/{admin_id}/Items/{item_id}")
        item["Tags"] = tags
        self.request("POST", f"/Items/{item_id}", item)


# ---------------------------------------------------------------------------
# Synthetic media & sanitized network observer helpers
# ---------------------------------------------------------------------------


def generate_synthetic_mp4(dest: Path, color: str) -> None:
    """Create a tiny valid 2-second MP4 file locally via ffmpeg."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s=320x240:d=2:r=10",
        "-c:v",
        "libx264",
        "-t",
        "2",
        "-pix_fmt",
        "yuv420p",
        str(dest),
    ]
    subprocess.run(cmd, check=True)


SANITISED_NET_OBSERVER_JS = r"""
(() => {
  if (window.__sqNetObserverInstalled) return;
  window.__sqNetObserverInstalled = true;
  const KEY = "__sq_net_log";
  function sanitizeUrl(rawUrl) {
    try {
      const u = new URL(String(rawUrl), window.location.origin);
      u.searchParams.delete("api_key");
      u.searchParams.delete("X-Emby-Token");
      return u.pathname + (u.search || "");
    } catch {
      return String(rawUrl).split("api_key=")[0];
    }
  }
  function pushEntry(method, url, status) {
    try {
      const cur = JSON.parse(window.sessionStorage.getItem(KEY) || "[]");
      cur.push({ ts: Date.now(), method: String(method || "GET").toUpperCase(), path: sanitizeUrl(url), status: Number(status || 0) });
      while (cur.length > 80) cur.shift();
      window.sessionStorage.setItem(KEY, JSON.stringify(cur));
    } catch {}
  }
  const origFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const method = (init && init.method) || (typeof input === "object" && input && input.method) || "GET";
    const url = typeof input === "string" ? input : (input && input.url) || "";
    const resp = await origFetch(input, init);
    pushEntry(method, url, resp.status);
    return resp;
  };
  const origOpen = XMLHttpRequest.prototype.open;
  const origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function(method, url, ...rest) {
    this.__sqMethod = method;
    this.__sqUrl = url;
    return origOpen.call(this, method, url, ...rest);
  };
  XMLHttpRequest.prototype.send = function(...args) {
    this.addEventListener("loadend", () => {
      pushEntry(this.__sqMethod || "GET", this.__sqUrl || "", this.status);
    });
    return origSend.apply(this, args);
  };
})();
"""


# ---------------------------------------------------------------------------
# Fixture Builders
# ---------------------------------------------------------------------------


def setup_fixture(
    scenario: str, arm: str, base_url: str, media_root: Path
) -> dict[str, Any]:
    """
    Complete Jellyfin wizard, seed tiny synthetic MP4 files, create exact scenario fixture,
    and return browser bootstrap info (sessionStorage seeds, target route, and oracle metadata).
    """
    admin_pw = f"SqAdm-{uuid.uuid4().hex[:10]}!"
    editor_pw = f"SqEdt-{uuid.uuid4().hex[:10]}!"

    admin_api = JellyfinAPI(base_url)
    pub_info = admin_api.wait_ready()
    if not pub_info.get("StartupWizardCompleted", False):
        admin_api.complete_wizard("admin", admin_pw)
    admin_auth = admin_api.authenticate("admin", admin_pw)
    server_id = admin_auth["ServerId"]
    admin_id = admin_auth["User"]["Id"]

    if scenario == "b1_prop24":
        # Public library visible to editor; restricted library visible ONLY to owner (admin)
        generate_synthetic_mp4(media_root / "public" / "V1_Alpha.mp4", "blue")
        generate_synthetic_mp4(media_root / "public" / "V2_Beta.mp4", "green")
        generate_synthetic_mp4(media_root / "public" / "V3_Gamma.mp4", "red")
        generate_synthetic_mp4(media_root / "restricted" / "H1_Hidden.mp4", "yellow")

        admin_api.add_movie_library("PublicMovies", "/media/public")
        admin_api.add_movie_library("RestrictedMovies", "/media/restricted")
        movies = admin_api.wait_for_movies(
            ["V1_Alpha", "V2_Beta", "V3_Gamma", "H1_Hidden"]
        )
        folders = admin_api.get_library_folder_ids()

        editor_user = admin_api.create_user("editor", editor_pw, is_admin=False)
        editor_id = editor_user["Id"]
        # BaseItem.IsVisible(user) checks IsParentalAllowed(user) (BlockedTags / MaxParentalRatingScore),
        # while EnabledFolders governs library browsing (IsVisibleStandalone). Set BOTH so H1_Hidden is
        # genuinely invisible to editor inside Playlist.GetPlaylistItems / MoveItemAsync!
        admin_api.tag_item(admin_id, movies["H1_Hidden"], ["HiddenForEditor"])
        admin_api.restrict_user_folders(
            editor_id, [folders["PublicMovies"]], blocked_tags=["HiddenForEditor"]
        )

        editor_api = JellyfinAPI(base_url)
        editor_auth = editor_api.authenticate("editor", editor_pw)

        if arm == "witness":
            initial_ids = [
                movies["V1_Alpha"],
                movies["H1_Hidden"],
                movies["V2_Beta"],
                movies["V3_Gamma"],
            ]
            playlist_name = "SharedOrderMix_Witness"
            pref_from, pref_to = 0, 1
        elif arm == "move_to_end":
            initial_ids = [
                movies["V1_Alpha"],
                movies["V2_Beta"],
                movies["H1_Hidden"],
                movies["V3_Gamma"],
            ]
            playlist_name = "SharedOrderMix_End"
            pref_from, pref_to = 0, 2
        elif arm == "control":
            initial_ids = [
                movies["V1_Alpha"],
                movies["V2_Beta"],
                movies["V3_Gamma"],
            ]
            playlist_name = "AllVisibleMix_Control"
            pref_from, pref_to = 0, 1
        else:
            raise ValueError(f"Unknown arm for b1_prop24: {arm}")

        _, pl = admin_api.request(
            "POST",
            "/Playlists",
            {
                "Name": playlist_name,
                "Ids": initial_ids,
                "UserId": admin_id,
                "IsPublic": False,
                "Users": [{"UserId": editor_id, "CanEdit": True}],
            },
        )
        playlist_id = pl["Id"]
        # Ensure explicit CanEdit permission on the shared playlist
        admin_api.request(
            "POST",
            f"/Playlists/{playlist_id}/Users/{editor_id}",
            {"CanEdit": True},
        )

        # Capture pre-move projections for independent owner/editor API oracle
        _, owner_pre = admin_api.request(
            "GET", f"/Playlists/{playlist_id}/Items", query={"userId": admin_id}
        )
        _, editor_pre = editor_api.request(
            "GET", f"/Playlists/{playlist_id}/Items", query={"userId": editor_id}
        )

        return {
            "server_id": server_id,
            "server_name": pub_info.get("ServerName", "Jellyfin"),
            "browser_user": "editor",
            "browser_user_id": editor_id,
            "browser_token": editor_auth["AccessToken"],
            "browser_password": editor_pw,
            "admin_api": admin_api,
            "editor_api": editor_api,
            "target_route": f"details?id={playlist_id}",
            "session_storage": {
                "__sq_prop24_config": {
                    "arm": arm,
                    "playlistId": playlist_id,
                    "preferredFromIdx": pref_from,
                    "preferredToIdx": pref_to,
                }
            },
            "meta": {
                "playlistId": playlist_id,
                "playlistName": playlist_name,
                "movies": movies,
                "ownerPreIds": [i["Id"] for i in owner_pre.get("Items", [])],
                "editorPreIds": [i["Id"] for i in editor_pre.get("Items", [])],
                "hiddenIds": [movies["H1_Hidden"]] if arm != "control" else [],
            },
        }

    if scenario == "b2_prop03":
        generate_synthetic_mp4(media_root / "public" / "V1_Alpha.mp4", "blue")
        generate_synthetic_mp4(media_root / "public" / "V2_Beta.mp4", "green")
        admin_api.add_movie_library("PublicMovies", "/media/public")
        movies = admin_api.wait_for_movies(["V1_Alpha", "V2_Beta"])

        target_user_id = admin_id
        target_user_name = "admin"
        expected_rejection = True
        secondary_user_id = None

        if arm == "witness":
            viewer = admin_api.create_user("viewer", editor_pw, is_admin=False)
            secondary_user_id = viewer["Id"]
        elif arm == "single_user":
            pass
        elif arm == "two_admins":
            admin2 = admin_api.create_user("admin2", editor_pw, is_admin=True)
            target_user_id = admin2["Id"]
            target_user_name = "admin2"
            expected_rejection = False
            secondary_user_id = admin2["Id"]
        else:
            raise ValueError(f"Unknown arm for b2_prop03: {arm}")

        _, priv_pl = admin_api.request(
            "POST",
            "/Playlists",
            {
                "Name": "AdminWeekendMix",
                "Ids": [movies["V1_Alpha"], movies["V2_Beta"]],
                "UserId": admin_id,
                "IsPublic": False,
            },
        )
        shared_pl_id = None
        if secondary_user_id and arm == "witness":
            _, shared_pl = admin_api.request(
                "POST",
                "/Playlists",
                {
                    "Name": "FamilyMix",
                    "Ids": [movies["V1_Alpha"]],
                    "UserId": admin_id,
                    "IsPublic": False,
                    "Users": [{"UserId": secondary_user_id, "CanEdit": True}],
                },
            )
            shared_pl_id = shared_pl["Id"]

        return {
            "server_id": server_id,
            "server_name": pub_info.get("ServerName", "Jellyfin"),
            "browser_user": "admin",
            "browser_user_id": admin_id,
            "browser_token": admin_auth["AccessToken"],
            "browser_password": admin_pw,
            "admin_api": admin_api,
            "admin_password": admin_pw,
            "target_route": "dashboard/users",
            "session_storage": {
                "__sq_prop03_intent": {
                    "seq": 0,
                    "arm": arm,
                    "phase": "navigated_users",
                    "targetUserId": target_user_id,
                    "targetUserName": target_user_name,
                    "expectedRejection": expected_rejection,
                    "prePlaylists": ["AdminWeekendMix"],
                    "deleteAffordanceSeen": False,
                    "deleteControlEligibleCount": 0,
                    "deleteAttempted": False,
                    "hashPrefix": "#!/",
                }
            },
            "meta": {
                "adminId": admin_id,
                "targetUserId": target_user_id,
                "targetUserName": target_user_name,
                "privatePlaylistId": priv_pl["Id"],
                "sharedPlaylistId": shared_pl_id,
                "expectedRejection": expected_rejection,
            },
        }

    if scenario == "b3_prop11":
        generate_synthetic_mp4(media_root / "public" / "M1_Alpha.mp4", "blue")
        generate_synthetic_mp4(media_root / "public" / "M2_Beta.mp4", "green")
        generate_synthetic_mp4(media_root / "public" / "M3_Gamma.mp4", "red")
        generate_synthetic_mp4(media_root / "public" / "M4_Delta.mp4", "yellow")

        admin_api.add_movie_library("PublicMovies", "/media/public")
        movies = admin_api.wait_for_movies(
            ["M1_Alpha", "M2_Beta", "M3_Gamma", "M4_Delta"]
        )
        folders = admin_api.get_library_folder_ids()
        movies_folder_id = folders["PublicMovies"]

        # Create initial BoxSet with [M1_Alpha]
        _, col = admin_api.request(
            "POST",
            "/Collections",
            query={"name": "SciFiBox", "ids": [movies["M1_Alpha"]]},
        )
        collection_id = col["Id"]

        # Pin DisplayOrder to Default so collection card ordering is stable
        _, col_item = admin_api.request("GET", f"/Users/{admin_id}/Items/{collection_id}")
        col_item["DisplayOrder"] = "Default"
        admin_api.request("POST", f"/Items/{collection_id}", col_item)

        if arm == "single_call_dup":
            # OpenAI's PROP-11 single-request duplicate payload: ids=A,B,B,C
            ids_csv = ",".join(
                [
                    movies["M1_Alpha"],
                    movies["M2_Beta"],
                    movies["M2_Beta"],
                    movies["M3_Gamma"],
                ]
            )
            admin_api.request(
                "POST",
                f"/Collections/{collection_id}/Items",
                query={"ids": ids_csv},
            )
            expected_ids = [movies["M1_Alpha"], movies["M2_Beta"], movies["M3_Gamma"]]
            pending_adds: list[str] = []
        elif arm == "sequential_ui":
            # Re-add already-present M1_Alpha (idempotency check) + add M2_Beta & M3_Gamma
            expected_ids = [movies["M1_Alpha"]]
            pending_adds = [movies["M1_Alpha"], movies["M2_Beta"], movies["M3_Gamma"]]
        elif arm == "double_click":
            expected_ids = [movies["M1_Alpha"]]
            pending_adds = [movies["M4_Delta"]]
        else:
            raise ValueError(f"Unknown arm for b3_prop11: {arm}")

        collection_route = f"details?id={collection_id}"
        library_route = f"movies.html?topParentId={movies_folder_id}"

        return {
            "server_id": server_id,
            "server_name": pub_info.get("ServerName", "Jellyfin"),
            "browser_user": "admin",
            "browser_user_id": admin_id,
            "browser_token": admin_auth["AccessToken"],
            "browser_password": admin_pw,
            "admin_api": admin_api,
            "target_route": collection_route,
            "session_storage": {
                "__sq_prop11_model": {
                    "seq": 1,
                    "arm": arm,
                    "collectionId": collection_id,
                    "collectionName": "SciFiBox",
                    "moviesLibraryUrl": f"{base_url}/web/index.html#!/{library_route}",
                    "collectionUrl": f"{base_url}/web/index.html#!/{collection_route}",
                    "expectedIds": expected_ids,
                    "expectedTitles": [],
                    "pendingAddIds": pending_adds,
                    "phase": "init",
                    "reloadCount": 0,
                    "targetReloads": 2,
                }
            },
            "meta": {
                "collectionId": collection_id,
                "movies": movies,
                "initialExpectedIds": expected_ids,
                "pendingAddIds": pending_adds,
            },
        }

    raise ValueError(f"Unsupported scenario: {scenario}")


# ---------------------------------------------------------------------------
# Chrome pre-authentication (strictly BEFORE FFmpeg recording starts)
# ---------------------------------------------------------------------------


def wait_for_cdp_port(profile_dir: Path, chrome_proc: subprocess.Popen[Any]) -> int:
    port_file = profile_dir / "DevToolsActivePort"
    deadline = time.time() + 20.0
    while time.time() < deadline:
        if chrome_proc.poll() is not None:
            raise RuntimeError(f"Chrome exited early with code {chrome_proc.returncode}")
        if port_file.exists():
            lines = port_file.read_text().splitlines()
            if lines and lines[0].strip().isdigit():
                return int(lines[0].strip())
        time.sleep(0.1)
    raise TimeoutError("Timed out waiting for Chrome DevToolsActivePort")


def get_page_ws_url(cdp_port: int) -> str:
    deadline = time.time() + 15.0
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{cdp_port}/json/list", timeout=5
            ) as resp:
                targets = json.loads(resp.read().decode("utf-8"))
            for t in targets:
                if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                    return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.2)
    raise TimeoutError("No inspectable Chrome page target found")


def pre_authenticate_browser(
    cdp_port: int, base_url: str, fixture: dict[str, Any]
) -> str:
    """
    Inject Jellyfin Web `jellyfin_credentials` into localStorage and seed scenario
    sessionStorage BEFORE FFmpeg recording begins, so ZERO passwords or login screens
    appear in any recorded footage. Returns the final resolved target URL.
    """
    ws_url = get_page_ws_url(cdp_port)
    cdp = SimpleCDPClient(ws_url)
    try:
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": SANITISED_NET_OBSERVER_JS},
        )
        # Load origin first so localStorage/sessionStorage are scoped to 127.0.0.1:<port>
        cdp.call("Page.navigate", {"url": f"{base_url}/web/index.html"})
        time.sleep(2.5)

        creds = {
            "Servers": [
                {
                    "ManualAddress": base_url,
                    "LocalAddress": base_url,
                    "Id": fixture["server_id"],
                    "Name": fixture["server_name"],
                    "UserId": fixture["browser_user_id"],
                    "AccessToken": fixture["browser_token"],
                    "DateLastAccessed": int(time.time() * 1000),
                }
            ]
        }
        creds_json = json.dumps(creds)
        cdp.eval_js(
            f"window.localStorage.setItem('jellyfin_credentials', {json.dumps(creds_json)});"
            f"window.localStorage.setItem('_deviceId2', {json.dumps(uuid.uuid4().hex)});"
            f"{SANITISED_NET_OBSERVER_JS}"
            "true;"
        )

        # Detect router hash prefix (`#!/` vs `#/`) from Jellyfin Web
        detected_hash = cdp.eval_js("window.location.hash || ''") or ""
        hash_prefix = "#!/" if detected_hash.startswith("#!/") or not detected_hash else "#/"

        # Seed sessionStorage configs (updating hash prefix if needed)
        for key, value in fixture["session_storage"].items():
            if isinstance(value, dict) and "hashPrefix" in value:
                value["hashPrefix"] = hash_prefix
            cdp.eval_js(
                f"window.sessionStorage.setItem({json.dumps(key)}, {json.dumps(json.dumps(value))}); true;"
            )

        target_url = f"{base_url}/web/index.html{hash_prefix}{fixture['target_route']}"
        cdp.call("Page.navigate", {"url": target_url})

        # Wait until authenticated page settles (and fallback to pre-video login if needed)
        deadline = time.time() + 25.0
        fallback_attempted = False
        while time.time() < deadline:
            state = cdp.eval_js(
                """(() => ({
                  hash: window.location.hash || "",
                  onLogin: (window.location.hash || "").toLowerCase().includes("login")
                    || Boolean(document.querySelector("#loginPage:not(.hide), .manualLoginForm")),
                  loading: Boolean(document.querySelector(".docspinner:not(.hide), .loading-indicator:not(.hide)")),
                  hasContent: Boolean(document.querySelector(".listItem, .card, .detailPageContent, .itemsContainer"))
                }))()"""
            )
            if isinstance(state, dict) and not state.get("onLogin") and not state.get("loading") and state.get("hasContent"):
                return target_url
            if isinstance(state, dict) and state.get("onLogin") and not fallback_attempted:
                # Pre-video login fallback (FFmpeg has NOT started yet)
                fallback_attempted = True
                cdp.eval_js(
                    f"""(() => {{
                      const u = document.querySelector("#txtManualName, input[name='username']");
                      const p = document.querySelector("#txtManualPassword, input[type='password']");
                      const btn = document.querySelector("button[type='submit'], .btnSubmit");
                      if (u && p && btn) {{
                        u.value = {json.dumps(fixture["browser_user"])};
                        u.dispatchEvent(new Event("input", {{ bubbles: true }}));
                        p.value = {json.dumps(fixture["browser_password"])};
                        p.dispatchEvent(new Event("input", {{ bubbles: true }}));
                        btn.click();
                        return true;
                      }}
                      return false;
                    }})()"""
                )
                time.sleep(2.5)
                cdp.call("Page.navigate", {"url": target_url})
            time.sleep(0.5)
        return target_url
    finally:
        cdp.close()


def read_browser_session_diagnostics(cdp_port: int) -> dict[str, Any]:
    """Read sanitized network log and spec sessionStorage keys after Bombadil finishes."""
    try:
        ws_url = get_page_ws_url(cdp_port)
        cdp = SimpleCDPClient(ws_url, timeout=8.0)
        try:
            return (
                cdp.eval_js(
                    """(() => {
                      const out = {};
                      for (const k of ["__sq_net_log", "__sq_prop24_intent", "__sq_prop03_intent", "__sq_prop11_model"]) {
                        try {
                          const raw = window.sessionStorage.getItem(k);
                          if (raw) out[k] = JSON.parse(raw);
                        } catch {}
                      }
                      out.finalHash = window.location.hash || "";
                      return out;
                    })()"""
                )
                or {}
            )
        finally:
            cdp.close()
    except Exception as exc:
        return {"diagnosticsError": str(exc)}


# ---------------------------------------------------------------------------
# Independent Backend Oracle Post-Checks
# ---------------------------------------------------------------------------


def run_backend_oracle(
    scenario: str, arm: str, base_url: str, fixture: dict[str, Any]
) -> dict[str, Any]:
    """Query the Jellyfin backend directly after Bombadil finishes (independent of UI)."""
    admin_api: JellyfinAPI = fixture["admin_api"]
    meta = fixture["meta"]

    if scenario == "b1_prop24":
        pl_id = meta["playlistId"]
        editor_api: JellyfinAPI = fixture["editor_api"]
        _, owner_post = admin_api.request(
            "GET", f"/Playlists/{pl_id}/Items", query={"userId": admin_api.request("GET", "/Users/Me")[1]["Id"]}
        )
        _, editor_post = editor_api.request(
            "GET", f"/Playlists/{pl_id}/Items", query={"userId": fixture["browser_user_id"]}
        )
        owner_post_ids = [i["Id"] for i in owner_post.get("Items", [])]
        editor_post_ids = [i["Id"] for i in editor_post.get("Items", [])]
        hidden_set = set(meta["hiddenIds"])
        pre_hidden_subseq = [x for x in meta["ownerPreIds"] if x in hidden_set]
        post_hidden_subseq = [x for x in owner_post_ids if x in hidden_set]
        return {
            "ownerPreIds": meta["ownerPreIds"],
            "ownerPostIds": owner_post_ids,
            "editorPreIds": meta["editorPreIds"],
            "editorPostIds": editor_post_ids,
            "ownerMultisetPreserved": sorted(meta["ownerPreIds"]) == sorted(owner_post_ids),
            "hiddenSubsequencePreserved": pre_hidden_subseq == post_hidden_subseq,
        }

    if scenario == "b2_prop03":
        # Check whether the original admin token still works AND whether fresh relogin works
        old_token_status, _ = admin_api.request("GET", "/Users/Me", allow_errors=True)
        fresh_api = JellyfinAPI(base_url)
        fresh_auth = fresh_api.authenticate("admin", fixture["admin_password"])
        fresh_admin_id = fresh_auth["User"]["Id"]
        _, users = fresh_api.request("GET", "/Users")
        user_names = [u["Name"] for u in users] if isinstance(users, list) else []
        pl_status, _ = fresh_api.request(
            "GET",
            f"/Users/{fresh_admin_id}/Items/{meta['privatePlaylistId']}",
            allow_errors=True,
        )
        return {
            "priorAdminTokenStatus": old_token_status,
            "reloginSucceeded": True,
            "remainingUsers": user_names,
            "privatePlaylistStatusAfterRelogin": pl_status,
        }

    if scenario == "b3_prop11":
        col_id = meta["collectionId"]
        _, me = admin_api.request("GET", "/Users/Me")
        _, items_resp = admin_api.request(
            "GET",
            "/Items",
            query={"ParentId": col_id, "UserId": me["Id"]},
        )
        items = items_resp.get("Items", []) if isinstance(items_resp, dict) else []
        item_ids = [i["Id"] for i in items]
        return {
            "collectionId": col_id,
            "apiChildIds": item_ids,
            "apiChildNames": [i["Name"] for i in items],
            "apiHasDuplicateIds": len(set(item_ids)) != len(item_ids),
        }

    return {}


# ---------------------------------------------------------------------------
# Main Session Orchestration
# ---------------------------------------------------------------------------


def parse_bombadil_trace(trace_path: Path) -> dict[str, Any]:
    if not trace_path.exists():
        return {"states": 0, "violations": [], "eligibleCount": 0}
    raw = subprocess.check_output(
        [str(BOMBADIL_BIN), "trace", str(trace_path), "--json"], text=True
    )
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    violations: list[dict[str, Any]] = []
    eligible_count = 0
    last_view: Any = None
    for row in rows:
        meta = row.get("metadata") or {}
        for v in meta.get("violations") or []:
            violations.append({"stateIndex": row.get("index"), "name": v.get("name"), "detail": v})
        for snap in meta.get("snapshots") or []:
            if snap.get("name") == "view":
                val = snap.get("value") or {}
                last_view = val
                if (
                    val.get("eligibleReloadCheck")
                    or val.get("eligibleSessionCheck")
                    or val.get("eligiblePlaylistCheck")
                    or val.get("eligibleCheck")
                ):
                    eligible_count += 1
    return {
        "states": len(rows),
        "eligibleCount": eligible_count,
        "violationNames": sorted({v["name"] for v in violations if v.get("name")}),
        "violationsCount": len(violations),
        "firstViolation": violations[0] if violations else None,
        "lastView": last_view,
    }


def stop_process_gracefully(proc: subprocess.Popen[Any] | None, sig: int = signal.SIGTERM) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.send_signal(sig)
        proc.wait(timeout=10)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=5)
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a disposable local Jellyfin 12.4.0 + Bombadil 0.9.0 browser session."
    )
    parser.add_argument(
        "--scenario",
        required=True,
        choices=sorted(SCENARIO_SPECS.keys()),
        help="Browser scenario to execute.",
    )
    parser.add_argument(
        "--arm",
        default=None,
        help="Scenario arm (defaults to primary arm for the selected scenario).",
    )
    parser.add_argument("--port", type=int, default=18096, help="Localhost port for Jellyfin.")
    parser.add_argument("--time-limit", default="45s", help="Bombadil time limit (e.g. 45s).")
    parser.add_argument("--display", default=":99", help="Xvfb display number when recording video.")
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Output directory (defaults to .private/r3-browser/<scenario>-<arm>-<timestamp>).",
    )
    parser.add_argument(
        "--record-video",
        action="store_true",
        help="Record unobstructed 1280x720 MP4 footage via Xvfb + FFmpeg (starts strictly after login).",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run Chrome in headless mode (incompatible with --record-video).",
    )
    args = parser.parse_args()

    if args.record_video and args.headless:
        parser.error("--record-video requires headed Chrome on Xvfb (cannot combine with --headless)")

    arm = args.arm or DEFAULT_ARMS[args.scenario]
    spec_path = SCENARIO_SPECS[args.scenario]
    if not BOMBADIL_BIN.exists():
        raise FileNotFoundError(f"Bombadil binary not found at {BOMBADIL_BIN}")
    if not CHROME_BIN.exists():
        raise FileNotFoundError(f"Chrome binary not found at {CHROME_BIN}")

    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out_dir = (
        Path(args.out_dir).resolve()
        if args.out_dir
        else (REPO_ROOT / ".private" / "r3-browser" / f"{args.scenario}-{arm}-{ts}").resolve()
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(out_dir, 0o700)

    container_name = f"sq-r3-jf-{args.scenario}-{uuid.uuid4().hex[:8]}"
    tmp_root = Path(tempfile.mkdtemp(prefix=f"sq-r3-{args.scenario}-"))
    config_dir = tmp_root / "config"
    cache_dir = tmp_root / "cache"
    media_dir = tmp_root / "media"
    profile_dir = out_dir / "chrome-profile"
    for d in (config_dir, cache_dir, media_dir, profile_dir):
        d.mkdir(parents=True, exist_ok=True)

    xvfb_proc: subprocess.Popen[Any] | None = None
    chrome_proc: subprocess.Popen[Any] | None = None
    ffmpeg_proc: subprocess.Popen[Any] | None = None
    container_started = False

    base_url = f"http://127.0.0.1:{args.port}"
    video_path = out_dir / "session.mp4" if args.record_video else None
    trace_path = out_dir / "trace.bin"
    symbols_path = out_dir / "coverage-symbols.jsonl"
    actions_path = out_dir / "action-templates.jsonl"

    try:
        # 1. Start disposable Jellyfin 12.4.0 container bound to 127.0.0.1:<port>
        docker_cmd = [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            container_name,
            "-p",
            f"127.0.0.1:{args.port}:8096",
            "-v",
            f"{config_dir}:/config",
            "-v",
            f"{cache_dir}:/cache",
            "-v",
            f"{media_dir}:/media",
            JELLYFIN_IMAGE,
        ]
        subprocess.run(docker_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        container_started = True

        # 2. Seed synthetic media + complete startup wizard + create scenario fixture
        fixture = setup_fixture(args.scenario, arm, base_url, media_dir)

        # 3. Start Xvfb if running headed / recording video
        chrome_env = os.environ.copy()
        if not args.headless:
            xvfb_proc = subprocess.Popen(
                [
                    "Xvfb",
                    args.display,
                    "-screen",
                    "0",
                    "1280x720x24",
                    "-ac",
                    "-nolisten",
                    "tcp",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(1.0)
            chrome_env["DISPLAY"] = args.display

        # 4. Launch disposable Chrome with remote debugging enabled
        # Disable Chrome's password-save bubble so footage stays 100% unobstructed.
        default_dir = profile_dir / "Default"
        default_dir.mkdir(parents=True, exist_ok=True)
        (default_dir / "Preferences").write_text(
            json.dumps(
                {
                    "credentials_enable_service": False,
                    "profile": {"password_manager_enabled": False},
                }
            ),
            encoding="utf-8",
        )
        chrome_cmd = [
            str(CHROME_BIN),
            "--remote-debugging-port=0",
            f"--user-data-dir={profile_dir}",
            "--window-size=1280,720",
            "--window-position=0,0",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-sync",
            "--disable-infobars",
            "--disable-features=PasswordManagerOnboarding,PasswordLeakDetection",
            "--password-store=basic",
            "--autoplay-policy=no-user-gesture-required",
        ]
        if args.headless:
            chrome_cmd.append("--headless=new")
        chrome_cmd.append("about:blank")

        chrome_proc = subprocess.Popen(
            chrome_cmd,
            env=chrome_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cdp_port = wait_for_cdp_port(profile_dir, chrome_proc)

        # 5. Pre-authenticate Chrome via localStorage BEFORE FFmpeg recording starts
        target_url = pre_authenticate_browser(cdp_port, base_url, fixture)

        # 6. Start FFmpeg x11grab recording strictly AFTER authentication & initial load
        if args.record_video and video_path is not None:
            ffmpeg_cmd = [
                "ffmpeg",
                "-y",
                "-loglevel",
                "warning",
                "-f",
                "x11grab",
                "-framerate",
                "20",
                "-video_size",
                "1280x720",
                "-i",
                f"{args.display}.0",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                str(video_path),
            ]
            ffmpeg_proc = subprocess.Popen(
                ffmpeg_cmd,
                env=chrome_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            time.sleep(0.5)

        # 7. Run Bombadil 0.9.0 against the already-open authenticated tab
        bombadil_cmd = [
            str(BOMBADIL_BIN),
            "browser",
            "test-external",
            "--remote-debugger",
            f"http://127.0.0.1:{cdp_port}",
            "--width",
            "1280",
            "--height",
            "720",
            "--output-path",
            str(trace_path),
            "--coverage-symbols",
            str(symbols_path),
            "--action-templates",
            str(actions_path),
            "--exit-on-violation",
            "--time-limit",
            args.time_limit,
            target_url,
            str(spec_path),
        ]
        bombadil_res = subprocess.run(
            bombadil_cmd,
            capture_output=True,
            text=True,
            timeout=600,
        )

        # Keep recording 1.5s after final state so reload/snapback is clearly visible
        if ffmpeg_proc is not None:
            time.sleep(1.5)
            stop_process_gracefully(ffmpeg_proc, sig=signal.SIGINT)
            ffmpeg_proc = None

        # 8. Collect sanitized browser diagnostics, Bombadil trace summary, and backend oracle
        browser_diag = read_browser_session_diagnostics(cdp_port)
        trace_summary = parse_bombadil_trace(trace_path)
        backend_oracle = run_backend_oracle(args.scenario, arm, base_url, fixture)

        summary = {
            "scenario": args.scenario,
            "arm": arm,
            "targetImage": JELLYFIN_IMAGE,
            "specFile": str(spec_path.relative_to(REPO_ROOT)),
            "targetUrl": target_url,
            "bombadilExitCode": bombadil_res.returncode,
            "tracePath": str(trace_path),
            "videoPath": str(video_path) if video_path and video_path.exists() else None,
            "traceSummary": trace_summary,
            "browserDiagnostics": browser_diag,
            "backendOracle": backend_oracle,
            "bombadilStdoutTail": bombadil_res.stdout[-2000:],
            "bombadilStderrTail": bombadil_res.stderr[-2000:],
        }
        summary_path = out_dir / "summary.json"
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"summaryPath": str(summary_path), **summary}, indent=2))
        return 0 if bombadil_res.returncode in (0, 2) else bombadil_res.returncode

    finally:
        stop_process_gracefully(ffmpeg_proc, sig=signal.SIGINT)
        stop_process_gracefully(chrome_proc, sig=signal.SIGTERM)
        stop_process_gracefully(xvfb_proc, sig=signal.SIGTERM)
        if container_started:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
