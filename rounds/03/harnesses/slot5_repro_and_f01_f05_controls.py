#!/usr/bin/env python3
"""
Scaleway KVM Slot 5 - Independent Fresh-State Reproduction of Round 3 Defects
+ Final Round 2 Disconfirming Controls (CTRL-F05 HLS cleanup/truncation + CTRL-F01 direct-EIO).
Zero-dependency Python 3 stdlib harness against stock Jellyfin 12.4.0.
"""

import argparse
import glob
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib import error, parse, request


def gid(v):
    return str(v or "").replace("-", "").lower()


def run(*cmd, check=True, timeout=180):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f"{cmd} rc={p.returncode}: {p.stderr.decode(errors='replace')[-400:]}")
    return p


def api(base, method, path, token=None, query=None, body=None, timeout=60, raw_bytes=False, device_id="r3-s5"):
    qs = ("?" + parse.urlencode(query or {}, doseq=True)) if query else ""
    url = base.rstrip("/") + path + qs
    headers = {"Accept": "*/*" if raw_bytes else "application/json"}
    if token:
        headers["Authorization"] = f'MediaBrowser Token="{token}"'
    else:
        headers["Authorization"] = f'MediaBrowser Client="R3Slot5", Device="LabVM", DeviceId="{device_id}", Version="12.4.0"'
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    elif method == "POST":
        data = b""
    req = request.Request(url, data=data, method=method, headers=headers)
    try:
        with request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            if raw_bytes:
                return r.status, b
            txt = b.decode("utf-8", "replace")
            try:
                return r.status, json.loads(txt) if txt else None
            except ValueError:
                return r.status, txt
    except error.HTTPError as e:
        b = e.read()
        return e.code, (b if raw_bytes else b.decode("utf-8", "replace")[:400])
    except Exception as e:
        return None, str(e)


def login(base, user, pw, device_id="r3-s5"):
    st, data = api(base, "POST", "/Users/AuthenticateByName", body={"Username": user, "Pw": pw}, device_id=device_id)
    if st != 200 or not isinstance(data, dict):
        raise RuntimeError(f"login {user} failed: {st} {data}")
    return data["AccessToken"], gid(data["User"]["Id"])


def wait_ready(base, timeout=150):
    t0 = time.monotonic()
    streak = 0
    while time.monotonic() - t0 < timeout:
        st, j = api(base, "GET", "/System/Info/Public", timeout=5)
        if st == 200 and isinstance(j, dict) and j.get("Version"):
            streak += 1
            if streak >= 3:
                return True
            time.sleep(1)
            continue
        streak = 0
        time.sleep(1)
    return False


def complete_wizard(base, user, pw, server_name="R3Slot5"):
    api(base, "GET", "/Startup/User")
    api(base, "POST", "/Startup/Configuration", body={"ServerName": server_name, "UICulture": "en-US", "MetadataCountryCode": "US", "PreferredMetadataLanguage": "en"})
    api(base, "POST", "/Startup/RemoteAccess", body={"EnableRemoteAccess": False})
    api(base, "POST", "/Startup/User", body={"Name": user, "Password": pw})
    api(base, "POST", "/Startup/Complete")


def db_query(config_dir, sql, params=()):
    tmp = tempfile.mkdtemp(prefix="r3s5db_")
    try:
        src = os.path.join(config_dir, "data", "jellyfin.db")
        for sfx in ("", "-wal", "-shm"):
            if os.path.exists(src + sfx):
                shutil.copy2(src + sfx, os.path.join(tmp, "jellyfin.db" + sfx))
        con = sqlite3.connect(f"file:{os.path.join(tmp, 'jellyfin.db')}?mode=ro", uri=True)
        try:
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute(sql, params).fetchall()]
        finally:
            con.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def server_log(config_dir):
    cands = sorted(glob.glob(os.path.join(config_dir, "log", "log_*.log")), key=os.path.getmtime)
    return Path(cands[-1]).read_text(errors="replace") if cands else ""


def make_avi(path, shade, frames=600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    le = lambda n, s=4: n.to_bytes(s, "little")
    ch = lambda t, p: t + le(len(p)) + p + (b"\0" if len(p) % 2 else b"")
    w, h = 16, 16
    px = bytes((shade, 80, 170)) * (w * h)
    sz = len(px)
    avih = b"".join(le(n) for n in (1_000_000, sz, 0, 0x10, frames, 0, 1, sz, w, h, 0, 0, 0, 0))
    strh = b"vidsDIB " + le(0) + le(0, 2) * 2 + b"".join(le(n) for n in (0, 1, 1, 0, frames, sz, 0xFFFFFFFF, 0)) + b"".join(le(n, 2) for n in (0, 0, w, h))
    strf = le(40) + le(w) + le(h) + le(1, 2) + le(24, 2) + le(0) + le(sz) + le(0) * 4
    hdrl = ch(b"LIST", b"hdrl" + ch(b"avih", avih) + ch(b"LIST", b"strl" + ch(b"strh", strh) + ch(b"strf", strf)))
    frame = ch(b"00db", px)
    movi = ch(b"LIST", b"movi" + frame * frames)
    idx = b"".join(b"00db" + le(0x10) + le(4 + i * len(frame)) + le(sz) for i in range(frames))
    path.write_bytes(ch(b"RIFF", b"AVI " + hdrl + movi + ch(b"idx1", idx)))


def make_mp4_for_hls(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    run(
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=20",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=20",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
        "-pix_fmt", "yuv420p", str(path),
    )


def ffprobe_bytes(data: bytes):
    if not data:
        return {"valid": False, "size": 0, "reason": "empty"}
    tmp = tempfile.NamedTemporaryFile(suffix=".ts", delete=False)
    try:
        tmp.write(data)
        tmp.close()
        p = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,codec_name", "-of", "json", tmp.name],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15,
        )
        ok = (p.returncode == 0)
        info = None
        if ok:
            try:
                info = json.loads(p.stdout.decode("utf-8", "replace"))
            except Exception:
                pass
        return {"valid": ok and bool((info or {}).get("streams")), "rc": p.returncode, "size": len(data), "stderr": p.stderr.decode("utf-8", "replace")[:200], "streams": len((info or {}).get("streams") or [])}
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def dm_swap(name, table):
    run("dmsetup", "suspend", "--nolockfs", name)
    run("dmsetup", "load", name, "--table", table)
    run("dmsetup", "resume", name)


def inspect_xml(path):
    p = Path(path)
    if not p.exists():
        return {"exists": False}
    raw = p.read_bytes()
    rec = {"exists": True, "size": len(raw)}
    try:
        root = ET.fromstring(raw)
        rec["valid_xml"] = True
        rec["ServerName"] = root.findtext("ServerName")
        rec["UICulture"] = root.findtext("UICulture")
        rec["IsStartupWizardCompleted"] = root.findtext("IsStartupWizardCompleted")
        rec["LibraryScanFanoutConcurrency"] = root.findtext("LibraryScanFanoutConcurrency")
    except Exception as e:
        rec["valid_xml"] = False
        rec["parse_error"] = str(e)[:200]
    return rec


def run_ctrl_f05(base, token, item_id, transcode_dir, config_dir):
    res = {}
    dev_id = "r3-f05-dev"

    def fetch_seg_url(sess_id):
        # Request HLS master playlist with low bitrate so Jellyfin transcodes into transcode_dir
        q = {
            "MediaSourceId": item_id,
            "DeviceId": dev_id,
            "PlaySessionId": sess_id,
            "VideoCodec": "h264",
            "AudioCodec": "aac",
            "VideoBitrate": "250000",
            "AudioBitrate": "64000",
            "TranscodingMaxAudioChannels": "2",
            "SegmentContainer": "ts",
            "MinSegments": "1",
            "BreakOnNonKeyFrames": "true",
        }
        st, body = api(base, "GET", f"/Videos/{item_id}/master.m3u8", token=token, query=q, raw_bytes=True)
        txt = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
        if st != 200:
            return None, f"master {st}: {txt[:200]}"
        main_line = next((ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.startswith("#")), None)
        if not main_line:
            return None, f"no variant in master: {txt[:200]}"
        main_path = main_line if main_line.startswith("/") else f"/Videos/{item_id}/{main_line}"
        st2, body2 = api(base, "GET", main_path, token=token, raw_bytes=True)
        txt2 = body2.decode("utf-8", "replace") if isinstance(body2, bytes) else str(body2)
        if st2 != 200:
            return None, f"variant {st2}: {txt2[:200]}"
        # Match segment line with query params (e.g., hls1/main/0.ts?MediaSourceId=...)
        seg_line = next((ln.strip() for ln in txt2.splitlines() if ln.strip() and not ln.startswith("#") and ".ts" in ln), None)
        if not seg_line:
            return None, f"no .ts segment in variant: {txt2[:250]}"
        seg_path = seg_line if seg_line.startswith("/") else f"/Videos/{item_id}/{seg_line}"
        return seg_path, None

    def list_ts():
        out = []
        for p in sorted(glob.glob(os.path.join(transcode_dir, "**", "*.ts"), recursive=True)):
            st = os.stat(p)
            out.append({"name": os.path.basename(p), "size": st.st_size, "ino": st.st_ino})
        return out

    def fill_tmpfs_full():
        filler = os.path.join(transcode_dir, "enospc.fill")
        with open(filler, "wb") as f:
            blk = b"\x00" * 65536
            while True:
                try:
                    f.write(blk)
                except OSError:
                    break
        # Top off remaining bytes
        try:
            with open(filler + ".tail", "wb") as f:
                while True:
                    f.write(b"\x00" * 1024)
        except OSError:
            pass
        return filler

    def clear_fillers():
        for p in glob.glob(os.path.join(transcode_dir, "enospc.fill*")):
            try:
                os.unlink(p)
            except OSError:
                pass

    # --- Arm 1: ENOSPC 0-byte 200 + immediate same-session retry + DELETE /Videos/ActiveEncodings recovery ---
    sess1 = "r3-f05-sess-manual"
    seg1, err1 = fetch_seg_url(sess1)
    if err1:
        return {"status": "INCONCLUSIVE", "error": err1}
    pre_log = len(server_log(config_dir))
    fill_tmpfs_full()
    st_e1, b_e1 = api(base, "GET", seg1, token=token, raw_bytes=True, device_id=dev_id, timeout=60)
    ts_after_enospc = list_ts()
    delta_log1 = server_log(config_dir)[pre_log:]
    ffmpeg_exit_lines = [ln for ln in delta_log1.splitlines() if "FFmpeg exited" in ln or "No space left" in ln or "Transcoding" in ln][-6:]
    clear_fillers()
    st_retry1, b_retry1 = api(base, "GET", seg1, token=token, raw_bytes=True, device_id=dev_id, timeout=60)
    ts_after_retry1 = list_ts()
    # Now call DELETE /Videos/ActiveEncodings
    st_del, _ = api(base, "DELETE", "/Videos/ActiveEncodings", token=token, query={"deviceId": dev_id, "playSessionId": sess1})
    time.sleep(1.5)
    ts_after_del = list_ts()
    st_post_del, b_post_del = api(base, "GET", seg1, token=token, raw_bytes=True, device_id=dev_id, timeout=60)
    probe_post_del = ffprobe_bytes(b_post_del if isinstance(b_post_del, bytes) else b"")
    res["arm1_manual_active_encodings_cleanup"] = {
        "enospc_http": st_e1, "enospc_bytes": len(b_e1) if isinstance(b_e1, bytes) else None,
        "ts_after_enospc": ts_after_enospc,
        "ffmpeg_log_excerpts": ffmpeg_exit_lines,
        "immediate_retry_http": st_retry1, "immediate_retry_bytes": len(b_retry1) if isinstance(b_retry1, bytes) else None,
        "ts_after_immediate_retry": ts_after_retry1,
        "delete_active_encodings_http": st_del,
        "ts_after_delete": ts_after_del,
        "post_delete_same_session_http": st_post_del,
        "post_delete_same_session_bytes": len(b_post_del) if isinstance(b_post_del, bytes) else None,
        "post_delete_ffprobe": probe_post_del,
        "indefinite_poisoning_disproved_by_manual_cleanup": bool(st_post_del == 200 and probe_post_del.get("valid")),
    }
    # Clean up sess1 files
    api(base, "DELETE", "/Videos/ActiveEncodings", token=token, query={"deviceId": dev_id, "playSessionId": sess1})
    time.sleep(1)

    # --- Arm 2: 70s OnTranscodeKillTimerStopped auto-cleanup WITHOUT manual DELETE ---
    sess2 = "r3-f05-sess-timer"
    seg2, err2 = fetch_seg_url(sess2)
    if not err2:
        fill_tmpfs_full()
        st_e2, b_e2 = api(base, "GET", seg2, token=token, raw_bytes=True, device_id=dev_id, timeout=60)
        ts_e2 = list_ts()
        clear_fillers()
        time.sleep(70)
        ts_after_70s = list_ts()
        st_post_70s, b_post_70s = api(base, "GET", seg2, token=token, raw_bytes=True, device_id=dev_id, timeout=60)
        probe_70s = ffprobe_bytes(b_post_70s if isinstance(b_post_70s, bytes) else b"")
        res["arm2_70s_kill_timer_autoclean"] = {
            "enospc_http": st_e2, "enospc_bytes": len(b_e2) if isinstance(b_e2, bytes) else None,
            "ts_after_enospc": ts_e2,
            "ts_after_70s_wait": ts_after_70s,
            "post_70s_same_session_http": st_post_70s,
            "post_70s_same_session_bytes": len(b_post_70s) if isinstance(b_post_70s, bytes) else None,
            "post_70s_ffprobe": probe_70s,
            "auto_recovered_after_70s": bool(st_post_70s == 200 and probe_70s.get("valid")),
        }
        api(base, "DELETE", "/Videos/ActiveEncodings", token=token, query={"deviceId": dev_id, "playSessionId": sess2})
        time.sleep(1)

    # --- Arm 3: Non-zero partial truncation (~32 KiB free -> truncated .ts served as 200!) ---
    sess3 = "r3-f05-sess-partial"
    seg3, err3 = fetch_seg_url(sess3)
    if not err3:
        filler = fill_tmpfs_full()
        # Carve out ~32 KiB free space so FFmpeg writes a non-zero truncated .ts before hitting ENOSPC
        if os.path.exists(filler):
            cur = os.path.getsize(filler)
            if cur > 36864:
                os.truncate(filler, cur - 36864)
        st_p3, b_p3 = api(base, "GET", seg3, token=token, raw_bytes=True, device_id=dev_id, timeout=60)
        ts_p3 = list_ts()
        clear_fillers()
        probe_p3 = ffprobe_bytes(b_p3 if isinstance(b_p3, bytes) else b"")
        res["arm3_partial_nonzero_truncation"] = {
            "http_status": st_p3,
            "bytes_served": len(b_p3) if isinstance(b_p3, bytes) else None,
            "ts_on_disk": ts_p3,
            "ffprobe": probe_p3,
        }
        api(base, "DELETE", "/Videos/ActiveEncodings", token=token, query={"deviceId": dev_id, "playSessionId": sess3})

    return res


def run_ctrl_f01_direct_eio(image_id, media_dir):
    """Direct dm-flakey error_writes ONLY around POST /System/Configuration (NO prior POST /Users/New!), separating EIO from EROFS."""
    base_dir = Path("/trial/f01_direct")
    base_dir.mkdir(parents=True, exist_ok=True)
    img = base_dir / "disk.img"
    with img.open("wb") as f:
        f.truncate(2600 * 1024 * 1024)
    loop = run("losetup", "--show", "--find", str(img)).stdout.decode().strip()
    sectors = int(run("blockdev", "--getsz", loop).stdout.decode().strip())
    dm_name = "jf_r3_f01"
    dm_dev = f"/dev/mapper/{dm_name}"
    mnt = base_dir / "mnt"
    cache = base_dir / "cache"
    mnt.mkdir()
    cache.mkdir()
    cname = "jf-slot5-f01"
    url = "http://127.0.0.1:18097"
    res = {}
    try:
        run("dmsetup", "create", dm_name, "--table", f"0 {sectors} linear {loop} 0")
        run("mkfs.ext4", "-q", "-F", "-m", "0", dm_dev)
        run("mount", dm_dev, str(mnt))
        os.chmod(mnt, 0o777)

        def start_c():
            run("docker", "rm", "-f", cname, check=False)
            run(
                "docker", "run", "-d", "--name", cname,
                "-p", "127.0.0.1:18097:8096",
                "-v", f"{mnt}:/config",
                "-v", f"{cache}:/cache",
                "-v", f"{media_dir}:/media",
                image_id,
            )

        start_c()
        if not wait_ready(url, 120):
            return {"status": "INCONCLUSIVE", "error": "f01 container startup timeout"}
        complete_wizard(url, "admin", "AdminPass123!", server_name="DirectEIO-Init")
        tok, _ = login(url, "admin", "AdminPass123!", device_id="r3-f01")
        st_g, cfg = api(url, "GET", "/System/Configuration", token=tok)
        cfg["ServerName"] = "Sentinel-DirectEIO-Baseline"
        cfg["UICulture"] = "en-GB"
        cfg["LibraryScanFanoutConcurrency"] = 3
        st_b, _ = api(url, "POST", "/System/Configuration", token=tok, body=cfg)
        run("sync")
        # Verify mount is rw BEFORE injecting error_writes
        mnt_before = [ln for ln in Path("/proc/mounts").read_text().splitlines() if str(mnt) in ln]
        res["baseline"] = {
            "post_status": st_b,
            "mount_opts_before": mnt_before,
            "xml_before": inspect_xml(mnt / "config" / "system.xml"),
        }

        # Drop page cache + arm error_writes ONLY right before POST /System/Configuration (NO POST /Users/New!)
        pre_log_len = len(server_log(str(mnt)))
        dm_swap(dm_name, f"0 {sectors} flakey {loop} 0 0 60 1 error_writes")
        cfg["ServerName"] = "Sentinel-DirectEIO-AttemptedUpdate"
        cfg["LibraryScanFanoutConcurrency"] = 7
        st_eio, body_eio = api(url, "POST", "/System/Configuration", token=tok, body=cfg)
        # Force sync so kernel flushes dirty pages against dm-flakey error_writes
        run("sync", check=False)
        mnt_after = [ln for ln in Path("/proc/mounts").read_text().splitlines() if str(mnt) in ln]
        _, live_after = api(url, "GET", "/System/Configuration", token=tok)
        delta_log = server_log(str(mnt))[pre_log_len:]
        err_lines = [ln for ln in delta_log.splitlines() if any(k in ln for k in ("IOException", "EIO", "Read-only", "EROFS", "system.xml", "ERR]"))][-10:]
        res["during_error_writes"] = {
            "post_status": st_eio,
            "post_body": str(body_eio)[:200],
            "mount_opts_after": mnt_after,
            "live_ServerName": live_after.get("ServerName") if isinstance(live_after, dict) else None,
            "live_Fanout": live_after.get("LibraryScanFanoutConcurrency") if isinstance(live_after, dict) else None,
            "xml_on_disk": inspect_xml(mnt / "config" / "system.xml"),
            "log_excerpts": err_lines,
        }

        # Stop container, restore clean linear dm table, remount cleanly, reboot Jellyfin and inspect EnsureStartupWizardIntegrity!
        run("docker", "stop", "-t", "10", cname, check=False)
        run("docker", "rm", "-f", cname, check=False)
        run("umount", str(mnt), check=False)
        dm_swap(dm_name, f"0 {sectors} linear {loop} 0")
        run("e2fsck", "-p", "-f", dm_dev, check=False)
        run("mount", dm_dev, str(mnt))
        res["post_remount_xml_before_boot"] = inspect_xml(mnt / "config" / "system.xml")
        pre_boot_log = len(server_log(str(mnt)))
        start_c()
        boot_ok = wait_ready(url, 120)
        res["post_reboot_healthy"] = boot_ok
        if boot_ok:
            tok2, _ = login(url, "admin", "AdminPass123!", device_id="r3-f01-b")
            _, cfg2 = api(url, "GET", "/System/Configuration", token=tok2)
            boot_log = server_log(str(mnt))[pre_boot_log:]
            wiz_lines = [ln for ln in boot_log.splitlines() if any(k in ln for k in ("Wizard", "wizard", "system.xml", "Error reading", "Configuration", "WRN]"))][-12:]
            res["post_reboot"] = {
                "api_ServerName": cfg2.get("ServerName") if isinstance(cfg2, dict) else None,
                "api_UICulture": cfg2.get("UICulture") if isinstance(cfg2, dict) else None,
                "api_IsStartupWizardCompleted": cfg2.get("IsStartupWizardCompleted") if isinstance(cfg2, dict) else None,
                "api_Fanout": cfg2.get("LibraryScanFanoutConcurrency") if isinstance(cfg2, dict) else None,
                "xml_after_boot": inspect_xml(mnt / "config" / "system.xml"),
                "boot_log_excerpts": wiz_lines,
            }
        return res
    finally:
        run("docker", "rm", "-f", cname, check=False)
        run("umount", str(mnt), check=False)
        run("dmsetup", "remove", dm_name, check=False)
        run("losetup", "-d", loop, check=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--config-dir", required=True)
    ap.add_argument("--media-dir", required=True)
    ap.add_argument("--transcode-dir", required=True)
    ap.add_argument("--image-id", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--stop-cmd", required=True)
    ap.add_argument("--start-cmd", required=True)
    ap.add_argument("--admin-user", default="admin")
    ap.add_argument("--admin-pass", default="AdminPass123!")
    cfg = ap.parse_args()

    out = {"harness": "slot5_repro_and_f01_f05_controls", "results": {}}
    tok, owner_id = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)

    # Seed movies
    vis_dir = Path(cfg.media_dir) / "vis"
    res_dir = Path(cfg.media_dir) / "res"
    for label, d, shade in [
        ("V1", vis_dir, 20), ("V2", vis_dir, 50), ("V3", vis_dir, 80),
        ("P_4K", vis_dir, 110), ("Q_1080p", vis_dir, 140), ("CtrlSingle", vis_dir, 170),
        ("H1", res_dir, 200),
    ]:
        f = d / label
        make_avi(f / f"{label}.avi", shade)
        (f / f"{label}.nfo").write_text(f"<movie><title>{label}</title><runtime>10</runtime></movie>\n")
    make_mp4_for_hls(vis_dir / "HlsSample" / "HlsSample.mp4")

    for name, path in [("VisLib", str(vis_dir)), ("ResLib", str(res_dir))]:
        api(cfg.base_url, "POST", "/Library/VirtualFolders", token=tok,
            query={"name": name, "collectionType": "movies", "paths": [path], "refreshLibrary": "false"},
            body={"LibraryOptions": {
                "EnableInternetProviders": False, "EnableRealtimeMonitor": False,
                "TypeOptions": [{"Type": "Movie", "MetadataFetchers": [], "ImageFetchers": []}],
            }})
    api(cfg.base_url, "POST", "/Library/Refresh", token=tok)
    items = {}
    t0 = time.monotonic()
    while time.monotonic() - t0 < 120:
        st, d = api(cfg.base_url, "GET", "/Items", token=tok, query={"recursive": "true", "includeItemTypes": "Movie"})
        if st == 200 and isinstance(d, dict):
            by_name = {it["Name"]: gid(it["Id"]) for it in d.get("Items", [])}
            if all(k in by_name for k in ("V1", "V2", "V3", "H1", "P_4K", "Q_1080p", "CtrlSingle", "HlsSample")):
                items = by_name
                break
        time.sleep(2)
    if not items:
        raise RuntimeError("Movies failed to index")
    lbl = {v: k for k, v in items.items()}

    # 1. REPRO-R3-01 (PROP-24 fresh reproduction)
    _, folders = api(cfg.base_url, "GET", "/Library/VirtualFolders", token=tok)
    vis_lib_id = next(gid(f["ItemId"]) for f in folders if f["Name"] == "VisLib")
    _, h1_it = api(cfg.base_url, "GET", f"/Users/{owner_id}/Items/{items['H1']}", token=tok)
    h1_it["Tags"] = ["HiddenTag"]
    api(cfg.base_url, "POST", f"/Items/{items['H1']}", token=tok, body=h1_it)
    _, ed = api(cfg.base_url, "POST", "/Users/New", token=tok, body={"Name": "ed_repro", "Password": "EdPass123!"})
    ed_id = gid(ed["Id"])
    _, ed_full = api(cfg.base_url, "GET", f"/Users/{ed_id}", token=tok)
    pol = ed_full["Policy"]
    pol.update(IsAdministrator=False, EnableAllFolders=False, EnabledFolders=[vis_lib_id], BlockedTags=["HiddenTag"])
    api(cfg.base_url, "POST", f"/Users/{ed_id}/Policy", token=tok, body=pol)
    ed_tok, _ = login(cfg.base_url, "ed_repro", "EdPass123!")

    repro_p24 = {}
    for arm_name, seq_l, mv_l, new_i, exp_l in [
        ("control_all_visible", ["V1", "V2", "V3"], "V1", 1, ["V2", "V1", "V3"]),
        ("witness_0_to_1", ["V1", "H1", "V2", "V3"], "V1", 1, ["V2", "V1", "V3"]),
        ("witness_move_to_end_0_to_2", ["V1", "V2", "H1", "V3"], "V1", 2, ["V2", "V3", "V1"]),
    ]:
        _, pl = api(cfg.base_url, "POST", "/Playlists", token=tok, body={
            "Name": f"Repro-{arm_name}", "Ids": [items[x] for x in seq_l], "UserId": owner_id,
            "MediaType": "Video", "IsPublic": False, "Users": [{"UserId": ed_id, "CanEdit": True}],
        })
        pid = gid(pl["Id"])
        api(cfg.base_url, "POST", f"/Playlists/{pid}/Users/{ed_id}", token=tok, body={"CanEdit": True})
        mv_st, _ = api(cfg.base_url, "POST", f"/Playlists/{pid}/Items/{items[mv_l]}/Move/{new_i}", token=ed_tok)
        _, p_own = api(cfg.base_url, "GET", f"/Playlists/{pid}/Items", token=tok, query={"userId": owner_id})
        _, p_ed = api(cfg.base_url, "GET", f"/Playlists/{pid}/Items", token=ed_tok, query={"userId": ed_id})
        ed_out = [lbl.get(gid(x["Id"]), x["Id"]) for x in p_ed.get("Items", [])]
        own_out = [lbl.get(gid(x["Id"]), x["Id"]) for x in p_own.get("Items", [])]
        repro_p24[arm_name] = {"http_status": mv_st, "owner": own_out, "editor": ed_out, "expected_editor": exp_l, "matches": ed_out == exp_l}
    out["results"]["REPRO-R3-01-PROP24"] = repro_p24

    # 2. REPRO-R3-02 (PROP-07 Continue Watching stale tile + direct-primary-completion control)
    api(cfg.base_url, "POST", "/Videos/MergeVersions", token=tok, query={"ids": f"{items['P_4K']},{items['Q_1080p']}"})
    time.sleep(1)
    _, mvlist = api(cfg.base_url, "GET", "/Items", token=tok, query={"recursive": "true", "includeItemTypes": "Movie"})
    vis_m = {gid(it["Id"]) for it in mvlist.get("Items", [])}
    prim_id, alt_id = (items["P_4K"], items["Q_1080p"]) if items["P_4K"] in vis_m else (items["Q_1080p"], items["P_4K"])
    t1, t2, t3 = "2026-12-20T18:00:00Z", "2026-12-20T18:10:00Z", "2026-12-20T18:20:00Z"
    for mid in (prim_id, items["CtrlSingle"]):
        api(cfg.base_url, "POST", f"/UserItems/{mid}/UserData", token=tok, body={"PlaybackPositionTicks": 1_200_000_000, "Played": False, "PlayCount": 1, "LastPlayedDate": t1})
    _, res_pre = api(cfg.base_url, "GET", f"/Users/{owner_id}/Items/Resume", token=tok)
    for mid in (alt_id, items["CtrlSingle"]):
        api(cfg.base_url, "POST", f"/UserItems/{mid}/UserData", token=tok, body={"PlaybackPositionTicks": 0, "Played": True, "PlayCount": 1, "LastPlayedDate": t2})
    _, res_after_alt = api(cfg.base_url, "GET", f"/Users/{owner_id}/Items/Resume", token=tok)
    _, ud_prim = api(cfg.base_url, "GET", f"/UserItems/{prim_id}/UserData", token=tok)

    # 3. REPRO-R3-03 (PROP-11 BoxSet DisplayOrder silent reset + no-add control)
    def setup_box(name, order):
        _, c = api(cfg.base_url, "POST", "/Collections", token=tok, query={"name": name, "ids": items["V1"]})
        cid = gid(c["Id"])
        time.sleep(1.5)
        _, it = api(cfg.base_url, "GET", f"/Users/{owner_id}/Items/{cid}", token=tok)
        it["DisplayOrder"] = order
        api(cfg.base_url, "POST", f"/Items/{cid}", token=tok, body=it)
        time.sleep(1.5)
        return cid

    box_add = setup_box("ReproBoxAdd", "SortName")
    box_ctrl = setup_box("ReproBoxCtrl", "SortName")
    api(cfg.base_url, "POST", f"/Collections/{box_add}/Items", token=tok, query={"ids": items["V2"]})
    time.sleep(2.5)

    # Cold restart main server to verify persistence of REPRO-R3-02 & REPRO-R3-03
    subprocess.run(cfg.stop_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    time.sleep(2)
    subprocess.run(cfg.start_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    if not wait_ready(cfg.base_url, 150):
        raise RuntimeError("Main server restart failed")
    tok, owner_id = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)

    _, res_post_restart = api(cfg.base_url, "GET", f"/Users/{owner_id}/Items/Resume", token=tok)
    # Disconfirming control: now mark PRIMARY P directly as Played=true, 0 ticks -> must clear Continue Watching!
    api(cfg.base_url, "POST", f"/UserItems/{prim_id}/UserData", token=tok, body={"PlaybackPositionTicks": 0, "Played": True, "PlayCount": 2, "LastPlayedDate": t3})
    _, res_after_direct_prim = api(cfg.base_url, "GET", f"/Users/{owner_id}/Items/Resume", token=tok)
    out["results"]["REPRO-R3-02-PROP07-RESUME"] = {
        "primary": lbl[prim_id], "alternate": lbl[alt_id],
        "resume_before_completion": [lbl.get(gid(x["Id"])) for x in res_pre.get("Items", [])],
        "resume_after_alt_completion": [lbl.get(gid(x["Id"])) for x in res_after_alt.get("Items", [])],
        "resume_after_cold_restart": [lbl.get(gid(x["Id"])) for x in res_post_restart.get("Items", [])],
        "primary_dto_after_alt_completion": {"Played": ud_prim.get("Played"), "PlaybackPositionTicks": ud_prim.get("PlaybackPositionTicks")},
        "resume_after_direct_primary_completion_control": [lbl.get(gid(x["Id"])) for x in res_after_direct_prim.get("Items", [])],
    }

    def get_disp(cid):
        rows = db_query(cfg.config_dir, "SELECT Data FROM BaseItems WHERE lower(replace(Id, '-', '')) = ?", (cid,))
        d = json.loads(rows[0]["Data"] or "{}") if rows else {}
        return next((v for k, v in d.items() if k.lower() == "displayorder"), None)

    out["results"]["REPRO-R3-03-BOXSET-DISPLAYORDER"] = {
        "add_arm_after_restart": get_disp(box_add),
        "no_add_control_after_restart": get_disp(box_ctrl),
    }

    # 4. CTRL-F05 (HLS ENOSPC cleanup + 70s kill timer + 32 KiB partial truncation)
    out["results"]["CTRL-F05-HLS"] = run_ctrl_f05(cfg.base_url, tok, items["HlsSample"], cfg.transcode_dir, cfg.config_dir)

    # Stop main container to free RAM before launching isolated dm-flakey container for CTRL-F01
    subprocess.run(cfg.stop_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

    # 5. CTRL-F01 (Direct dm-flakey error_writes without prior POST /Users/New)
    out["results"]["CTRL-F01-DIRECT-EIO"] = run_ctrl_f01_direct_eio(cfg.image_id, cfg.media_dir)

    Path(cfg.out_json).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
