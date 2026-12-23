#!/usr/bin/env python3
"""
Reusable headless/Xvfb Chrome + CDP + FFmpeg video & screenshot capture helper
for Round 4 UI-visible Jellyfin 12.4.0 reproductions.

- Uses Google Chrome / Chromium on an ephemeral Xvfb 1280x720 display.
- Pre-authenticates via Jellyfin's `jellyfin_credentials` localStorage BEFORE FFmpeg
  recording starts, so zero credentials/tokens appear in exported footage.
- Provides clean CDP DOM evaluation, clicks, drag-and-drop, reload, and PNG
  screenshot capture of critical moments.
- Guarantees teardown of FFmpeg, Chrome, Xvfb, and temp profile on exit.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any


def find_chrome_binary() -> str:
    for cand in (
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ):
        if Path(cand).exists():
            return cand
    for name in ("google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    raise RuntimeError("Google Chrome / Chromium binary not found on host")


def find_free_display(start: int = 91, end: int = 140) -> str:
    for n in range(start, end):
        if not Path(f"/tmp/.X{n}-lock").exists() and not Path(f"/tmp/.X11-unix/X{n}").exists():
            return f":{n}"
    raise RuntimeError("No free Xvfb display number found in :91..:140")


class CDPClient:
    """Minimal synchronous Chrome DevTools Protocol client over localhost WebSocket."""

    def __init__(self, ws_url: str, timeout: float = 20.0) -> None:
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
                raise RuntimeError("CDP handshake closed")
            response += chunk
        header, rest = response.split(b"\r\n\r\n", 1)
        if b"101" not in header.splitlines()[0]:
            raise RuntimeError(f"CDP handshake failed: {header!r}")
        expected_accept = base64.b64encode(
            hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
            ).digest()
        ).decode("ascii")
        if expected_accept.encode("ascii") not in header:
            raise RuntimeError("CDP Sec-WebSocket-Accept mismatch")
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
                raise RuntimeError("CDP closed by peer")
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
            raise RuntimeError(f"CDP JS error: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def screenshot(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        res = self.call("Page.captureScreenshot", {"format": "png"})
        path.write_bytes(base64.b64decode(res["data"]))
        return path

    def mouse_click(self, x: float, y: float) -> None:
        self.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        self.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1},
        )
        self.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1},
        )

    def mouse_drag(
        self, x1: float, y1: float, x2: float, y2: float, steps: int = 16
    ) -> None:
        self.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x1, "y": y1})
        self.call(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": x1, "y": y1, "button": "left", "buttons": 1, "clickCount": 1},
        )
        time.sleep(0.15)
        for i in range(1, steps + 1):
            t = i / steps
            self.call(
                "Input.dispatchMouseEvent",
                {
                    "type": "mouseMoved",
                    "x": x1 + (x2 - x1) * t,
                    "y": y1 + (y2 - y1) * t,
                    "button": "left",
                    "buttons": 1,
                },
            )
            time.sleep(0.025)
        time.sleep(0.15)
        self.call(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": x2, "y": y2, "button": "left", "buttons": 0, "clickCount": 1},
        )


class BrowserSession:
    """Manages an isolated Xvfb + Chrome + CDP + optional FFmpeg recording session."""

    def __init__(self, width: int = 1280, height: int = 720, record_video: bool = True) -> None:
        self.width = width
        self.height = height
        self.record_video = record_video
        self.display = find_free_display()
        self.profile_dir = Path(tempfile.mkdtemp(prefix="jf-r4-chrome-"))
        self.xvfb_proc: subprocess.Popen[Any] | None = None
        self.chrome_proc: subprocess.Popen[Any] | None = None
        self.ffmpeg_proc: subprocess.Popen[Any] | None = None
        self.cdp_port: int | None = None
        self.cdp: CDPClient | None = None
        self.video_path: Path | None = None

    def start(self) -> CDPClient:
        env = dict(os.environ)
        env["DISPLAY"] = self.display

        self.xvfb_proc = subprocess.Popen(
            [
                "Xvfb",
                self.display,
                "-screen",
                "0",
                f"{self.width}x{self.height}x24",
                "-nolisten",
                "tcp",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.8)

        chrome_bin = find_chrome_binary()
        chrome_cmd = [
            chrome_bin,
            f"--user-data-dir={self.profile_dir}",
            "--remote-debugging-port=0",
            f"--window-size={self.width},{self.height}",
            "--window-position=0,0",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-sync",
            "--disable-features=PasswordManagerOnboarding,PasswordLeakDetection,AutofillServerCommunication",
            "--password-store=basic",
            "--disable-infobars",
            "--disable-gpu",
            "--no-sandbox",
            "about:blank",
        ]
        self.chrome_proc = subprocess.Popen(
            chrome_cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Wait for DevToolsActivePort
        port_file = self.profile_dir / "DevToolsActivePort"
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            if self.chrome_proc.poll() is not None:
                raise RuntimeError(f"Chrome exited early with {self.chrome_proc.returncode}")
            if port_file.exists():
                lines = port_file.read_text().splitlines()
                if lines and lines[0].strip().isdigit():
                    self.cdp_port = int(lines[0].strip())
                    break
            time.sleep(0.1)
        if self.cdp_port is None:
            raise TimeoutError("Timed out waiting for Chrome DevToolsActivePort")

        ws_url = self._get_page_ws(self.cdp_port)
        self.cdp = CDPClient(ws_url)
        self.cdp.call("Page.enable")
        self.cdp.call("Runtime.enable")
        self.cdp.call(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": self.width,
                "height": self.height,
                "deviceScaleFactor": 1,
                "mobile": False,
            },
        )
        return self.cdp

    @staticmethod
    def _get_page_ws(cdp_port: int) -> str:
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{cdp_port}/json/list", timeout=5
                ) as resp:
                    targets = json.loads(resp.read().decode("utf-8"))
                for t in targets:
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        return str(t["webSocketDebuggerUrl"])
            except Exception:
                pass
            time.sleep(0.2)
        raise TimeoutError("No inspectable Chrome page found")

    def pre_authenticate(
        self,
        base_url: str,
        server_id: str,
        server_name: str,
        user_id: str,
        access_token: str,
        target_route: str = "home",
        username: str | None = None,
        password: str | None = None,
    ) -> str:
        """Inject jellyfin_credentials into localStorage + reload BEFORE recording begins."""
        assert self.cdp is not None
        self.cdp.call("Page.navigate", {"url": f"{base_url}/web/index.html"})
        time.sleep(2.0)

        creds = {
            "Servers": [
                {
                    "ManualAddress": base_url,
                    "LocalAddress": base_url,
                    "Id": server_id,
                    "Name": server_name,
                    "UserId": user_id,
                    "AccessToken": access_token,
                    "DateLastAccessed": int(time.time() * 1000),
                }
            ]
        }
        self.cdp.eval_js(
            f"window.localStorage.setItem('jellyfin_credentials', {json.dumps(json.dumps(creds))});"
            f"window.localStorage.setItem('_deviceId2', {json.dumps(uuid.uuid4().hex)});"
            "true;"
        )
        # Full reload so Jellyfin ConnectionManager loads jellyfin_credentials from localStorage
        self.cdp.call("Page.reload", {"ignoreCache": True})
        time.sleep(2.5)

        detected_hash = self.cdp.eval_js("window.location.hash || ''") or ""
        prefix = "#!/" if detected_hash.startswith("#!/") else "#/"
        target_url = f"{base_url}/web/index.html{prefix}{target_route.lstrip('/')}"
        self.cdp.call("Page.navigate", {"url": target_url})

        deadline = time.monotonic() + 25.0
        fallback_done = False
        while time.monotonic() < deadline:
            st = self.cdp.eval_js(
                """(() => ({
                  hash: window.location.hash || '',
                  onLogin: (window.location.hash || '').toLowerCase().includes('login')
                    || Boolean(document.querySelector('#loginPage:not(.hide), .manualLoginForm, #txtManualName')),
                  loading: Boolean(document.querySelector('.docspinner:not(.hide), .loading-indicator:not(.hide)')),
                  ready: document.readyState === 'complete'
                }))()"""
            )
            if isinstance(st, dict) and st.get("ready") and not st.get("loading") and not st.get("onLogin"):
                time.sleep(0.8)
                return target_url
            if isinstance(st, dict) and st.get("onLogin") and not fallback_done and username and password:
                fallback_done = True
                self.cdp.eval_js(
                    f"""(() => {{
                      const u = document.querySelector('#txtManualName, input[name="username"]');
                      const p = document.querySelector('#txtManualPassword, input[type="password"]');
                      const btn = document.querySelector('button[type="submit"], .btnSubmit');
                      if (u && p && btn) {{
                        u.value = {json.dumps(username)};
                        u.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        p.value = {json.dumps(password)};
                        p.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        btn.click();
                        return true;
                      }}
                      return false;
                    }})()"""
                )
                time.sleep(2.5)
                self.cdp.call("Page.navigate", {"url": target_url})
            time.sleep(0.4)
        return target_url

    def wait_settled(self, timeout_s: float = 20.0, require_selector: str | None = None) -> None:
        assert self.cdp is not None
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            ok = self.cdp.eval_js(
                f"""(() => {{
                  const loading = Boolean(document.querySelector('.docspinner:not(.hide), .loading-indicator:not(.hide)'));
                  if (loading) return false;
                  const req = {json.dumps(require_selector)};
                  if (req) return Boolean(document.querySelector(req));
                  return document.readyState === 'complete';
                }})()"""
            )
            if ok:
                time.sleep(0.5)
                return
            time.sleep(0.3)

    def start_recording(self, out_mp4: Path, fps: int = 12) -> None:
        if not self.record_video:
            return
        out_mp4 = Path(out_mp4)
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        self.video_path = out_mp4
        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "x11grab",
            "-video_size",
            f"{self.width}x{self.height}",
            "-framerate",
            str(fps),
            "-i",
            f"{self.display}.0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "26",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
        self.ffmpeg_proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.4)

    def stop_recording(self) -> None:
        if self.ffmpeg_proc is None:
            return
        proc = self.ffmpeg_proc
        self.ffmpeg_proc = None
        try:
            if proc.stdin:
                proc.stdin.write(b"q\n")
                proc.stdin.flush()
            proc.wait(timeout=10)
        except Exception:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()

    def close(self) -> None:
        self.stop_recording()
        if self.cdp is not None:
            self.cdp.close()
            self.cdp = None
        for proc in (self.chrome_proc, self.xvfb_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()
        self.chrome_proc = None
        self.xvfb_proc = None
        shutil.rmtree(self.profile_dir, ignore_errors=True)

    def __enter__(self) -> "BrowserSession":
        self.start()
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        self.close()
