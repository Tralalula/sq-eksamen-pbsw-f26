import http.server
import threading
import tempfile
import subprocess as sp
import json
from pathlib import Path
from run import exe, Page

with (
    tempfile.TemporaryDirectory() as tmp,
    http.server.HTTPServer(("127.0.0.1", 0), Page) as server,
):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for arm in ("plain", "swarm"):
        args = [
            exe,
            "browser",
            "fuzz",
            "--headless",
            "--time-limit-fuzz",
            "12s",
            "--time-limit-run",
            "4s",
            "--output-path",
            Path(tmp) / (arm + ".bin"),
        ]
        if arm == "swarm":
            args.append("--swarm")
        response = sp.run(
            args + ["http://127.0.0.1:" + str(server.server_port) + "/broken", "ui.ts"],
            capture_output=True,
            text=True,
            timeout=40,
        )
        files = list(Path(tmp).glob(arm + "*.bin"))
        if not files or response.returncode not in (0, 1, 2):
            raise RuntimeError(
                (response.returncode, response.stderr[-500:], response.stdout[-500:])
            )
        totals = {"incomplete": 0, "failed": 0, "unreached": 0, "no_violation": 0}
        for path in files:
            meta = [
                json.loads(line).get("metadata")
                for line in sp.check_output(
                    [exe, "trace", path, "--json"], text=True
                ).splitlines()
            ]
            if not meta or not all(meta):
                totals["incomplete"] += 1
                continue
            meta = [m for m in meta if m]
            reached = any(
                s["value"]["step"] == 3
                for m in meta
                for s in m["snapshots"]
                if s["name"] == "view"
            )
            failed = any(
                v["name"] == "latestWins" for m in meta for v in m["violations"]
            )
            if failed and not reached:
                raise RuntimeError("violation without trigger witness")
            totals[
                "failed" if failed else "no_violation" if reached else "unreached"
            ] += 1
        print(arm, "exit", response.returncode, "traces", len(files), totals)
        if totals["failed"] + totals["no_violation"] == 0:
            raise RuntimeError("inconclusive: no qualifying traces")
        if not totals["failed"]:
            raise RuntimeError("broken fixture reached but latestWins did not fire")
