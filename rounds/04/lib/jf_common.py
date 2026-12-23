#!/usr/bin/env python3
"""
Shared disposable Jellyfin 12.4.0 reproduction runtime for Round 4 evidence packages.

Zero third-party Python dependencies (Python 3 stdlib only).
- Pins Jellyfin 12.4.0 by digest (commit 83d0d0e7f76e23e2e085c8ff67d28b772d35967d).
- Runs containers bound strictly to 127.0.0.1 on an ephemeral free port.
- Runs as host UID:GID by default so SQLite/XML inspection and cleanup need no sudo.
- Always tears down containers and temporary directories on normal exit or signal.
- Never writes tokens, passwords, or API keys into saved evidence JSON.
"""

from __future__ import annotations

import atexit
import glob
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

JELLYFIN_VERSION = "12.4.0"
JELLYFIN_COMMIT = "83d0d0e7f76e23e2e085c8ff67d28b772d35967d"
JELLYFIN_IMAGE = (
    "jellyfin/jellyfin@sha256:"
    "fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771"
)
JELLYFIN_CONFIG_ID = (
    "sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb"
)

_ACTIVE_CONTAINERS: set[str] = set()
_ACTIVE_TMPDIRS: set[str] = set()
_CLEANUP_REGISTERED = False


def _cleanup_all() -> None:
    for name in list(_ACTIVE_CONTAINERS):
        subprocess.run(
            ["docker", "rm", "-f", name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        _ACTIVE_CONTAINERS.discard(name)
    for path in list(_ACTIVE_TMPDIRS):
        shutil.rmtree(path, ignore_errors=True)
        _ACTIVE_TMPDIRS.discard(path)


def _register_cleanup() -> None:
    global _CLEANUP_REGISTERED
    if _CLEANUP_REGISTERED:
        return
    _CLEANUP_REGISTERED = True
    atexit.register(_cleanup_all)

    def _handle_sig(signum: int, _frame: Any) -> None:
        _cleanup_all()
        sys.exit(128 + signum)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_sig)
        except Exception:
            pass


def gid(value: Any) -> str:
    return str(value or "").replace("-", "").lower()


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def require_tools(*tools: str) -> None:
    missing = [t for t in tools if shutil.which(t) is None]
    if missing:
        raise RuntimeError(f"Missing required tools on PATH: {', '.join(missing)}")


def check_docker_ready() -> None:
    require_tools("docker")
    p = subprocess.run(
        ["docker", "image", "inspect", JELLYFIN_IMAGE],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    if p.returncode != 0:
        raise RuntimeError(
            f"Pinned image {JELLYFIN_IMAGE} not found locally. "
            f"Run: docker pull {JELLYFIN_IMAGE}\n({p.stderr.strip()})"
        )


def make_synthetic_mp4(
    dest: Path,
    color: str = "steelblue",
    duration_s: int = 12,
    size: str = "640x360",
    with_audio: bool = True,
) -> Path:
    """Create a small, deterministic H.264/AAC MP4 via ffmpeg."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s={size}:r=24:d={duration_s}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_s}"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
    ]
    if with_audio:
        cmd += ["-c:a", "aac", "-b:a", "64k"]
    cmd.append(str(dest))
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {dest}: {p.stderr[-400:]}")
    return dest


def ffprobe_bytes(data: bytes) -> dict[str, Any]:
    """Probe an in-memory MPEG-TS or MP4 payload with ffprobe."""
    if not data:
        return {"valid": False, "size": 0, "returncode": None, "streams": [], "duration": None}
    with tempfile.NamedTemporaryFile(suffix=".ts", delete=False) as tf:
        tf.write(data)
        tmp_path = tf.name
    try:
        p = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration,size:stream=codec_type,codec_name",
                "-of",
                "json",
                tmp_path,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=20,
        )
        info: dict[str, Any] = {}
        try:
            info = json.loads(p.stdout) if p.stdout.strip() else {}
        except Exception:
            pass
        streams = [
            f"{s.get('codec_type')}:{s.get('codec_name')}"
            for s in info.get("streams", [])
        ]
        dur = (info.get("format") or {}).get("duration")
        return {
            "valid": p.returncode == 0 and len(streams) > 0,
            "size": len(data),
            "returncode": p.returncode,
            "streams": streams,
            "duration": float(dur) if dur is not None else None,
            "stderr": p.stderr.strip()[:200],
        }
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def db_query(config_dir: Path | str, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Read-only SQLite snapshot query (copies db + wal + shm to a temp directory)."""
    config_dir = Path(config_dir)
    src = config_dir / "data" / "jellyfin.db"
    if not src.exists():
        return []
    tmp = tempfile.mkdtemp(prefix="jf-r4-db-")
    try:
        for sfx in ("", "-wal", "-shm"):
            p = Path(str(src) + sfx)
            if p.exists():
                shutil.copy2(p, Path(tmp) / ("jellyfin.db" + sfx))
        con = sqlite3.connect(f"file:{Path(tmp) / 'jellyfin.db'}?mode=ro", uri=True)
        try:
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute(sql, params).fetchall()]
        finally:
            con.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def parse_xml_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "size": 0, "valid_xml": False, "error": "missing"}
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    try:
        root = ET.fromstring(raw)
        return {
            "exists": True,
            "size": len(raw),
            "valid_xml": True,
            "root_tag": root.tag,
            "server_name": root.findtext("ServerName"),
            "wizard_completed": root.findtext("IsStartupWizardCompleted"),
            "ui_culture": root.findtext("UICulture"),
            "tail": text[-120:],
        }
    except ET.ParseError as exc:
        return {
            "exists": True,
            "size": len(raw),
            "valid_xml": False,
            "error": str(exc),
            "tail": text[-120:],
        }


def latest_log_tail(config_dir: Path | str, max_chars: int = 4000) -> str:
    logs = sorted(
        glob.glob(str(Path(config_dir) / "log" / "log_*.log")),
        key=os.path.getmtime,
    )
    if not logs:
        return ""
    return Path(logs[-1]).read_text(errors="replace")[-max_chars:]


SENSITIVE_KEYS = {
    "accesstoken",
    "token",
    "apikey",
    "api_key",
    "password",
    "pw",
    "secret",
    "authorization",
}


def sanitize_for_evidence(obj: Any) -> Any:
    """Recursively scrub any token/password/secret values before persisting evidence."""
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if str(k).lower() in SENSITIVE_KEYS:
                out[k] = "<REDACTED>"
            else:
                out[k] = sanitize_for_evidence(v)
        return out
    if isinstance(obj, list):
        return [sanitize_for_evidence(x) for x in obj]
    return obj


class JellyfinClient:
    """Minimal stdlib HTTP client for Jellyfin 12.4.0."""

    def __init__(
        self,
        base_url: str,
        token: str | None = None,
        device_id: str | None = None,
        client_name: str = "Round4Repro",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.device_id = device_id or f"r4-{uuid.uuid4().hex[:8]}"
        self.client_name = client_name

    def _auth_header(self) -> str:
        hdr = (
            f'MediaBrowser Client="{self.client_name}", Device="ReproHost", '
            f'DeviceId="{self.device_id}", Version="{JELLYFIN_VERSION}"'
        )
        if self.token:
            hdr += f', Token="{self.token}"'
        return hdr

    def request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        body: Any = None,
        timeout: float = 45.0,
        raw_bytes: bool = False,
        token_override: str | None = None,
        headers_extra: dict[str, str] | None = None,
    ) -> tuple[int | None, Any]:
        qs = ("?" + urllib.parse.urlencode(query, doseq=True)) if query else ""
        url = f"{self.base_url}{path}{qs}"
        headers = {
            "Accept": "*/*" if raw_bytes else "application/json",
            "Authorization": (
                f'MediaBrowser Token="{token_override}"'
                if token_override
                else self._auth_header()
            ),
        }
        if headers_extra:
            headers.update(headers_extra)
        data: bytes | None = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        elif method in ("POST", "PUT"):
            data = b""
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if raw_bytes:
                    return resp.status, raw
                if not raw:
                    return resp.status, None
                txt = raw.decode("utf-8", errors="replace")
                try:
                    return resp.status, json.loads(txt)
                except ValueError:
                    return resp.status, txt
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            if raw_bytes:
                return exc.code, raw
            txt = raw.decode("utf-8", errors="replace")
            try:
                return exc.code, json.loads(txt)
            except ValueError:
                return exc.code, txt[:400]
        except Exception as exc:
            return None, str(exc)

    def wait_ready(self, timeout_s: float = 120.0, container_name: str | None = None) -> dict[str, Any]:
        """Require 3 consecutive HTTP 200 JSON Version checks to survive 12.4.0 port rebind."""
        deadline = time.monotonic() + timeout_s
        streak = 0
        last_err: Any = None
        while time.monotonic() < deadline:
            st, data = self.request("GET", "/System/Info/Public", timeout=5.0)
            if st == 200 and isinstance(data, dict) and data.get("Version"):
                streak += 1
                if streak >= 3:
                    return data
                time.sleep(1.0)
                continue
            last_err = (st, data)
            streak = 0
            if container_name:
                chk = subprocess.run(
                    ["docker", "inspect", "-f", "{{.State.Running}}", container_name],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
                if chk.returncode == 0 and chk.stdout.strip() == "false":
                    raise RuntimeError(f"Container {container_name} exited before becoming ready")
            time.sleep(1.0)
        raise TimeoutError(f"Jellyfin not ready within {timeout_s}s (last={last_err})")

    def complete_wizard(
        self,
        admin_user: str = "admin",
        admin_pass: str = "ReproAdmin!23",
        server_name: str = "Round4-Repro",
    ) -> None:
        self.request("GET", "/Startup/User")
        self.request(
            "POST",
            "/Startup/Configuration",
            body={
                "ServerName": server_name,
                "UICulture": "en-US",
                "MetadataCountryCode": "US",
                "PreferredMetadataLanguage": "en",
            },
        )
        self.request(
            "POST",
            "/Startup/RemoteAccess",
            body={"EnableRemoteAccess": False, "EnableAutomaticPortMapping": False},
        )
        self.request(
            "POST",
            "/Startup/User",
            body={"Name": admin_user, "Password": admin_pass},
        )
        st, body = self.request("POST", "/Startup/Complete")
        if st not in (200, 204):
            raise RuntimeError(f"Startup/Complete failed: {st} {body}")

    def login(self, username: str, password: str) -> dict[str, Any]:
        st, data = self.request(
            "POST",
            "/Users/AuthenticateByName",
            body={"Username": username, "Pw": password},
        )
        if st != 200 or not isinstance(data, dict):
            raise RuntimeError(f"Login failed for {username}: HTTP {st} {data}")
        self.token = data["AccessToken"]
        return data

    def create_user(
        self, username: str, password: str, is_admin: bool = False
    ) -> dict[str, Any]:
        st, user = self.request(
            "POST", "/Users/New", body={"Name": username, "Password": password}
        )
        if st != 200 or not isinstance(user, dict):
            raise RuntimeError(f"Create user {username} failed: HTTP {st} {user}")
        if is_admin:
            uid = user["Id"]
            _, full = self.request("GET", f"/Users/{uid}")
            policy = dict(full["Policy"])
            policy["IsAdministrator"] = True
            st_p, body_p = self.request("POST", f"/Users/{uid}/Policy", body=policy)
            if st_p not in (200, 204):
                raise RuntimeError(f"Promote {username} failed: HTTP {st_p} {body_p}")
        return user

    def add_movie_library(self, name: str, container_path: str) -> None:
        st, body = self.request(
            "POST",
            "/Library/VirtualFolders",
            query={
                "name": name,
                "collectionType": "movies",
                "paths": [container_path],
                "refreshLibrary": "true",
            },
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
        )
        if st not in (200, 204):
            raise RuntimeError(f"Add library {name} failed: HTTP {st} {body}")

    def wait_for_movies(
        self, expected_names: list[str], timeout_s: float = 90.0
    ) -> dict[str, str]:
        self.request("POST", "/Library/Refresh")
        deadline = time.monotonic() + timeout_s
        last: list[str] = []
        while time.monotonic() < deadline:
            st, data = self.request(
                "GET",
                "/Items",
                query={"Recursive": "true", "IncludeItemTypes": "Movie"},
            )
            if st == 200 and isinstance(data, dict):
                by_name = {
                    it["Name"]: it["Id"]
                    for it in data.get("Items", [])
                    if isinstance(it, dict) and "Name" in it
                }
                last = sorted(by_name.keys())
                if all(n in by_name for n in expected_names):
                    return by_name
            time.sleep(1.5)
        raise TimeoutError(
            f"Movies {expected_names} not indexed in {timeout_s}s; saw {last}"
        )


class DisposableJellyfin:
    """Fresh disposable Jellyfin 12.4.0 Docker container with guaranteed cleanup."""

    def __init__(
        self,
        tag: str,
        *,
        port: int | None = None,
        extra_docker_args: list[str] | None = None,
        command_args: list[str] | None = None,
        use_host_user: bool = True,
        work_dir: Path | None = None,
        keep_workdir: bool = False,
    ) -> None:
        _register_cleanup()
        self.tag = tag
        self.port = port or find_free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.container_name = f"jf-r4-{tag}-{uuid.uuid4().hex[:8]}"
        self.extra_docker_args = list(extra_docker_args or [])
        self.command_args = list(command_args or [])
        self.use_host_user = use_host_user
        self.keep_workdir = keep_workdir

        if work_dir is not None:
            self.work_dir = Path(work_dir)
            self.work_dir.mkdir(parents=True, exist_ok=True)
            self._owns_workdir = False
        else:
            self.work_dir = Path(tempfile.mkdtemp(prefix=f"jf-r4-{tag}-"))
            self._owns_workdir = not keep_workdir
            if self._owns_workdir:
                _ACTIVE_TMPDIRS.add(str(self.work_dir))

        self.config_dir = self.work_dir / "config"
        self.cache_dir = self.work_dir / "cache"
        self.media_dir = self.work_dir / "media"
        for d in (self.config_dir, self.cache_dir, self.media_dir):
            d.mkdir(parents=True, exist_ok=True)

        self.client = JellyfinClient(self.base_url)

    def start(self, wait: bool = True, timeout_s: float = 120.0) -> dict[str, Any] | None:
        check_docker_ready()
        cmd = [
            "docker",
            "run",
            "-d",
            "--name",
            self.container_name,
            "-p",
            f"127.0.0.1:{self.port}:8096",
            "-v",
            f"{self.config_dir}:/config",
            "-v",
            f"{self.cache_dir}:/cache",
            "-v",
            f"{self.media_dir}:/media",
            "-e",
            "JELLYFIN_PublishedServerUrl=" + self.base_url,
        ]
        if self.use_host_user:
            cmd += ["--user", f"{os.getuid()}:{os.getgid()}"]
        cmd += self.extra_docker_args
        cmd.append(JELLYFIN_IMAGE)
        cmd += self.command_args

        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if p.returncode != 0:
            raise RuntimeError(f"docker run failed: {p.stderr.strip()}")
        _ACTIVE_CONTAINERS.add(self.container_name)
        if wait:
            return self.client.wait_ready(timeout_s=timeout_s, container_name=self.container_name)
        return None

    def restart(self, timeout_s: float = 120.0) -> dict[str, Any]:
        p = subprocess.run(
            ["docker", "restart", self.container_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if p.returncode != 0:
            raise RuntimeError(f"docker restart failed: {p.stderr.strip()}")
        return self.client.wait_ready(timeout_s=timeout_s, container_name=self.container_name)

    def stop(self) -> None:
        subprocess.run(
            ["docker", "stop", "-t", "15", self.container_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )

    def remove_container(self) -> None:
        subprocess.run(
            ["docker", "rm", "-f", self.container_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        _ACTIVE_CONTAINERS.discard(self.container_name)

    def docker_exec(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        p = subprocess.run(
            ["docker", "exec", self.container_name, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if check and p.returncode != 0:
            raise RuntimeError(f"docker exec {args} failed ({p.returncode}): {p.stderr.strip()}")
        return p

    def docker_logs(self, tail: int = 120) -> str:
        p = subprocess.run(
            ["docker", "logs", "--tail", str(tail), self.container_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return p.stdout

    def cleanup(self) -> None:
        self.remove_container()
        if self._owns_workdir and not self.keep_workdir:
            shutil.rmtree(self.work_dir, ignore_errors=True)
            _ACTIVE_TMPDIRS.discard(str(self.work_dir))

    def __enter__(self) -> "DisposableJellyfin":
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        self.cleanup()


def print_banner(fault_id: str, title: str) -> None:
    line = "=" * 78
    print(f"\n{line}\n{fault_id}: {title}\nTarget: Jellyfin {JELLYFIN_VERSION} ({JELLYFIN_IMAGE})\n{line}\n", flush=True)


def print_summary(
    *,
    control_label: str,
    control_passed: bool,
    control_detail: str,
    expected: str,
    actual: str,
    reproduced: bool,
) -> None:
    print("\n" + "-" * 78)
    print(f"CONTROL   : {'PASS' if control_passed else 'FAIL'} — {control_label}")
    print(f"            {control_detail}")
    print(f"EXPECTED  : {expected}")
    print(f"ACTUAL    : {actual}")
    print(f"VERDICT   : {'DEFECT REPRODUCED' if reproduced else 'NOT REPRODUCED'}")
    print("-" * 78 + "\n", flush=True)
