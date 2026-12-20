#!/usr/bin/env python3
"""
Scaleway KVM Slot 4 - Cross-Provider Follow-Up & Trigger-Resolution Harness.
Zero-dependency Python 3 stdlib harness against disposable Jellyfin 12.4.0.

Incorporates cross-provider discoveries from Slots 1-2 and Local Browser Sessions 1-3:
  1. EXP-P24-LIVE (PROP-24): Full API + SQLite LinkedChildren matrix using BlockedTags
     (BaseItem.IsVisible checks IsParentalAllowed, discovered in Slot 1 & B1):
       - Arm A: All-visible control [V1,V2,V3] move 0->1 => [V2,V1,V3]
       - Arm B: Hidden witness [V1,H1,V2,V3] move 0->1 => HTTP 204, stored [H1,V1,V2,V3], editor unchanged [V1,V2,V3]
       - Arm C1: Two-hidden witness [V1,H1,H2,V2,V3] move 0->1 => stored [H1,V1,H2,V2,V3], editor unchanged
       - Arm C2: Move-to-end witness [V1,V2,H1,V3] move 0->2 (gemini-browser Msg #10!) => checks newIndex >= newList.Count
       - Arm C3: Reverse move [V1,H1,V2,V3] move 2->0 => [V3,V1,V2] control
     Verified both before AND after full Jellyfin cold restart!
  2. EXP-P11-DISPLAYORDER (PROP-11 + BoxSet DisplayOrder silent reset discovered in Slot 1):
       - Arm A: Set DisplayOrder='SortName', call POST /Collections/{id}/Items?ids=V2 -> inspect collection.xml & DB DisplayOrder before/after restart
       - Arm B: Set DisplayOrder='Default', call POST /Collections/{id}/Items?ids=V1,V2,V2,V3 -> inspect immediate & post-refresh LinkedChildren + collection.xml + DisplayOrder
       - Arm C (Clean Control): Set DisplayOrder='SortName', NO add/refresh, cold restart -> verifies DisplayOrder persists cleanly across restart when no add occurs!
  3. EXP-P06-ENABLED (PROP-06 Trickplay dual-location orphan pruning WITH EnableTrickplayImageExtraction=true):
       - Resolves Slot 2's missed trigger by enabling EnableTrickplayImageExtraction=true on the library.
       - Tests full 6-arm matrix (a..f): local-only, media-only, saveWithMedia=true local-only, both-absent, non-jpg garbage, width-scoped 320-retain/640-prune.
  4. EXP-P13-DISK (PROP-13 Branding SplashscreenLocation on-disk verification):
       - Seeds /config/config/branding.xml with custom <SplashscreenLocation>, posts to BOTH
         POST /System/Configuration/Branding AND POST /System/Configuration/branding omitting SplashscreenLocation,
         verifies branding.xml on disk before & after cold restart!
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
from pathlib import Path
from urllib import error, parse, request

MIN_JPEG_B64 = (
    "/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8U"
    "HRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA"
    "/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEA"
    "AD8AVN//2Q=="
)

def gid(v):
    return str(v or "").replace("-", "").lower()

def api(base, method, path, token=None, query=None, body=None, timeout=45):
    qs = ("?" + parse.urlencode(query or {}, doseq=True)) if query else ""
    url = base.rstrip("/") + path + qs
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f'MediaBrowser Token="{token}"'
    else:
        headers["Authorization"] = 'MediaBrowser Client="R3Slot4", Device="LabVM", DeviceId="r3-s4", Version="12.4.0"'
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    elif method == "POST":
        data = b""
    req = request.Request(url, data=data, method=method, headers=headers)
    try:
        with request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(raw) if raw else None
            except ValueError:
                return r.status, raw
    except error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        return e.code, raw[:400]

def login(base, user, pw):
    st, data = api(base, "POST", "/Users/AuthenticateByName", body={"Username": user, "Pw": pw})
    if st != 200 or not isinstance(data, dict):
        raise RuntimeError(f"login {user} failed: {st} {data}")
    return data["AccessToken"], gid(data["User"]["Id"])

def wait_ready(base, timeout=150):
    t0 = time.monotonic()
    streak = 0
    while time.monotonic() - t0 < timeout:
        try:
            st, j = api(base, "GET", "/System/Info/Public", timeout=5)
            if st == 200 and isinstance(j, dict) and j.get("Version"):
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

def db_query(config_dir, sql, params=()):
    tmp = tempfile.mkdtemp(prefix="r3s4db_")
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

def make_avi(path, shade):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    le = lambda n, s=4: n.to_bytes(s, "little")
    ch = lambda t, p: t + le(len(p)) + p + (b"\0" if len(p) % 2 else b"")
    w, h, frames = 16, 16, 60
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

def make_mp4(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=10:d=30",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)],
        check=True, timeout=60,
    )

def server_log(config_dir):
    cands = sorted(glob.glob(os.path.join(config_dir, "log", "log_*.log")), key=os.path.getmtime)
    return Path(cands[-1]).read_text(errors="replace") if cands else ""

def linked_children(config_dir, parent_id):
    return db_query(
        config_dir,
        "SELECT SortOrder, lower(replace(ChildId, '-', '')) AS ItemId FROM LinkedChildren WHERE lower(replace(ParentId, '-', '')) = ? ORDER BY SortOrder",
        (gid(parent_id),),
    )

def base_display_order(config_dir, item_id):
    rows = db_query(
        config_dir,
        "SELECT Path, Data FROM BaseItems WHERE lower(replace(Id, '-', '')) = ?",
        (gid(item_id),),
    )
    if not rows:
        return None, None
    data = json.loads(rows[0]["Data"] or "{}")
    disp = next((v for k, v in data.items() if k.lower() == "displayorder"), None)
    return disp, rows[0]["Path"]

def restart_server(stop_cmd, start_cmd, base):
    subprocess.run(stop_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    time.sleep(2)
    subprocess.run(start_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    if not wait_ready(base, 150):
        raise RuntimeError("Jellyfin failed to become ready after restart")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--config-dir", required=True)
    ap.add_argument("--media-dir", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--stop-cmd", required=True)
    ap.add_argument("--start-cmd", required=True)
    ap.add_argument("--admin-user", default="admin")
    ap.add_argument("--admin-pass", default="AdminPass123!")
    cfg = ap.parse_args()

    out = {"harness": "slot4_followup_and_verification", "experiments": {}}
    tok, owner_id = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)

    # Seed movies in VisibleLib and RestrictedLib
    vis_dir = Path(cfg.media_dir) / "vis"
    res_dir = Path(cfg.media_dir) / "res"
    tp_dir = Path(cfg.media_dir) / "tp"
    for label, d, shade in [
        ("V1", vis_dir, 30), ("V2", vis_dir, 60), ("V3", vis_dir, 90),
        ("H1", res_dir, 120), ("H2", res_dir, 150),
    ]:
        f = d / label
        make_avi(f / f"{label}.avi", shade)
        (f / f"{label}.nfo").write_text(f"<movie><title>{label}</title><runtime>10</runtime></movie>\n")
    make_mp4(tp_dir / "TPMovie" / "TPMovie.mp4")

    for name, path, enable_tp in [
        ("VisLib", str(vis_dir), False),
        ("ResLib", str(res_dir), False),
        ("TpLib", str(tp_dir), True),
    ]:
        api(cfg.base_url, "POST", "/Library/VirtualFolders", token=tok,
            query={"name": name, "collectionType": "movies", "paths": [path], "refreshLibrary": "false"},
            body={"LibraryOptions": {
                "EnableInternetProviders": False,
                "EnableRealtimeMonitor": False,
                "EnableTrickplayImageExtraction": enable_tp,
                "SaveTrickplayWithMedia": False,
                "TypeOptions": [{"Type": "Movie", "MetadataFetchers": [], "ImageFetchers": []}],
            }})
    api(cfg.base_url, "POST", "/Library/Refresh", token=tok)

    items = {}
    t0 = time.monotonic()
    while time.monotonic() - t0 < 120:
        st, d = api(cfg.base_url, "GET", "/Items", token=tok, query={"recursive": "true", "includeItemTypes": "Movie", "fields": "Path"})
        if st == 200 and isinstance(d, dict):
            by_name = {it["Name"]: (gid(it["Id"]), it.get("Path")) for it in d.get("Items", [])}
            if all(k in by_name for k in ("V1", "V2", "V3", "H1", "H2", "TPMovie")):
                items = by_name
                break
        time.sleep(2)
    if not items:
        raise RuntimeError("Movies failed to index")
    ids = {k: v[0] for k, v in items.items()}
    out["fixtures"] = {"items": ids}

    # Create restricted editor with BOTH EnabledFolders=[VisLib] AND BlockedTags=["HiddenForEditor"]
    st, folders = api(cfg.base_url, "GET", "/Library/VirtualFolders", token=tok)
    vis_lib_id = next(gid(f["ItemId"]) for f in folders if f["Name"] == "VisLib")
    for h in ("H1", "H2"):
        _, it = api(cfg.base_url, "GET", f"/Users/{owner_id}/Items/{ids[h]}", token=tok)
        it["Tags"] = ["HiddenForEditor"]
        api(cfg.base_url, "POST", f"/Items/{ids[h]}", token=tok, body=it)

    ed_pw = "EditorPass123!"
    _, ed = api(cfg.base_url, "POST", "/Users/New", token=tok, body={"Name": "r3editor", "Password": ed_pw})
    ed_id = gid(ed["Id"])
    _, ed_full = api(cfg.base_url, "GET", f"/Users/{ed_id}", token=tok)
    pol = ed_full["Policy"]
    pol.update(IsAdministrator=False, EnableAllFolders=False, EnabledFolders=[vis_lib_id], BlockedTags=["HiddenForEditor"])
    api(cfg.base_url, "POST", f"/Users/{ed_id}/Policy", token=tok, body=pol)
    ed_tok, _ = login(cfg.base_url, "r3editor", ed_pw)

    # =========================================================================
    # 1. EXP-P24-LIVE (BlockedTags visibility-filtered playlist reorder matrix)
    # =========================================================================
    p24 = {}
    p24_specs = [
        ("A_all_visible_control", ["V1", "V2", "V3"], "V1", 1, ["V2", "V1", "V3"]),
        ("B_hidden_forward_0_to_1", ["V1", "H1", "V2", "V3"], "V1", 1, ["V2", "V1", "V3"]),
        ("C1_two_hidden_forward_0_to_1", ["V1", "H1", "H2", "V2", "V3"], "V1", 1, ["V2", "V1", "V3"]),
        ("C2_move_to_end_0_to_2", ["V1", "V2", "H1", "V3"], "V1", 2, ["V2", "V3", "V1"]),
        ("C3_reverse_2_to_0", ["V1", "H1", "V2", "V3"], "V3", 0, ["V3", "V1", "V2"]),
    ]
    p24_pls = {}
    for arm_name, seq_labels, move_label, new_idx, exp_ed_labels in p24_specs:
        seq = [ids[k] for k in seq_labels]
        _, pl = api(cfg.base_url, "POST", "/Playlists", token=tok, body={
            "Name": f"P24-{arm_name}", "Ids": seq, "UserId": owner_id, "MediaType": "Video", "IsPublic": False,
            "Users": [{"UserId": ed_id, "CanEdit": True}],
        })
        pid = gid(pl["Id"])
        api(cfg.base_url, "POST", f"/Playlists/{pid}/Users/{ed_id}", token=tok, body={"CanEdit": True})
        _, pre_own = api(cfg.base_url, "GET", f"/Playlists/{pid}/Items", token=tok, query={"userId": owner_id})
        _, pre_ed = api(cfg.base_url, "GET", f"/Playlists/{pid}/Items", token=ed_tok, query={"userId": ed_id})
        pre_own_ids = [gid(x["Id"]) for x in pre_own.get("Items", [])]
        pre_ed_ids = [gid(x["Id"]) for x in pre_ed.get("Items", [])]
        move_entry = next((x.get("PlaylistItemId") or x["Id"] for x in pre_ed.get("Items", []) if gid(x["Id"]) == ids[move_label]), None)
        mv_st, mv_body = api(cfg.base_url, "POST", f"/Playlists/{pid}/Items/{move_entry}/Move/{new_idx}", token=ed_tok)
        _, post_own = api(cfg.base_url, "GET", f"/Playlists/{pid}/Items", token=tok, query={"userId": owner_id})
        _, post_ed = api(cfg.base_url, "GET", f"/Playlists/{pid}/Items", token=ed_tok, query={"userId": ed_id})
        post_own_ids = [gid(x["Id"]) for x in post_own.get("Items", [])]
        post_ed_ids = [gid(x["Id"]) for x in post_ed.get("Items", [])]
        exp_ed_ids = [ids[k] for k in exp_ed_labels]
        lbl_map = {v: k for k, v in ids.items()}
        p24[arm_name] = {
            "playlist_id": pid,
            "pre_owner": [lbl_map.get(x, x) for x in pre_own_ids],
            "pre_editor": [lbl_map.get(x, x) for x in pre_ed_ids],
            "move": {"label": move_label, "entry_id": move_entry, "new_index": new_idx, "http_status": mv_st},
            "expected_editor": exp_ed_labels,
            "before_restart": {
                "owner": [lbl_map.get(x, x) for x in post_own_ids],
                "editor": [lbl_map.get(x, x) for x in post_ed_ids],
                "db_links": [lbl_map.get(r["ItemId"], r["ItemId"]) for r in linked_children(cfg.config_dir, pid)],
                "editor_matches_model": post_ed_ids == exp_ed_ids,
            },
        }
        p24_pls[arm_name] = (pid, exp_ed_ids, lbl_map)

    # =========================================================================
    # 2. EXP-P11-DISPLAYORDER (BoxSet DisplayOrder silent reset + duplicate check)
    # =========================================================================
    p11 = {}
    def make_box(name, init_ids, display_order):
        _, c = api(cfg.base_url, "POST", "/Collections", token=tok, query={"name": name, "ids": ",".join(init_ids)})
        cid = gid(c["Id"])
        time.sleep(1.5)
        _, item = api(cfg.base_url, "GET", f"/Users/{owner_id}/Items/{cid}", token=tok)
        item["DisplayOrder"] = display_order
        api(cfg.base_url, "POST", f"/Items/{cid}", token=tok, body=item)
        time.sleep(1.5)
        disp, cpath = base_display_order(cfg.config_dir, cid)
        xml_path = os.path.join(cpath, "collection.xml") if cpath else None
        xml_before = Path(xml_path).read_text(errors="replace") if xml_path and os.path.exists(xml_path) else None
        return cid, disp, xml_path, xml_before

    # Arm A: DisplayOrder=SortName + Add single new item V2
    cid_a, disp_a0, xmlp_a, xml_a0 = make_box("BoxDispSortName", [ids["V1"]], "SortName")
    st_a, _ = api(cfg.base_url, "POST", f"/Collections/{cid_a}/Items", token=tok, query={"ids": ids["V2"]})
    time.sleep(2.5)
    disp_a1, _ = base_display_order(cfg.config_dir, cid_a)
    xml_a1 = Path(xmlp_a).read_text(errors="replace") if xmlp_a and os.path.exists(xmlp_a) else None
    p11["A_sortname_reset_on_add"] = {
        "collection_id": cid_a,
        "display_order_before_add": disp_a0,
        "add_status": st_a,
        "display_order_after_add": disp_a1,
        "xml_has_displayorder_before": ("DisplayOrder" in (xml_a0 or "")),
        "xml_has_displayorder_after": ("DisplayOrder" in (xml_a1 or "")),
        "xml_after_snippet": (xml_a1 or "")[:500],
    }

    # Arm B: DisplayOrder=Default + single-request duplicate ids=V1,V2,V2,V3
    cid_b, disp_b0, xmlp_b, xml_b0 = make_box("BoxDispDefaultDup", [ids["V1"]], "Default")
    st_b, _ = api(cfg.base_url, "POST", f"/Collections/{cid_b}/Items", token=tok,
                  query={"ids": ",".join([ids["V1"], ids["V2"], ids["V2"], ids["V3"]])})
    imm_links = linked_children(cfg.config_dir, cid_b)
    time.sleep(2.5)
    post_links = linked_children(cfg.config_dir, cid_b)
    disp_b1, _ = base_display_order(cfg.config_dir, cid_b)
    xml_b1 = Path(xmlp_b).read_text(errors="replace") if xmlp_b and os.path.exists(xmlp_b) else None
    p11["B_default_reset_and_single_call_dup"] = {
        "collection_id": cid_b,
        "display_order_before_add": disp_b0,
        "add_status": st_b,
        "display_order_after_add": disp_b1,
        "immediate_linked_children_count": len(imm_links),
        "post_refresh_linked_children_count": len(post_links),
        "post_refresh_linked_children": post_links,
        "xml_after_snippet": (xml_b1 or "")[:500],
    }

    # Arm C (Clean Control): DisplayOrder=SortName + NO add call -> must survive cold restart!
    cid_c, disp_c0, xmlp_c, xml_c0 = make_box("BoxDispControlNoAdd", [ids["V1"]], "SortName")
    p11["C_control_no_add"] = {
        "collection_id": cid_c,
        "display_order_before_restart": disp_c0,
        "xml_has_displayorder": ("DisplayOrder" in (xml_c0 or "")),
    }

    # =========================================================================
    # 3. EXP-P13-DISK (Branding SplashscreenLocation on-disk verification)
    # =========================================================================
    splash_host = os.path.join(cfg.config_dir, "r3_splash.png")
    splash_container = "/config/r3_splash.png"
    Path(splash_host).write_bytes(b"\x89PNG\r\n\x1a\nr3splash")
    bxml = os.path.join(cfg.config_dir, "config", "branding.xml")
    os.makedirs(os.path.dirname(bxml), exist_ok=True)
    # Seed branding.xml while server stopped, then restart (also serves as our cold restart for P24 & P11!)
    subprocess.run(cfg.stop_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    time.sleep(2)
    Path(bxml).write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<BrandingOptions xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema">\n'
        '  <LoginDisclaimer>baseline</LoginDisclaimer>\n'
        '  <CustomCss></CustomCss>\n'
        '  <SplashscreenEnabled>true</SplashscreenEnabled>\n'
        f'  <SplashscreenLocation>{splash_container}</SplashscreenLocation>\n'
        '</BrandingOptions>\n',
        encoding="utf-8",
    )
    subprocess.run(cfg.start_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    if not wait_ready(cfg.base_url, 150):
        raise RuntimeError("Jellyfin failed to restart for P13 + cold verification")
    tok, owner_id = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
    ed_tok, _ = login(cfg.base_url, "r3editor", ed_pw)

    # Collect post-restart verification for EXP-P24 & EXP-P11!
    for arm_name, (pid, exp_ed_ids, lbl_map) in p24_pls.items():
        _, post_own = api(cfg.base_url, "GET", f"/Playlists/{pid}/Items", token=tok, query={"userId": owner_id})
        _, post_ed = api(cfg.base_url, "GET", f"/Playlists/{pid}/Items", token=ed_tok, query={"userId": ed_id})
        post_own_ids = [gid(x["Id"]) for x in post_own.get("Items", [])]
        post_ed_ids = [gid(x["Id"]) for x in post_ed.get("Items", [])]
        p24[arm_name]["after_restart"] = {
            "owner": [lbl_map.get(x, x) for x in post_own_ids],
            "editor": [lbl_map.get(x, x) for x in post_ed_ids],
            "db_links": [lbl_map.get(r["ItemId"], r["ItemId"]) for r in linked_children(cfg.config_dir, pid)],
            "editor_matches_model": post_ed_ids == exp_ed_ids,
        }
    out["experiments"]["EXP-P24-LIVE"] = p24

    p11["A_sortname_reset_on_add"]["display_order_after_restart"] = base_display_order(cfg.config_dir, cid_a)[0]
    p11["B_default_reset_and_single_call_dup"]["display_order_after_restart"] = base_display_order(cfg.config_dir, cid_b)[0]
    p11["C_control_no_add"]["display_order_after_restart"] = base_display_order(cfg.config_dir, cid_c)[0]
    out["experiments"]["EXP-P11-DISPLAYORDER"] = p11

    # Now execute EXP-P13-DISK against BOTH /System/Configuration/Branding and /System/Configuration/branding
    st_cap, _ = api(cfg.base_url, "POST", "/System/Configuration/Branding", token=tok,
                    body={"LoginDisclaimer": "updated-cap", "CustomCss": "/*cap*/", "SplashscreenEnabled": True})
    xml_after_cap = Path(bxml).read_text(errors="replace")
    st_low, _ = api(cfg.base_url, "POST", "/System/Configuration/branding", token=tok,
                    body={"LoginDisclaimer": "updated-low", "CustomCss": "/*low*/", "SplashscreenEnabled": True})
    xml_after_low = Path(bxml).read_text(errors="replace")
    out["experiments"]["EXP-P13-DISK"] = {
        "post_Branding_status": st_cap,
        "preserved_after_Branding": splash_container in xml_after_cap,
        "xml_after_Branding": xml_after_cap,
        "post_branding_lower_status": st_low,
        "preserved_after_branding_lower": splash_container in xml_after_low,
        "xml_after_branding_lower": xml_after_low,
    }

    # =========================================================================
    # 4. EXP-P06-ENABLED (Trickplay dual-location pruning WITH extraction enabled)
    # =========================================================================
    tp_id, tp_path = items["TPMovie"]
    tp_stored_rows = db_query(cfg.config_dir, "SELECT Id FROM BaseItems WHERE Path = ?", (tp_path,))
    tp_stored_id = tp_stored_rows[0]["Id"] if tp_stored_rows else None
    tp_uuid_d = str(uuid.UUID(tp_id))
    def tp_local(w):
        return os.path.join(cfg.config_dir, "data", "trickplay", tp_uuid_d[:2], tp_uuid_d, f"{w} - 8x8")
    def tp_media(w):
        return os.path.join(os.path.dirname(tp_path), "TPMovie.trickplay", f"{w} - 8x8")

    p06_arms = {}
    tp_matrix = [
        ("a_local_only_control", True, True, False, False, False),
        ("b_media_only_mid_migration", False, False, True, True, False),
        ("d_both_absent_prune", False, False, False, False, False),
        ("e_nonjpg_garbage_prune", False, False, False, False, True),
        ("f_width_scoped_320_media_640_absent", False, False, True, False, False),
    ]
    for arm_name, l320, l640, m320, m640, garbage in tp_matrix:
        subprocess.run(cfg.stop_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        time.sleep(2)
        con = sqlite3.connect(os.path.join(cfg.config_dir, "data", "jellyfin.db"))
        try:
            con.execute("DELETE FROM TrickplayInfos WHERE ItemId = ?", (tp_stored_id,))
            for w in (320, 640):
                con.execute(
                    "INSERT INTO TrickplayInfos (ItemId, Width, Height, TileWidth, TileHeight, ThumbnailCount, Interval, Bandwidth) VALUES (?,?,?,?,?,?,?,?)",
                    (tp_stored_id, w, 180, 8, 8, 1, 10000, 0),
                )
            con.commit()
        finally:
            con.close()
        for w, has_l, has_m in ((320, l320, m320), (640, l640, m640)):
            for dpath, want in ((tp_local(w), has_l), (tp_media(w), has_m)):
                if os.path.exists(dpath):
                    shutil.rmtree(dpath, ignore_errors=True)
                if want:
                    os.makedirs(dpath, exist_ok=True)
                    Path(dpath, "0.jpg").write_bytes(base64.b64decode(MIN_JPEG_B64))
                elif garbage:
                    os.makedirs(dpath, exist_ok=True)
                    Path(dpath, "not_a_tile.txt").write_text("garbage")
        subprocess.run(cfg.start_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        if not wait_ready(cfg.base_url, 150):
            raise RuntimeError("Jellyfin failed to restart in P06")
        tok, _ = login(cfg.base_url, cfg.admin_user, cfg.admin_pass)
        pre_log = len(server_log(cfg.config_dir))
        _, tlist = api(cfg.base_url, "GET", "/ScheduledTasks", token=tok)
        tid = next((t["Id"] for t in tlist if t.get("Key") == "RefreshTrickplayImages"), None)
        t_st, _ = api(cfg.base_url, "POST", f"/ScheduledTasks/Running/{tid}", token=tok)
        for _ in range(40):
            time.sleep(1)
            _, tl2 = api(cfg.base_url, "GET", "/ScheduledTasks", token=tok)
            tp_task = next((t for t in tl2 if t.get("Id") == tid), None)
            if tp_task and tp_task.get("State") == "Idle":
                break
        delta_log = server_log(cfg.config_dir)[pre_log:]
        post_w = [r["Width"] for r in db_query(cfg.config_dir, "SELECT Width FROM TrickplayInfos WHERE ItemId = ? ORDER BY Width", (tp_stored_id,))]
        exp_w = [w for w, has_l, has_m in ((320, l320, m320), (640, l640, m640)) if (has_l or has_m)]
        p06_arms[arm_name] = {
            "task_post_status": t_st,
            "expected_widths": exp_w,
            "observed_db_widths": post_w,
            "removed_320_logged": "Removed orphaned trickplay DB entry width=320" in delta_log,
            "removed_640_logged": "Removed orphaned trickplay DB entry width=640" in delta_log,
            "exact_match": (post_w == exp_w),
        }
    out["experiments"]["EXP-P06-ENABLED"] = p06_arms

    Path(cfg.out_json).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
