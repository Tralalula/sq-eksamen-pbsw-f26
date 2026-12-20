import http.server
import json
import os
import subprocess as sp
import tempfile
import threading
import time
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
exe = os.getenv("BOMBADIL", ".tools/bombadil")
version = sp.check_output([exe, "--version"], text=True).strip()
print(
    version,
    sp.check_output(["google-chrome", "--version"], text=True).strip(),
    flush=True,
)


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = Path("index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def trial(root, origin, mode, name, replay=False):
    profile = root / name
    trace = root / (name + ".bin")
    chrome = sp.Popen(
        [
            "google-chrome",
            "--headless=new",
            "--remote-debugging-port=0",
            "--user-data-dir=" + str(profile),
            "--disable-background-networking",
            "--no-first-run",
            "about:blank",
        ],
        stdout=sp.DEVNULL,
        stderr=sp.DEVNULL,
    )
    try:
        for _ in range(100):
            if chrome.poll() is not None:
                raise RuntimeError("Chrome exited")
            if (profile / "DevToolsActivePort").exists():
                break
            time.sleep(0.1)
        port = (profile / "DevToolsActivePort").read_text().splitlines()[0]
        cmd = [
            exe,
            "browser",
            "test-external",
            "--remote-debugger",
            "http://127.0.0.1:" + port,
            "--create-target",
            "--output-path",
            trace,
        ]
        if version.endswith("0.9.0"):
            cmd += [
                "--coverage-symbols",
                root / (name + ".symbols"),
                "--action-templates",
                root / (name + ".actions"),
            ]
        cmd += (
            ["--reproduce", root / "broken.bin"]
            if replay
            else ["--exit-on-violation", "--time-limit", "3s"]
        )
        result = sp.run(
            cmd + [origin + "/" + mode, "ui.ts"],
            capture_output=True,
            timeout=40,
            text=True,
        )
        if not trace.exists() or result.returncode not in (0, 2):
            raise RuntimeError(
                (result.returncode, result.stdout[-1600:], result.stderr[-1200:])
            )
        raw = sp.check_output([exe, "trace", trace, "--json"], text=True)
        rows = [json.loads(line) for line in raw.splitlines()]
        meta = [r["metadata"] for r in rows]
        views = [
            s["value"] for r in meta for s in r["snapshots"] if s["name"] == "view"
        ]
        steps = sorted({v["step"] for v in views})
        hits = [v for v in views if v["step"] == 3]
        fails = {v["name"] for r in meta for v in r["violations"]}
        observed = "unexercised" if not hits else ("violation" if fails else "pass")
        check = {"broken": "violation", "fixed": "pass", "blocked": "unexercised"}[mode]
        print(
            name,
            "exit",
            result.returncode,
            "states",
            len(rows),
            "steps",
            steps,
            "last",
            views[-1],
            "verdict",
            observed,
            flush=True,
        )
        if observed != check or result.returncode != (2 if mode == "broken" else 0):
            raise RuntimeError("unexpected outcome")
        if mode == "broken" and (fails != {"latestWins"} or hits[-1]["shown"] != "Blue"):
            raise RuntimeError("wrong failure")
        if mode != "blocked" and not {0, 1, 2, 3}.issubset(steps):
            raise RuntimeError("incomplete sequence")
        if version.endswith("0.9.0"):
            for ext in (".symbols", ".actions"):
                print(ext, len((root / (name + ext)).read_text().splitlines()))
    finally:
        if chrome.poll() is None:
            chrome.terminate()
        chrome.wait(timeout=10)


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as folder,
        http.server.HTTPServer(("127.0.0.1", 0), Page) as server,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for name in ("broken", "fixed", "blocked", "replay"):
            trial(
                Path(folder),
                "http://127.0.0.1:" + str(server.server_port),
                "broken" if name == "replay" else name,
                name,
                name == "replay",
            )
