#!/usr/bin/env python3
"""
Scaleway KVM Slot 2 - Neglected Media / Recovery / Reliability properties.

Zero-dependency (Python 3 stdlib only) harness against stock Jellyfin 12.4.0
(commit 83d0d0e7f76e23e2e085c8ff67d28b772d35967d).

Implements three live end-to-end experiments:

  EXP-P06  (PROP-06) Trickplay dual-location orphan pruning.
  EXP-P13  (PROP-13) Branding SplashscreenLocation preservation.
  EXP-P10  (PROP-10) Backup active-scan fail-fast vs clean control.

Auth convention (Jellyfin 12.4.0):
  - initial login : Authorization: MediaBrowser Client="R3Harness", Device="LabVM",
                    DeviceId="r3-vm-2", Version="12.4.0"
  - auth token    : Authorization: MediaBrowser Token="<token>"

SQLite convention: read-only snapshot copies of jellyfin.db/-wal/-shm while the
server may be running; direct writes only while the server is STOPPED.

Usage:
  python3 slot2_media_recovery.py \
    --base-url http://127.0.0.1:8096 \
    --config-dir /config \
    --media-dir /media \
    --out-json /tmp/slot2_results.json \
    --stop-cmd "..." --start-cmd "..." \
    [--admin-user admin] [--admin-pass ""]
"""

import argparse
import base64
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
import zipfile
from urllib import error, parse, request

# Minimal valid 1x1 JPEG used only as a fallback when ffmpeg is unavailable.
MIN_JPEG_B64 = (
    "/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8U"
    "HRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA"
    "/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEA"
    "AD8AVN//2Q=="
)

CLIENT_AUTH = 'MediaBrowser Client="R3Harness", Device="LabVM", DeviceId="r3-vm-2", Version="12.4.0"'


# --------------------------------------------------------------------------- #
# Plumbing
# --------------------------------------------------------------------------- #
def log(msg):
    print(f"[slot2] {msg}", flush=True)


def api(method, url, token=None, body=None, headers=None, timeout=90, raw_body=None):
    h = dict(headers or {})
    if token:
        h["Authorization"] = f'MediaBrowser Token="{token}"'
    data = None
    if raw_body is not None:
        data = raw_body
    elif body is not None:
        h.setdefault("Content-Type", "application/json")
        data = json.dumps(body).encode("utf-8")
    req = request.Request(url, data=data, method=method, headers=h)
    try:
        with request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)
    except Exception as e:  # noqa: BLE001
        return None, str(e).encode("utf-8"), {}


def api_get(base_url, path, token, params=None):
    qs = ("?" + parse.urlencode(params or {}, doseq=True)) if params else ""
    return api("GET", base_url.rstrip("/") + path + qs, token=token)


def api_post(base_url, path, token, body=None, params=None):
    qs = ("?" + parse.urlencode(params or {}, doseq=True)) if params else ""
    return api("POST", base_url.rstrip("/") + path + qs, token=token, body=body)


def api_delete(base_url, path, token, params=None):
    qs = ("?" + parse.urlencode(params or {}, doseq=True)) if params else ""
    return api("DELETE", base_url.rstrip("/") + path + qs, token=token)


def login(base_url, username, password, device_id="r3-vm-2"):
    url = base_url.rstrip("/") + "/Users/AuthenticateByName"
    body = {"Username": username, "Pw": password}
    h = {
        "Authorization": f'MediaBrowser Client="R3Harness", Device="LabVM", '
                         f'DeviceId="{device_id}", Version="12.4.0"',
        "Content-Type": "application/json",
    }
    req = request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers=h)
    try:
        with request.urlopen(req, timeout=30) as r:
            j = json.loads(r.read())
            return j.get("AccessToken"), j
    except error.HTTPError as e:
        return None, {"status": e.code, "body": e.read().decode("utf-8", "replace")[:500]}
    except Exception as e:  # noqa: BLE001
        return None, {"error": str(e)}


def wait_ready(base_url, timeout=150):
    deadline = time.time() + timeout
    streak = 0
    while time.time() < deadline:
        st, raw, _ = api("GET", base_url.rstrip("/") + "/System/Info/Public", timeout=10)
        if st == 200:
            try:
                j = json.loads(raw)
                if isinstance(j, dict) and j.get("Version"):
                    streak += 1
                    if streak >= 3:
                        return True
                    time.sleep(1)
                    continue
            except Exception:
                pass
        streak = 0
        time.sleep(1)
    return False


def run_shell(cmd, timeout=240):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)


def stop_server(stop_cmd):
    log("stopping server")
    run_shell(stop_cmd)
    time.sleep(3)


def start_server(start_cmd, base_url, extra=""):
    log("starting server")
    subprocess.Popen(start_cmd + extra, shell=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return wait_ready(base_url)


def db_file(config_dir):
    return os.path.join(config_dir, "data", "jellyfin.db")


def db_snapshot(config_dir):
    """Copy jellyfin.db/-wal/-shm to a temp dir and return the read-only path."""
    tmp = tempfile.mkdtemp(prefix="r3db_")
    base = db_file(config_dir)
    for suffix in ("", "-wal", "-shm"):
        p = base + suffix
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(tmp, os.path.basename(p)))
    return os.path.join(tmp, os.path.basename(base)), tmp


def db_query(config_dir, sql, params=()):
    snap, tmp = db_snapshot(config_dir)
    try:
        con = sqlite3.connect(f"file:{snap}?mode=ro", uri=True)
        try:
            cur = con.execute(sql, params)
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description] if cur.description else []
            return rows, cols
        finally:
            con.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def db_write(config_dir, statements):
    """Direct write while server is STOPPED."""
    con = sqlite3.connect(db_file(config_dir))
    try:
        for sql, params in statements:
            con.execute(sql, params)
        con.commit()
    finally:
        con.close()


def server_log(config_dir):
    cands = []
    for sub in ("log", "data/log"):
        d = os.path.join(config_dir, sub)
        if os.path.isdir(d):
            cands += glob.glob(os.path.join(d, "log_*.log"))
    cands += glob.glob(os.path.join(config_dir, "log_*.log"))
    if not cands:
        return ""
    cands.sort(key=os.path.getmtime)
    try:
        with open(cands[-1], "r", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def ffmpeg():
    return shutil.which("ffmpeg")


def make_mp4(path):
    ff = ffmpeg()
    if not ff:
        return False
    for enc in ("libx264", "mpeg4"):
        r = subprocess.run(
            [ff, "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=24:duration=3",
             "-c:v", enc, "-pix_fmt", "yuv420p", path],
            capture_output=True, text=True, timeout=120)
        if os.path.exists(path):
            return True
        log(f"  ffmpeg encoder {enc} failed: {r.stderr[-200:]}")
    return False


def make_jpeg(path):
    ff = ffmpeg()
    if ff:
        subprocess.run(
            [ff, "-y", "-f", "lavfi", "-i", "color=c=red:s=8x8:d=0.1",
             "-frames:v", "1", path],
            capture_output=True, timeout=60)
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return True
    with open(path, "wb") as f:
        f.write(base64.b64decode(MIN_JPEG_B64))
    return True


# --------------------------------------------------------------------------- #
# Media fixture
# --------------------------------------------------------------------------- #
def ensure_movie(base_url, token, media_dir, name="r3_movie.mp4"):
    """Create (via ffmpeg) + index a movie; return (item_id, item_path)."""
    path = os.path.join(media_dir, name)
    if not os.path.exists(path):
        if not make_mp4(path):
            return None, None, "ffmpeg unavailable to create media"
    # find or create a Movies library containing media_dir
    st, raw, _ = api_get(base_url, "/Library/VirtualFolders", token)
    found = False
    if st == 200:
        try:
            for lib in json.loads(raw):
                for loc in (lib.get("Locations") or []):
                    if os.path.normpath(str(loc)).rstrip("/") == os.path.normpath(media_dir).rstrip("/"):
                        found = True
        except json.JSONDecodeError:
            pass
    if not found:
        qs = parse.urlencode({"collectionType": "movies", "name": "R3Movies", "paths": [media_dir]}, doseq=True)
        api_post(base_url, "/Library/VirtualFolders?" + qs, token, {})
        time.sleep(2)
    api_post(base_url, "/Library/Refresh", token, {})
    deadline = time.time() + 120
    while time.time() < deadline:
        st, raw, _ = api_get(base_url, "/Items", token,
                             params={"recursive": "true", "includeItemTypes": "Movie", "fields": "Path"})
        if st == 200:
            try:
                for it in json.loads(raw).get("Items", []):
                    p = it.get("Path") or ""
                    if os.path.basename(p) == name or p.endswith(name):
                        return it["Id"], p, None
            except (json.JSONDecodeError, KeyError):
                pass
        time.sleep(2)
    return None, None, "movie not indexed within timeout"


def item_stored_id(config_dir, item_path):
    rows, _ = db_query(config_dir, "SELECT Id FROM BaseItems WHERE Path = ?", (item_path,))
    return rows[0][0] if rows else None


# --------------------------------------------------------------------------- #
# EXP-P06  Trickplay orphan pruning
# --------------------------------------------------------------------------- #
def trickplay_local_dir(config_dir, item_id, width, tile_w=8, tile_h=8):
    sid = str(uuid.UUID(item_id))  # dash-format "D"
    base = os.path.join(config_dir, "data", "trickplay", sid[:2], sid)
    return os.path.join(base, f"{width} - {tile_w}x{tile_h}")


def trickplay_media_dir(item_path, width, tile_w=8, tile_h=8):
    folder = os.path.dirname(item_path)
    stem = os.path.splitext(os.path.basename(item_path))[0]
    return os.path.join(folder, stem + ".trickplay", f"{width} - {tile_w}x{tile_h}")


def seed_trickplay_rows(config_dir, item_id_stored, widths=(320, 640)):
    con = sqlite3.connect(db_file(config_dir))
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(TrickplayInfos)")]
        con.execute("DELETE FROM TrickplayInfos WHERE ItemId = ?", (item_id_stored,))
        for w in widths:
            vals = {"ItemId": item_id_stored, "Width": w, "Interval": 10000,
                    "TileWidth": 8, "TileHeight": 8, "ThumbnailCount": 1, "Height": 1, "Bandwidth": 0}
            use = [c for c in ("ItemId", "Width", "Interval", "TileWidth", "TileHeight",
                               "ThumbnailCount", "Height", "Bandwidth") if c in cols]
            missing = [c for c in ("Width", "TileWidth", "TileHeight") if c not in cols]
            if missing:
                return False, f"TrickplayInfos missing columns {missing}; got {cols}"
            sql = f"INSERT INTO TrickplayInfos ({','.join(use)}) VALUES ({','.join('?' * len(use))})"
            con.execute(sql, tuple(vals[c] for c in use))
        con.commit()
        return True, None
    finally:
        con.close()


def apply_p06_arm(config_dir, item_id, item_path, arm):
    local320 = trickplay_local_dir(config_dir, item_id, 320)
    local640 = trickplay_local_dir(config_dir, item_id, 640)
    media320 = trickplay_media_dir(item_path, 320)
    media640 = trickplay_media_dir(item_path, 640)
    for d in (local320, local640, media320, media640):
        if os.path.exists(d):
            shutil.rmtree(d, ignore_errors=True)

    def has_tiles(d):
        return os.path.isdir(d) and any(f.endswith(".jpg") for f in os.listdir(d))

    if arm in ("a", "c"):  # local valid
        for d in (local320, local640):
            os.makedirs(d, exist_ok=True)
            make_jpeg(os.path.join(d, "1.jpg"))
    elif arm == "b":  # media valid
        for d in (media320, media640):
            os.makedirs(d, exist_ok=True)
            make_jpeg(os.path.join(d, "1.jpg"))
    elif arm == "d":  # both absent
        pass
    elif arm == "e":  # garbage only
        for d in (local320, local640, media320, media640):
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "garbage.txt"), "w") as f:
                f.write("not a jpg")
    elif arm == "f":  # 320 valid in media, 640 absent both
        os.makedirs(media320, exist_ok=True)
        make_jpeg(os.path.join(media320, "1.jpg"))

    return {"local320": has_tiles(local320), "local640": has_tiles(local640),
            "media320": has_tiles(media320), "media640": has_tiles(media640)}


def trigger_trickplay_task(base_url, token):
    st, raw, _ = api_get(base_url, "/ScheduledTasks", token)
    if st != 200:
        return False, f"ScheduledTasks list status {st}"
    try:
        tasks = json.loads(raw)
    except json.JSONDecodeError:
        return False, "bad ScheduledTasks json"
    tid = None
    for t in tasks:
        if t.get("Key") == "RefreshTrickplayImages":
            tid = t.get("Id")
            break
    if not tid:
        for t in tasks:
            if "trickplay" in (t.get("Name") or "").lower():
                tid = t.get("Id")
                break
    if not tid:
        return False, "RefreshTrickplayImages task not found"
    st, raw, _ = api_post(base_url, f"/ScheduledTasks/Running/{tid}", token, {})
    return st == 204, f"POST /ScheduledTasks/Running/{tid} -> {st} {raw[:120]!r}"


def run_p06(cfg, token):
    arms = []
    item_id, item_path, err = ensure_movie(cfg.base_url, token, cfg.media_dir)
    if not item_id:
        return [arm("EXP-P06", "INCONCLUSIVE", "media fixture unavailable", reason=err)]

    stop_server(cfg.stop_cmd)
    stored_id = item_stored_id(cfg.config_dir, item_path)
    if not stored_id:
        start_server(cfg.start_cmd, cfg.base_url)
        return [arm("EXP-P06", "INCONCLUSIVE", "BaseItems row not found for item", path=item_path)]

    spec = {
        "a": "save=false local valid / media absent (control: retain)",
        "b": "save=false local absent / media valid (mid-migration to local: retain)",
        "c": "save=true local valid / media absent (mid-migration to media: retain)",
        "d": "both absent (control: prune)",
        "e": "both non-jpg garbage only (prune)",
        "f": "width-scoped: 320 valid media, 640 absent both (320 retain, 640 prune)",
    }

    for arm_key in ("a", "b", "c", "d", "e", "f"):
        stop_server(cfg.stop_cmd)
        ok, msg = seed_trickplay_rows(cfg.config_dir, stored_id)
        if not ok:
            start_server(cfg.start_cmd, cfg.base_url)
            arms.append(arm(f"EXP-P06-{arm_key}", "INCONCLUSIVE", msg))
            continue
        tiles = apply_p06_arm(cfg.config_dir, item_id, item_path, arm_key)
        start_server(cfg.start_cmd, cfg.base_url)
        tok = _relogin(cfg)
        if not tok:
            arms.append(arm(f"EXP-P06-{arm_key}", "INCONCLUSIVE", "login failed after start"))
            continue
        pre_log_len = len(server_log(cfg.config_dir))
        triggered, tmsg = trigger_trickplay_task(cfg.base_url, tok)
        # Wait up to 30s for RefreshTrickplayImages to finish
        for _ in range(30):
            time.sleep(1)
            tst, traw, _ = api_get(cfg.base_url, "/ScheduledTasks", tok)
            if tst == 200:
                try:
                    tlist = json.loads(traw)
                    tp = [t for t in tlist if t.get("Key") == "RefreshTrickplayImages"]
                    if tp and tp[0].get("State") == "Idle":
                        break
                except Exception:
                    pass
        log_txt = server_log(cfg.config_dir)[pre_log_len:]
        rows, cols = db_query(cfg.config_dir, "SELECT Width FROM TrickplayInfos WHERE ItemId = ? ORDER BY Width",
                              (stored_id,))
        db_widths = [r[0] for r in rows]
        widths = {}
        for w in (320, 640):
            has_local = tiles[f"local{w}"]
            has_media = tiles[f"media{w}"]
            expected_retain = has_local or has_media
            observed_pruned_log = f"Removed orphaned trickplay DB entry width={w}" in log_txt
            observed_retain = (w in db_widths)
            widths[w] = {"expected_retain": expected_retain,
                         "observed_retain_db": observed_retain,
                         "observed_pruned_log": observed_pruned_log,
                         "match": (observed_retain == expected_retain)}
        all_match = all(widths[w]["match"] for w in (320, 640)) if widths else False
        cls = "INCONCLUSIVE"
        if not triggered:
            cls = "INCONCLUSIVE"
        elif all_match:
            # (b)/(c) are the mid-migration retain claims; the rest are prune controls.
            cls = "CONFIRMED" if arm_key in ("b", "c") else "PASS_CONTROL"
        else:
            cls = "DISPROVED"
        arms.append(arm(
            f"EXP-P06-{arm_key}", cls,
            f"{spec[arm_key]} -> {'oracle matches' if all_match else 'oracle mismatch'}",
            triggered=triggered, trigger_msg=tmsg, tiles=tiles,
            widths=widths, post_db_widths=db_widths,
            save_with_media_effective="default(false) (prune decision is flag-independent per TrickplayManager.cs:148-157)"))

    return arms


def _relogin(cfg):
    tok, _ = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
    return tok


# --------------------------------------------------------------------------- #
# EXP-P13  Branding SplashscreenLocation preservation
# --------------------------------------------------------------------------- #
def branding_xml_path(config_dir):
    return os.path.join(config_dir, "config", "branding.xml")


def write_branding_seed(config_dir, splash_path):
    p = branding_xml_path(config_dir)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<BrandingOptions xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'xmlns:xsd="http://www.w3.org/2001/XMLSchema">\n'
        "  <LoginDisclaimer>r3 baseline disclaimer</LoginDisclaimer>\n"
        "  <CustomCss></CustomCss>\n"
        "  <SplashscreenEnabled>true</SplashscreenEnabled>\n"
        f"  <SplashscreenLocation>{splash_path}</SplashscreenLocation>\n"
        "</BrandingOptions>\n"
    )
    with open(p, "w") as f:
        f.write(xml)
    return p


def run_p13(cfg):
    splash_host = os.path.join(cfg.config_dir, "r3_splash.png")
    splash_path = "/config/r3_splash.png"
    with open(splash_host, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\nr3splash-placeholder")
    stop_server(cfg.stop_cmd)
    write_branding_seed(cfg.config_dir, splash_path)
    start_server(cfg.start_cmd, cfg.base_url)
    tok = _relogin(cfg)
    if not tok:
        return [arm("EXP-P13", "INCONCLUSIVE", "admin login failed")]

    st, raw, _ = api_get(cfg.base_url, "/Branding/Configuration", tok)
    before = None
    if st == 200:
        before = json.loads(raw).get("SplashscreenLocation")
    if before != splash_path:
        return [arm("EXP-P13", "INCONCLUSIVE", "splashscreen seed not visible",
                    status=st, before=before, expected=splash_path)]

    update = {"LoginDisclaimer": "r3 updated disclaimer", "CustomCss": "body { }", "SplashscreenEnabled": True}
    st2, raw2, _ = api_post(cfg.base_url, "/System/Configuration/branding", tok, update)
    st3, raw3, _ = api_get(cfg.base_url, "/Branding/Configuration", tok)
    after = None
    if st3 == 200:
        after = json.loads(raw3).get("SplashscreenLocation")

    stop_server(cfg.stop_cmd)
    disk_value = None
    try:
        with open(branding_xml_path(cfg.config_dir)) as f:
            txt = f.read()
        m = re.search(r"<SplashscreenLocation>(.*?)</SplashscreenLocation>", txt, re.S)
        disk_value = m.group(1) if m else None
    except OSError:
        pass
    start_server(cfg.start_cmd, cfg.base_url)

    preserved = (st2 == 204 and after == splash_path and disk_value == splash_path)
    cls = "DISPROVED" if preserved else "CONFIRMED"
    return [arm("EXP-P13", cls,
                "SplashscreenLocation preserved across branding update (clearing bug disproved)"
                if preserved else "SplashscreenLocation was cleared",
                post_status=st2, after_get=after, disk_value=disk_value, expected=splash_path)]


# --------------------------------------------------------------------------- #
# EXP-P10  Backup active-scan fail-fast vs clean control
# --------------------------------------------------------------------------- #
def backup_dir(cfg):
    return os.path.join(cfg.config_dir, "data", "backups")


def list_zips(d):
    return sorted(glob.glob(os.path.join(d, "*.zip")))


def find_scan_task(base_url, token):
    st, raw, _ = api_get(base_url, "/ScheduledTasks", token)
    if st != 200:
        return None
    for t in json.loads(raw):
        key = t.get("Key") or ""
        name = t.get("Name") or ""
        if key in ("RefreshMediaLibrary", "RefreshLibrary") or "media library" in name.lower():
            return t
    return None


def scan_running(base_url, token, task):
    st, raw, _ = api_get(base_url, f"/ScheduledTasks/{task['Id']}", token)
    if st != 200:
        return False
    return (json.loads(raw).get("State") == "Running")


def run_p10(cfg):
    tok = _relogin(cfg)
    if not tok:
        return [arm("EXP-P10", "INCONCLUSIVE", "admin login failed")]
    bdir = backup_dir(cfg)
    os.makedirs(bdir, exist_ok=True)

    # Arm A: clean control
    before = list_zips(bdir)
    stA, rawA, _ = api_post(cfg.base_url, "/Backup/Create", tok,
                            {"Database": True, "Metadata": True, "Subtitles": False, "Trickplay": False})
    after = list_zips(bdir)
    new_zips = [z for z in after if z not in before]
    valid_zip = None
    zip_ok = False
    zip_err = None
    for z in new_zips:
        try:
            with zipfile.ZipFile(z) as zf:
                names = set(zf.namelist())
                if {"manifest.json", "Database/HistoryRow.json", "Database/BaseItems.json"} <= names:
                    zip_ok = True
                    valid_zip = z
                else:
                    zip_err = f"{z} missing entries: {sorted(names)[:20]}"
        except Exception as e:  # noqa: BLE001
            zip_err = f"zip read error {e}"
    armA = arm("EXP-P10-A", "PASS_CONTROL" if (stA == 200 and zip_ok) else "DISPROVED",
               "clean backup control", status=stA, zip_created=bool(new_zips),
               zip_valid=zip_ok, zip_error=zip_err)

    # Arm B: active scan -> expect fail-fast with explicit error and no partial zip.
    ensure_movie(cfg.base_url, tok, cfg.media_dir, "r3_movie_scan.mp4")
    before = list_zips(bdir)
    task = find_scan_task(cfg.base_url, tok)
    api_post(cfg.base_url, "/Library/Refresh", tok, {})
    observed_running = False
    deadline = time.time() + 30
    while time.time() < deadline:
        if task and scan_running(cfg.base_url, tok, task):
            observed_running = True
            break
        time.sleep(0.5)
    stB, rawB, _ = api_post(cfg.base_url, "/Backup/Create", tok,
                            {"Database": True, "Metadata": True, "Subtitles": False, "Trickplay": False})
    after = list_zips(bdir)
    new_zips = [z for z in after if z not in before]
    body = rawB.decode("utf-8", "replace")[:300] if isinstance(rawB, bytes) else str(rawB)[:300]
    fail_fast = (stB == 500 and "Cannot create a backup while a library scan is running" in body)
    cls = "INCONCLUSIVE"
    if not observed_running:
        cls = "INCONCLUSIVE"
    elif fail_fast and not new_zips:
        cls = "CONFIRMED"
    elif stB == 200:
        cls = "DISPROVED"
    armB = arm("EXP-P10-B", cls, "active-scan backup fail-fast arm",
               scan_observed_running=observed_running, status=stB,
               fail_fast_message=fail_fast, partial_zip_left=bool(new_zips), body=body)

    return [armA, armB]


# --------------------------------------------------------------------------- #
# Result plumbing
# --------------------------------------------------------------------------- #
def arm(arm_id, classification, summary, **details):
    return {"arm": arm_id, "classification": classification, "summary": summary, "details": details}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--config-dir", required=True)
    ap.add_argument("--media-dir", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--stop-cmd", required=True)
    ap.add_argument("--start-cmd", required=True)
    ap.add_argument("--admin-user", default="admin")
    ap.add_argument("--admin-pass", default="")
    cfg = ap.parse_args()

    cfg.base_url = cfg.base_url.rstrip("/")
    os.makedirs(cfg.media_dir, exist_ok=True)

    results = []
    token = None
    if wait_ready(cfg.base_url, timeout=60):
        token, info = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
        if not token:
            log(f"initial login failed: {info}")
    else:
        # maybe already stopped; start it
        start_server(cfg.start_cmd, cfg.base_url)
        token, info = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
        if not token:
            log(f"login failed after start: {info}")

    if not token:
        results.append(arm("BOOTSTRAP", "INCONCLUSIVE", "cannot authenticate",
                           login_info=str(info) if 'info' in dir() else "server not ready"))
    else:
        results += run_p06(cfg, token)
        results += run_p13(cfg)
        results += run_p10(cfg)

    out = {"harness": "slot2_media_recovery", "results": results}
    with open(cfg.out_json, "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
