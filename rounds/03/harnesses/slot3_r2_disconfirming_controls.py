#!/usr/bin/env python3
"""
Scaleway KVM Slot 3 - Joint Round 2 disconfirming controls demanded by all three
providers. Zero-dependency (Python 3 stdlib only) against stock Jellyfin 12.4.0
(commit 83d0d0e7f76e23e2e085c8ff67d28b772d35967d).

Arms:
  CTRL-F03  FAULT-03 cold-restart B-first vs A-first + GUID row check.
  CTRL-F05  FAULT-05 HLS 65s kill-timer / DELETE /Videos/ActiveEncodings cleanup
            recovery + non-zero 32 KiB truncation.
  CTRL-F07  FAULT-07 isolated userCount==1 (500) vs adminCount==1,userCount==2
            (400) + shared playlist transfer + adminCount==2 control.
  CTRL-F02  FAULT-02 valid-archive recovery after wipe + omitted vs corrupt
            BaseItems.json + missing manifest control.

Auth: Authorization: MediaBrowser Token="<token>"; login via
Authorization: MediaBrowser Client=... header. SQLite read via read-only snapshot
copies; direct writes only while the server is STOPPED.

Usage:
  python3 slot3_r2_disconfirming_controls.py \\
    --base-url http://127.0.0.1:8096 --config-dir /config --media-dir /media \\
    --out-json /tmp/slot3_results.json --stop-cmd "..." --start-cmd "..." \\
    [--admin-user admin] [--admin-pass ""] [--transcode-tmp /cache/transcodes]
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
import zipfile
from urllib import error, parse, request

CLIENT_AUTH = 'MediaBrowser Client="R3Harness", Device="LabVM", DeviceId="r3-vm-2", Version="12.4.0"'


def log(m):
    print(f"[slot3] {m}", flush=True)


def api(method, url, token=None, body=None, headers=None, timeout=120, raw_body=None):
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
    h = {"Authorization": f'MediaBrowser Client="R3Harness", Device="LabVM", '
                          f'DeviceId="{device_id}", Version="12.4.0"',
         "Content-Type": "application/json"}
    req = request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers=h)
    try:
        with request.urlopen(req, timeout=30) as r:
            j = json.loads(r.read())
            return j.get("AccessToken"), j
    except error.HTTPError as e:
        return None, {"status": e.code, "body": e.read().decode("utf-8", "replace")[:400]}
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


def start_server(start_cmd, base_url, extra="", timeout=120):
    log(f"starting server extra={extra!r}")
    subprocess.run(start_cmd + extra, shell=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    # Wait for either HTTP readiness or container exit (critical for failing --restore-archive runs!)
    deadline = time.time() + timeout
    streak = 0
    while time.time() < deadline:
        st, raw, _ = api("GET", base_url.rstrip("/") + "/System/Info/Public", timeout=5)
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
        # Check if docker container already exited
        chk = subprocess.run("docker inspect -f '{{.State.Running}}' jf-slot3", shell=True,
                             capture_output=True, text=True)
        if chk.returncode == 0 and chk.stdout.strip() == "false":
            log("container exited before becoming HTTP ready")
            return False
        time.sleep(1)
    return False


def db_file(config_dir):
    return os.path.join(config_dir, "data", "jellyfin.db")


def db_snapshot(config_dir):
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
    con = sqlite3.connect(db_file(config_dir))
    try:
        for sql, params in statements:
            con.execute(sql, params)
        con.commit()
    finally:
        con.close()


def arm(arm_id, classification, summary, **details):
    return {"arm": arm_id, "classification": classification, "summary": summary, "details": details}


def ffmpeg():
    return shutil.which("ffmpeg")


def make_mp4(path):
    ff = ffmpeg()
    if not ff:
        return False
    for enc in ("libx264", "mpeg4"):
        subprocess.run([ff, "-y", "-f", "lavfi", "-i",
                        "testsrc=size=320x240:rate=24:duration=4", "-c:v", enc,
                        "-pix_fmt", "yuv420p", path], capture_output=True, timeout=120)
        if os.path.exists(path):
            return True
    return False


def ensure_movie(base_url, token, media_dir, name="r3_movie.mp4"):
    path = os.path.join(media_dir, name)
    if not os.path.exists(path) and not make_mp4(path):
        return None, None, "ffmpeg unavailable"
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
    return None, None, "not indexed"


def item_stored_id_by_path(config_dir, item_path):
    rows, _ = db_query(config_dir, "SELECT Id FROM BaseItems WHERE Path = ?", (item_path,))
    return rows[0][0] if rows else None


def create_user(base_url, token, name, password, is_admin=False):
    body = {"Name": name, "Password": password}
    st, raw, _ = api_post(base_url, "/Users/New", token, body)
    uid = None
    try:
        uid = json.loads(raw).get("Id") if raw else None
    except (json.JSONDecodeError, AttributeError):
        uid = None
    if not uid:
        st2, raw2, _ = api_get(base_url, "/Users", token)
        if st2 == 200:
            for u in json.loads(raw2):
                if u.get("Name") == name:
                    uid = u.get("Id")
    if is_admin and uid:
        api_post(base_url, f"/Users/{uid}/Policy", token, {"IsAdministrator": True})
    return uid


def user_stored_id(config_dir, username):
    rows, _ = db_query(config_dir, "SELECT Id FROM Users WHERE Username = ?", (username,))
    return rows[0][0] if rows else None


def _tok(cfg):
    t, _ = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
    return t


def batch_userdata(base_url, token, item_id):
    st, raw, _ = api_get(base_url, "/Items", token,
                         params={"recursive": "true", "includeItemTypes": "Movie", "fields": "UserData"})
    if st != 200:
        return None, f"status {st}"
    for it in json.loads(raw).get("Items", []):
        if it.get("Id") == item_id:
            return it.get("UserData"), None
    return None, "item not in batch"


def single_userdata(base_url, token, item_id):
    st, raw, _ = api_get(base_url, f"/UserItems/{item_id}/UserData", token)
    if st != 200:
        return None, f"status {st} {raw[:120]!r}"
    return json.loads(raw), None


# --------------------------------------------------------------------------- #
# CTRL-F03
# --------------------------------------------------------------------------- #
def run_f03(cfg):
    token = _tok(cfg)
    if not token:
        return [arm("CTRL-F03", "INCONCLUSIVE", "admin login failed")]
    item_id, item_path, err = ensure_movie(cfg.base_url, token, cfg.media_dir, "r3_movie.mp4")
    if not item_id:
        return [arm("CTRL-F03", "INCONCLUSIVE", err)]
    stored_item = item_stored_id_by_path(cfg.config_dir, item_path)

    pw = "R3pass!2345"
    ids = {}
    for name in ("r3_A", "r3_B", "r3_C", "r3_D"):
        ids[name] = create_user(cfg.base_url, token, name, pw)
    if not all(ids.values()):
        return [arm("CTRL-F03", "INCONCLUSIVE", "user creation incomplete", ids=ids)]

    stop_server(cfg.stop_cmd)
    a_id = user_stored_id(cfg.config_dir, "r3_A")
    b_id = user_stored_id(cfg.config_dir, "r3_B")
    c_id = user_stored_id(cfg.config_dir, "r3_C")
    d_id = user_stored_id(cfg.config_dir, "r3_D")
    rows, _ = db_query(cfg.config_dir, "SELECT COALESCE(MAX(InternalId),0) FROM Users")
    common = int(rows[0][0]) + 100
    db_write(cfg.config_dir, [
        ("UPDATE Users SET InternalId = ? WHERE Id = ?", (common, a_id)),
        ("UPDATE Users SET InternalId = ? WHERE Id = ?", (common, b_id)),
        ("UPDATE Users SET InternalId = ? WHERE Id = ?", (common + 1, c_id)),
        ("UPDATE Users SET InternalId = ? WHERE Id = ?", (common + 2, d_id)),
    ])
    start_server(cfg.start_cmd, cfg.base_url)

    tok_a, _ = login(cfg.base_url, "r3_A", pw)
    tok_b, _ = login(cfg.base_url, "r3_B", pw)
    if not tok_a or not tok_b:
        return [arm("CTRL-F03", "INCONCLUSIVE", "A/B login failed", a=bool(tok_a), b=bool(tok_b))]

    # A writes private playback state on M1
    wr, raw_wr, _ = api_post(
        cfg.base_url, f"/Users/{ids['r3_A']}/Items/{item_id}/UserData", tok_a,
        {"Played": True, "PlaybackPositionTicks": 123456789, "IsFavorite": True,
         "LastPlayedDate": "2026-12-20T00:00:00.000Z"})

    # (1) direct SQLite UserData rows grouped by UserId GUID
    ud_rows, _ = db_query(
        cfg.config_dir,
        "SELECT UserId, Played, PlaybackPositionTicks, IsFavorite FROM UserData WHERE ItemId = ?",
        (stored_item,))
    guid_map = {}
    for uid, played, ticks, fav in ud_rows:
        guid_map[str(uid)] = {"Played": bool(played), "PlaybackPositionTicks": ticks, "IsFavorite": bool(fav)}
    a_has_row = a_id in guid_map
    b_has_row = b_id in guid_map

    # (2) live warm batch vs single for B
    b_batch, bbatch_err = batch_userdata(cfg.base_url, tok_b, item_id)
    b_single, bsingle_err = single_userdata(cfg.base_url, tok_b, item_id)
    leak_warm = bool(b_batch and (b_batch.get("PlaybackPositionTicks") == 123456789
                                  or b_batch.get("IsFavorite") is True))
    single_clean = bool(b_single is not None and not b_single.get("IsFavorite")
                        and (b_single.get("PlaybackPositionTicks") or 0) == 0)

    # (3) cold restart -> B-FIRST batch (disconfirming permanence)
    stop_server(cfg.stop_cmd)
    start_server(cfg.start_cmd, cfg.base_url)
    tok_b2, _ = login(cfg.base_url, "r3_B", pw)
    b_cold_first, err_cold = (batch_userdata(cfg.base_url, tok_b2, item_id)
                              if tok_b2 else (None, "login failed"))
    cold_clean = bool(b_cold_first is not None and not b_cold_first.get("IsFavorite")
                      and (b_cold_first.get("PlaybackPositionTicks") or 0) == 0)

    # (4) second cold restart -> A-FIRST batch, then B batch (warm re-contamination)
    stop_server(cfg.stop_cmd)
    start_server(cfg.start_cmd, cfg.base_url)
    tok_a3, _ = login(cfg.base_url, "r3_A", pw)
    tok_b3, _ = login(cfg.base_url, "r3_B", pw)
    a_first, _ = batch_userdata(cfg.base_url, tok_a3, item_id) if tok_a3 else (None, "login failed")
    b_after_a, err_after_a = batch_userdata(cfg.base_url, tok_b3, item_id) if tok_b3 else (None, "login failed")
    recontam = bool(b_after_a and (b_after_a.get("PlaybackPositionTicks") == 123456789
                                   or b_after_a.get("IsFavorite") is True))

    # Classification
    if cold_clean and single_clean:
        cls = "DISPROVED"  # "permanently persisted leak across restarts" disproved
        summ = "cold B-first batch and GUID-scoped single read are clean; leak is warm-only"
    elif cold_clean:
        cls = "DISPROVED"
        summ = "cold B-first clean (permanence disproved); single-read path inconclusive"
    elif b_cold_first and (b_cold_first.get("PlaybackPositionTicks") == 123456789):
        cls = "CONFIRMED"
        summ = "cold B-first batch still leaks A's UserData (permanence confirmed)"
    else:
        cls = "INCONCLUSIVE"
        summ = "trigger missed or ambiguous"

    return [arm("CTRL-F03", cls, summ,
                internal_ids={"A": common, "B": common, "C": common + 1, "D": common + 2},
                a_write_status=wr,
                userdata_by_guid={"A_has_row": a_has_row, "B_has_row": b_has_row},
                warm_batch_B_leak=leak_warm, warm_batch_B=b_batch, warm_batch_err=bbatch_err,
                single_B_clean=single_clean, single_B=b_single, single_err=bsingle_err,
                cold_B_first_clean=cold_clean, cold_B_first=b_cold_first, cold_err=err_cold,
                second_cold_A_first=a_first, second_cold_B_after_A=b_after_a,
                recontamination=recontam, after_a_err=err_after_a)]


# --------------------------------------------------------------------------- #
# CTRL-F05  HLS ENOSPC recovery
# --------------------------------------------------------------------------- #
def set_transcode_tmp(config_dir, tmp_path):
    p = os.path.join(config_dir, "config", "encoding.xml")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p):
        with open(p) as f:
            txt = f.read()
        if "<TranscodingTempPath>" in txt:
            txt = re.sub(r"<TranscodingTempPath>.*?</TranscodingTempPath>",
                         f"<TranscodingTempPath>{tmp_path}</TranscodingTempPath>", txt, flags=re.S)
        else:
            txt = txt.replace("</EncodingOptions>",
                              f"<TranscodingTempPath>{tmp_path}</TranscodingTempPath></EncodingOptions>")
        with open(p, "w") as f:
            f.write(txt)
    else:
        with open(p, "w") as f:
            f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                    '<EncodingOptions xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
                    'xmlns:xsd="http://www.w3.org/2001/XMLSchema">\n'
                    f"<TranscodingTempPath>{tmp_path}</TranscodingTempPath>\n</EncodingOptions>\n")
    return p


def hls_segment_url(base_url, token, item_id, play_session, device_id):
    qs = parse.urlencode({
        "MediaSourceId": item_id, "VideoCodec": "h264", "AudioCodec": "aac",
        "VideoBitrate": 100000, "AudioBitrate": 64000, "PlaySessionId": play_session,
        "SegmentContainer": "ts", "TranscodingMaxAudioChannels": 2, "DeviceId": device_id,
    })
    st, raw, _ = api_get(base_url, f"/Videos/{item_id}/main.m3u8", token,
                         params=dict(parse.parse_qsl(qs)))
    if st != 200:
        return None, f"m3u8 status {st} body {raw[:160]!r}"
    txt = raw.decode("utf-8", "replace")
    for line in txt.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and line.endswith(".ts"):
            return line, None
    return None, f"no segment line in playlist: {txt[:300]!r}"


def transcode_files(tmp_path):
    return [os.path.join(tmp_path, f) for f in os.listdir(tmp_path) if f.endswith(".ts")]


def run_f05(cfg):
    token = _tok(cfg)
    if not token:
        return [arm("CTRL-F05", "INCONCLUSIVE", "admin login failed")]
    if not ffmpeg():
        return [arm("CTRL-F05", "INCONCLUSIVE", "ffmpeg unavailable")]
    tmp = cfg.transcode_tmp
    os.makedirs(tmp, exist_ok=True)
    stop_server(cfg.stop_cmd)
    set_transcode_tmp(cfg.config_dir, tmp)
    start_server(cfg.start_cmd, cfg.base_url)
    token = _tok(cfg)
    item_id, item_path, err = ensure_movie(cfg.base_url, token, cfg.media_dir, "r3_hls.mp4")
    if not item_id:
        return [arm("CTRL-F05", "INCONCLUSIVE", err)]

    device = "r3-hls-dev"
    ps = "r3-hls-enospc-1"
    seg, err = hls_segment_url(cfg.base_url, token, item_id, ps, device)
    if not seg:
        return [arm("CTRL-F05", "INCONCLUSIVE", f"master playlist failed: {err}")]
    seg_url = base_url_join(cfg.base_url, seg)

    # (1) fill tmpfs, fetch segment under ENOSPC
    fill = os.path.join(tmp, ".fill")
    with open(fill, "wb") as f:
        f.write(b"x" * (128 * 1024))  # assume small tmpfs (256 KiB cap)
    st1, raw1, _ = api("GET", seg_url, token=token, timeout=30)
    ts_files = transcode_files(tmp)
    stat1 = None
    if ts_files:
        s = os.stat(ts_files[0])
        stat1 = {"size": s.st_size, "inode": s.st_ino, "path": ts_files[0]}

    # (2) free space, retry same PlaySessionId
    os.path.exists(fill) and os.remove(fill)
    st2, raw2, _ = api("GET", seg_url, token=token, timeout=60)

    # (3) DELETE /Videos/ActiveEncodings then retry same session
    api_delete(cfg.base_url, "/Videos/ActiveEncodings", token,
               params={"deviceId": device, "playSessionId": ps})
    time.sleep(2)
    ts_after_delete = transcode_files(tmp)
    st3, raw3, _ = api("GET", seg_url, token=token, timeout=60)

    # (4) 65s auto-kill timer arm with a fresh session
    ps2 = "r3-hls-enospc-2"
    seg2, err2 = hls_segment_url(cfg.base_url, token, item_id, ps2, device)
    if not seg2:
        return [arm("CTRL-F05", "INCONCLUSIVE", f"second m3u8 failed: {err2}", **
                    _f05_pack(st1, raw1, st2, raw2, ts_after_delete, st3, raw3, seg_url))]
    seg_url2 = base_url_join(cfg.base_url, seg2)
    with open(fill, "wb") as f:
        f.write(b"x" * (128 * 1024))
    st4, raw4, _ = api("GET", seg_url2, token=token, timeout=30)
    os.path.exists(fill) and os.remove(fill)
    log("CTRL-F05 waiting 70s for OnTranscodeKillTimerStopped auto-clean")
    time.sleep(70)
    ts_after_65 = transcode_files(tmp)
    st5, raw5, _ = api("GET", seg_url2, token=token, timeout=60)

    # (5) non-zero truncated .ts: refill to a small cap and check ffprobe decode
    #     (leave files as written; ffprobe validates whether the .ts is decodable)
    ffprobe = shutil.which("ffprobe")
    probe = None
    for f in transcode_files(tmp):
        if ffprobe:
            r = subprocess.run([ffprobe, "-v", "error", "-i", f, "-f", "null", "-"],
                               capture_output=True, text=True, timeout=60)
            probe = {"file": os.path.basename(f), "size": os.path.getsize(f),
                     "rc": r.returncode, "stderr": r.stderr[:300]}

    res = _f05_pack(st1, raw1, st2, raw2, ts_after_delete, st3, raw3, seg_url)
    res.update({
        "arm65_segment_status": st4, "arm65_segment_len": len(raw4) if isinstance(raw4, bytes) else None,
        "arm65_files_after_wait": ts_after_65, "arm65_retry_status": st5,
        "arm65_retry_len": len(raw5) if isinstance(raw5, bytes) else None,
        "ffprobe_decode": probe,
    })
    # disproof of indefinite poisoning: if ActiveEncodings cleanup deletes the 0-byte
    # segment AND the same-session retry then returns real bytes, poisoning is recoverable.
    recovered_manual = (stat1 and stat1["size"] == 0 and not ts_after_delete
                        and st3 == 200 and isinstance(raw3, bytes) and len(raw3) > 0)
    recovered_timer = (st4 == 200 and isinstance(raw4, bytes) and len(raw4) == 0
                       and not ts_after_65 and st5 == 200 and isinstance(raw5, bytes) and len(raw5) > 0)
    if recovered_manual or recovered_timer:
        cls = "DISPROVED"
        summ = "same-session poisoning is recoverable via cleanup (indefinite poisoning disproved)"
    elif stat1 and stat1["size"] == 0 and st2 == 200 and len(raw2 or b"") == 0:
        cls = "CONFIRMED"
        summ = "0-byte 200 poisoning persists on same-session retry before cleanup"
    else:
        cls = "INCONCLUSIVE"
        summ = "ENOSPC trigger not cleanly reached"
    return [arm("CTRL-F05", cls, summ, **res)]


def _f05_pack(st1, raw1, st2, raw2, ts_after_delete, st3, raw3, seg_url):
    return {
        "segment_url": seg_url,
        "enospc_status": st1, "enospc_len": len(raw1) if isinstance(raw1, bytes) else None,
        "retry_same_session_status": st2, "retry_same_session_len": len(raw2) if isinstance(raw2, bytes) else None,
        "files_after_active_encodings_delete": ts_after_delete,
        "post_delete_retry_status": st3,
        "post_delete_retry_len": len(raw3) if isinstance(raw3, bytes) else None,
    }


def base_url_join(base_url, seg):
    if seg.startswith("http"):
        return seg
    return base_url.rstrip("/") + "/" + seg.lstrip("/")


# --------------------------------------------------------------------------- #
# CTRL-F07
# --------------------------------------------------------------------------- #
def create_playlist(base_url, token, name, user_id, ids=None):
    body = {"Name": name, "UserId": user_id, "MediaType": "Video", "IsPublic": False}
    if ids:
        body["Ids"] = ids
    st, raw, _ = api_post(base_url, "/Playlists", token, body)
    try:
        pid = json.loads(raw).get("Id") if raw else None
    except (json.JSONDecodeError, AttributeError):
        pid = None
    return pid, st


def _norm_guid(g):
    return str(g or "").replace("-", "").lower()


def run_f07(cfg):
    token = _tok(cfg)
    if not token:
        return [arm("CTRL-F07", "INCONCLUSIVE", "admin login failed")]
    admin_id = user_stored_id(cfg.config_dir, cfg.admin_user)
    pw = "R3pass!2345"

    # (1) isolated userCount==1 (500) — verify literally 1 user in DB
    uc_rows, _ = db_query(cfg.config_dir, "SELECT COUNT(*) FROM Users")
    user_count_pre = uc_rows[0][0] if uc_rows else -1
    pid, stc = create_playlist(cfg.base_url, token, "R3Private", admin_id)
    st1, raw1, _ = api_delete(cfg.base_url, f"/Users/{admin_id}", token)
    me_status, _, _ = api_get(cfg.base_url, "/Users/Me", token)
    tok2, _ = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
    pl_rows, _ = db_query(cfg.config_dir, "SELECT COUNT(*) FROM BaseItems WHERE lower(replace(Id, '-', '')) = ?", (_norm_guid(pid),))
    pl_gone_db = (pl_rows[0][0] == 0) if pl_rows else False
    one_user = arm("CTRL-F07-1", "CONFIRMED" if (user_count_pre == 1 and st1 == 500 and me_status == 401 and pl_gone_db) else "INCONCLUSIVE",
                   "userCount==1 rejected delete: 500 + token revoke + private playlist deletion",
                   user_count_pre=user_count_pre, delete_status=st1, body=raw1[:200], me_status=me_status,
                   relogin_ok=bool(tok2), playlist_gone_db=pl_gone_db)

    # (2) adminCount==1,userCount==2 (400) + shared transfer (use fresh tok2!)
    u2 = create_user(cfg.base_url, tok2, "r3_f07_u2", pw)
    priv_id, _ = create_playlist(cfg.base_url, tok2, "R3Priv2", admin_id)
    shared_id, _ = create_playlist(cfg.base_url, tok2, "R3Shared", admin_id)
    api_post(cfg.base_url, f"/Playlists/{shared_id}/Users/{u2}", tok2, {"CanEdit": True})
    st2, raw2, _ = api_delete(cfg.base_url, f"/Users/{admin_id}", tok2)
    me2, _, _ = api_get(cfg.base_url, "/Users/Me", tok2)
    tok3, _ = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
    priv_rows, _ = db_query(cfg.config_dir, "SELECT COUNT(*) FROM BaseItems WHERE lower(replace(Id, '-', '')) = ?", (_norm_guid(priv_id),))
    shared_rows, _ = db_query(cfg.config_dir, "SELECT Data FROM BaseItems WHERE lower(replace(Id, '-', '')) = ?", (_norm_guid(shared_id),))
    shared_owner = None
    if shared_rows and shared_rows[0][0]:
        try:
            sdata = json.loads(shared_rows[0][0])
            shared_owner = sdata.get("OwnerUserId") or sdata.get("ownerUserId")
        except Exception:
            shared_owner = None
    if not shared_owner and tok3:
        st_sh, raw_sh, _ = api_get(cfg.base_url, f"/Playlists/{shared_id}", tok3)
        if st_sh == 200:
            try:
                shared_owner = json.loads(raw_sh).get("OwnerUserId")
            except Exception:
                pass
    owner_transferred = (_norm_guid(shared_owner) == _norm_guid(u2)) if (shared_owner and u2) else False
    two_user = arm("CTRL-F07-2", "CONFIRMED" if (st2 == 400 and me2 == 401) else "INCONCLUSIVE",
                   "sole-admin rejected delete: 400 + token revoke + private deletion + shared ownership outcome",
                   delete_status=st2, body=raw2[:200], me_status=me2,
                   private_gone_db=(priv_rows[0][0] == 0) if priv_rows else False,
                   shared_owner_transferred_to_user2=owner_transferred,
                   shared_owner=str(shared_owner), expected_user2=str(u2))

    # (3) adminCount==2 clean control (204) (use fresh tok3!)
    admin2 = create_user(cfg.base_url, tok3, "r3_f07_admin2", pw, is_admin=True)
    st3, raw3, _ = api_delete(cfg.base_url, f"/Users/{admin2}", tok3)
    me3, _, _ = api_get(cfg.base_url, "/Users/Me", tok3)
    ctrl = arm("CTRL-F07-3", "PASS_CONTROL" if (st3 == 204 and me3 == 200) else "DISPROVED",
               "two-admin control: deleting expendable admin2 is clean 204",
               delete_status=st3, me_status=me3, body=raw3[:200])

    return [one_user, two_user, ctrl]


# --------------------------------------------------------------------------- #
# CTRL-F02
# --------------------------------------------------------------------------- #
def make_backup_zip(base_url, token, out_path):
    st, raw, _ = api_post(base_url, "/Backup/Create", token,
                          {"Database": True, "Metadata": True, "Subtitles": False, "Trickplay": False})
    if st != 200:
        return None, f"Backup/Create status {st} {raw[:200]!r}"
    bdir = os.path.join(os.path.dirname(out_path) or ".", "")
    # find newest zip next to config backup dir
    cands = sorted(glob.glob(os.path.join(os.path.dirname(out_path), "*.zip"))) if os.path.dirname(out_path) else []
    if not cands:
        return None, "no zip produced"
    return cands[-1], None


def derive_archives(src_zip, workdir):
    """Return (missing_manifest, omitted_baseitems, truncated_baseitems, valid) paths."""
    paths = {}
    with zipfile.ZipFile(src_zip) as zf:
        entries = {i.filename: zf.read(i.filename) for i in zf.infolist()}
    # missing manifest
    mm = os.path.join(workdir, "a_missing_manifest.zip")
    with zipfile.ZipFile(mm, "w") as zf:
        for name, data in entries.items():
            if name != "manifest.json":
                zf.writestr(name, data)
    paths["missing_manifest"] = mm
    # omitted BaseItems.json
    om = os.path.join(workdir, "b_omitted_baseitems.zip")
    with zipfile.ZipFile(om, "w") as zf:
        for name, data in entries.items():
            if name != "Database/BaseItems.json":
                zf.writestr(name, data)
    paths["omitted_baseitems"] = om
    # truncated BaseItems.json
    tr = os.path.join(workdir, "b_truncated_baseitems.zip")
    with zipfile.ZipFile(tr, "w") as zf:
        for name, data in entries.items():
            if name == "Database/BaseItems.json":
                data = data[: max(1, len(data) // 2)]
            zf.writestr(name, data)
    paths["truncated_baseitems"] = tr
    valid = os.path.join(workdir, "c_valid.zip")
    shutil.copy2(src_zip, valid)
    paths["valid"] = valid
    return paths


def _db_counts(config_dir):
    rows, _ = db_query(config_dir, "SELECT (SELECT COUNT(*) FROM Users), (SELECT COUNT(*) FROM BaseItems)")
    if rows:
        return {"users": rows[0][0], "baseitems": rows[0][1]}
    return {}


def _system_xml_hash(config_dir):
    p = os.path.join(config_dir, "config", "system.xml")
    if not os.path.exists(p):
        return None
    import hashlib
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def run_f02(cfg):
    token = _tok(cfg)
    if not token:
        return [arm("CTRL-F02", "INCONCLUSIVE", "admin login failed")]
    workdir = tempfile.mkdtemp(prefix="r3f02_", dir=os.path.join(cfg.config_dir, "data", "backups"))
    src_zip, err = make_backup_zip(cfg.base_url, token,
                                   os.path.join(cfg.config_dir, "data", "backups", "r3f02.zip"))
    if not src_zip:
        return [arm("CTRL-F02", "INCONCLUSIVE", f"valid backup creation failed: {err}")]
    archives = derive_archives(src_zip, workdir)
    # Translate host config_dir path to container /config path for --restore-archive
    def _cpath(p):
        rel = os.path.relpath(p, cfg.config_dir)
        return "/config/" + rel.replace(os.sep, "/")
    arms = []
    pre_counts = _db_counts(cfg.config_dir)
    pre_hash = _system_xml_hash(cfg.config_dir)

    for key in ("missing_manifest", "omitted_baseitems", "truncated_baseitems"):
        stop_server(cfg.stop_cmd)
        alive = start_server(cfg.start_cmd, cfg.base_url, extra=f" --restore-archive {_cpath(archives[key])}", timeout=45)
        time.sleep(1)
        counts = _db_counts(cfg.config_dir)
        hsh = _system_xml_hash(cfg.config_dir)
        wiped = (counts.get("users", -1) == 0 and counts.get("baseitems", -1) == 0)
        if key == "missing_manifest":
            untouched = (counts == pre_counts and hsh == pre_hash)
            cls = "PASS_CONTROL" if untouched else "CONFIRMED"
            summ = ("missing manifest: config+DB untouched (negative control)"
                    if untouched else "missing manifest: state was modified")
            arms.append(arm("CTRL-F02-a", cls, summ, untouched=untouched,
                            pre=pre_counts, post=counts, alive=alive))
        elif key == "omitted_baseitems":
            cls = "CONFIRMED" if wiped else "INCONCLUSIVE"
            summ = ("omitted Database/BaseItems.json: silent DB wipe to zero users/items"
                    if wiped else "omitted BaseItems.json outcome ambiguous")
            arms.append(arm("CTRL-F02-b-omitted", cls, summ, pre=pre_counts, post=counts,
                            wiped=wiped, alive=alive))
        else:
            cls = "CONFIRMED" if (wiped and not alive) else "INCONCLUSIVE"
            summ = ("truncated Database/BaseItems.json: purge-then-crash wipe (FAULT-02 violation 2)"
                    if (wiped and not alive) else "truncated BaseItems.json outcome ambiguous")
            arms.append(arm("CTRL-F02-b-truncated", cls, summ, pre=pre_counts, post=counts,
                            wiped=wiped, alive=alive))
        stop_server(cfg.stop_cmd)

    # (c) subsequent valid restore on the wiped DB -> disprove permanence
    stop_server(cfg.stop_cmd)
    alive = start_server(cfg.start_cmd, cfg.base_url, extra=f" --restore-archive {_cpath(archives['valid'])}", timeout=90)
    time.sleep(2)
    tok2, _ = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
    counts_after = _db_counts(cfg.config_dir)
    restored = bool(alive and tok2 and counts_after.get("users", 0) > 0 and counts_after.get("baseitems", 0) > 0)
    arms.append(arm("CTRL-F02-c", "DISPROVED" if restored else "INCONCLUSIVE",
                    "subsequent valid archive restore recovers users/items (permanent wipe disproved)"
                    if restored else "valid restore did not recover state",
                    alive=alive, login_ok=bool(tok2), post=counts_after))
    return arms


# --------------------------------------------------------------------------- #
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
    ap.add_argument("--transcode-tmp", default="/cache/transcodes")
    cfg = ap.parse_args()
    cfg.base_url = cfg.base_url.rstrip("/")
    os.makedirs(cfg.media_dir, exist_ok=True)

    if not wait_ready(cfg.base_url, timeout=60):
        start_server(cfg.start_cmd, cfg.base_url)

    results = []
    results += run_f07(cfg)
    results += run_f03(cfg)
    results += run_f05(cfg)
    results += run_f02(cfg)

    out = {"harness": "slot3_r2_disconfirming_controls", "results": results}
    with open(cfg.out_json, "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
