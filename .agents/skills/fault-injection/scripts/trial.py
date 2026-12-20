"""Only run inside the diskless disposable guest built by probe."""

import json
import os
import socket
import subprocess as sp
import sys
import time
import urllib.request as web
from pathlib import Path


def run(*cmd, **kw):
    p = sp.run(cmd, stdout=sp.PIPE, stderr=sp.PIPE, timeout=12, **kw)
    if p.returncode:
        raise RuntimeError(f"{cmd[0]}: {p.stderr.decode(errors='replace')[-350:]}")
    return p.stdout.decode().strip()


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def network(r):
    # Datagram echo within the guest. The caller waits only for its own packet.
    def sample():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            s.settimeout(0.4)
            t = time.monotonic()
            s.sendto(b"fixture", s.getsockname())
            try:
                check(s.recv(32) == b"fixture", "datagram")
            except TimeoutError:
                return "timeout"
            return round((time.monotonic() - t) * 1000, 3)

    r["baseline_ms"] = sample()
    run("tc", "qdisc", "add", "dev", "lo", "root", "netem", "delay", "60ms")
    try:
        r["delay_ms"] = sample()
        run("tc", "qdisc", "change", "dev", "lo", "root", "netem", "loss", "100%")
        r["loss"] = sample()
    finally:
        run("tc", "qdisc", "del", "dev", "lo", "root")
    r["recovered_ms"] = sample()
    check(
        r["loss"] == "timeout"
        and r["delay_ms"] >= 50
        and max(r["baseline_ms"], r["recovered_ms"]) < 50,
        "netem contrast",
    )


def proxy(r):
    url = "http://127.0.0.1:8474"

    def api(path, body=None, method=None):
        req = web.Request(
            url + path,
            data=json.dumps(body).encode() if body else None,
            headers={"Content-Type": "application/json"},
            method=method,
        )
        with web.urlopen(req, timeout=2) as res:
            return res.read().decode().strip()

    with socket.socket() as dest:
        dest.bind(("127.0.0.1", 19200))
        dest.listen()
        dest.settimeout(2)

        def sample():
            with (
                socket.create_connection(("127.0.0.1", 19201), 2) as s,
                dest.accept()[0] as peer,
            ):
                t = time.monotonic()
                peer.sendall(b"x")
                check(s.recv(1) == b"x", "TCP payload")
                return round((time.monotonic() - t) * 1000, 3)

        p = sp.Popen(["toxiproxy-server", "-host", "127.0.0.1"], stdout=sp.DEVNULL)
        try:
            for _ in range(40):
                try:
                    r["version"] = api("/version")
                    break
                except OSError:
                    time.sleep(0.05)
            api(
                "/proxies",
                dict(name="echo", listen="127.0.0.1:19201", upstream="127.0.0.1:19200"),
            )
            r["baseline_ms"] = sample()
            api(
                "/proxies/echo/toxics",
                dict(
                    name="lag",
                    type="latency",
                    stream="downstream",
                    attributes=dict(latency=100, jitter=0),
                ),
            )
            r["delay_ms"] = sample()
            api("/proxies/echo/toxics/lag", method="DELETE")
            r["recovered_ms"] = sample()
            check(
                r["delay_ms"] >= 90 and max(r["baseline_ms"], r["recovered_ms"]) < 70,
                "TCP delay",
            )
        finally:
            p.terminate()
            p.wait(timeout=2)


def clocks(r):
    fake = Path(os.environ["SQ_FAKE"])
    if not fake.exists():
        fake = next(fake.parents[2].rglob("libfaketime.so.1"))
    code = "import time; print(time.time(),time.monotonic())"
    for key, offset in [("forward", "+120s"), ("backward", "-90s")]:
        env = dict(
            os.environ,
            LD_PRELOAD=str(fake),
            FAKETIME=offset,
            FAKETIME_DONT_FAKE_MONOTONIC="1",
        )
        wall, mono = map(float, run(sys.executable, "-c", code, env=env).split())
        r[key] = dict(
            wall_delta_s=round(wall - time.time(), 3),
            monotonic_delta_s=round(mono - time.monotonic(), 3),
        )
        check(
            abs(r[key]["wall_delta_s"] - int(offset[:-1])) < 1
            and abs(r[key]["monotonic_delta_s"]) < 1,
            "clock",
        )


def resources(r):
    body = """
from pathlib import Path
import time, json
d=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::')[1].lstrip('/')
def get(f): return (d/f).read_text().strip()
def throttles(): return int(dict(x.split() for x in get('cpu.stat').splitlines())['nr_throttled'])
m=bytearray(12*1024**2)
t=time.monotonic()
cpu=time.process_time()
n=throttles()
while time.monotonic()-t<1.2: pass
print(json.dumps(dict(elapsed=round(time.monotonic()-t,3),cpu=round(time.process_time()-cpu,3),
    throttled=throttles()-n,cpu_max=get('cpu.max'),memory_max=get('memory.max'),
    memory_current=int(get('memory.current')),memory_events=get('memory.events'))))
"""
    for key, quota in [("control", "100%"), ("limited", "20%")]:
        r[key] = json.loads(
            run(
                "systemd-run",
                "--collect",
                "--pipe",
                "--quiet",
                "--wait",
                "-p",
                "CPUQuota=" + quota,
                "-p",
                "MemoryMax=128M",
                sys.executable,
                "-c",
                body,
            )
        )
    check(
        r["limited"]["throttled"] > 0
        and r["limited"]["cpu"] < r["control"]["cpu"] * 0.6
        and int(r["limited"]["memory_max"]) == int(r["control"]["memory_max"]) == 128 * 1024**2,
        "cgroups",
    )


def memory(r):
    # Exceed the reclaim threshold in a small transient unit, staying below its hard limit.
    body = """
from pathlib import Path
import json
d=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::')[1].lstrip('/')
def count(key): return int(dict(x.split() for x in (d/'memory.events').read_text().splitlines())[key])
m=bytearray(12*1024**2)
if int((d/'memory.high').read_text()) < 50*1024**2:
    (d/'memory.high').write_text(str(int((d/'memory.current').read_text())+262144))
before=count('high')
blocks=[]
for i in range(32):
    blocks.append(bytearray(131072))
    if count('high')>before: break
print(json.dumps(dict(high_events=count('high')-before,kills=count('oom_kill'),
    memory_high=int((d/'memory.high').read_text()),peak=int((d/'memory.peak').read_text()))))
"""
    for key, high in [("control", "56M"), ("pressure", "48M")]:
        r[key] = json.loads(
            run(
                "systemd-run",
                "--collect",
                "--pipe",
                "--quiet",
                "--wait",
                "-p",
                "MemoryHigh=" + high,
                "-p",
                "MemoryMax=64M",
                sys.executable,
                "-c",
                body,
            )
        )
    check(
        r["control"]["high_events"] == 0
        and r["pressure"]["high_events"] > 0
        and r["pressure"]["kills"] == 0,
        "memory pressure",
    )


def capacity(r):
    path = Path("/trial/bounded")
    path.mkdir()
    run("mount", "-t", "tmpfs", "-o", "size=1m", "tmpfs", str(path))
    try:
        f = path / "test"
        try:
            with f.open("xb") as out:
                out.write(b"A" * 2097152)
        except OSError as exc:
            r["errno"] = exc.errno
        r["accepted_bytes"] = f.stat().st_size
        f.unlink()
        r["retry_bytes"] = f.write_bytes(b"OK")
        check(r.get("errno") == 28 and f.read_bytes() == b"OK", "ENOSPC")
    finally:
        run("umount", str(path))


def io_faults(r):
    # No disk passed through by QEMU. This loop only wraps a new 4 MiB RAM file.
    backing = Path("/trial/synthetic.img")
    with backing.open("xb") as f:
        f.truncate(4 * 1024**2)
    loop = run("losetup", "--show", "--find", str(backing))
    check(
        loop.startswith("/dev/loop")
        and Path("/sys/class/block", Path(loop).name, "loop/backing_file")
        .read_text()
        .strip()
        == str(backing),
        "unexpected backing",
    )

    def put(device, byte):
        run(
            "dd",
            "of=" + device,
            "bs=8192",
            "count=1",
            "oflag=direct",
            "status=none",
            input=byte * 8192,
        )

    def get(device):
        return run(
            "dd", "if=" + device, "bs=8192", "count=1", "iflag=direct", "status=none"
        )

    try:
        for mode in ["control", "error_reads", "error_writes", "drop_writes", "split"]:
            put(loop, b"A")
            check(get(loop) == "A" * 8192, "baseline readback")
            table = f"0 16 linear {loop} 0"
            if mode == "split":
                table = f"0 8 linear {loop} 0\n8 8 flakey {loop} 8 0 60 1 drop_writes"
            elif mode != "control":
                table = f"0 16 flakey {loop} 0 0 60 1 {mode}"
            name = "sq" + mode
            run("dmsetup", "create", name, "--table", table)
            try:
                dev = "/dev/mapper/" + name
                try:
                    if mode == "error_reads":
                        get(dev)
                    else:
                        put(dev, b"B")
                    r[mode] = "success"
                except RuntimeError as err:
                    if "Input/output error" not in str(err):
                        raise
                    r[mode] = "EIO"
            finally:
                run("dmsetup", "remove", "--retry", name)
            value = get(loop)
            pattern = {"control": "BB", "split": "BA"}.get(mode, "AA")
            r[mode] += " / " + value[0] + value[4096]
            check(
                value == pattern[0] * 4096 + pattern[1] * 4096
                and r[mode].startswith(
                    "EIO" if mode.startswith("error") else "success"
                ),
                mode,
            )
    finally:
        run("losetup", "-d", loop)


def main():
    check(
        Path("/inputs/trial.py").samefile(__file__)
        and Path.cwd() == Path("/trial")
        and run("findmnt", "-n", "-o", "FSTYPE", "/") == "tmpfs"
        and run("systemd-detect-virt") in ("kvm", "qemu")
        and set(os.listdir("/sys/class/net")) <= {"docker0", "lo"},
        "requires disposable guest",
    )
    data = dict(
        boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        kernel=os.uname().release,
        links=sorted(os.listdir("/sys/class/net")),
        probes={},
    )
    for fn in (network, proxy, clocks, resources, memory, capacity, io_faults):
        r = data["probes"][fn.__name__] = {}
        try:
            fn(r)
            r["status"] = "pass"
        except Exception as e:
            r.update(status="error", reason=type(e).__name__ + ": " + str(e)[-300:])
    print(json.dumps(data))


if __name__ == "__main__":
    main()
