#!/usr/bin/env python3
"""Local Browser Session 3: Verify PROP-07 Continue Watching stale-tile bug on real Jellyfin 12.4.0 Home Screen (#/home) with Bombadil 0.9.0 + Xvfb/FFmpeg."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

# Reuse clean JellyfinAPI, SimpleCDPClient, and helpers from run_local_browser_session.py
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_local_browser_session as rlbs  # noqa: E402


def make_10min_avi(path: Path, shade: int) -> None:
    """Create a tiny valid 10-minute 16x16 1fps AVI (same pure-Python generator as Slot 1)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    le = lambda n, s=4: n.to_bytes(s, "little")
    ch = lambda t, p: t + le(len(p)) + p + (b"\0" if len(p) % 2 else b"")
    w, h, frames = 16, 16, 600
    px = bytes((shade, 90, 180)) * (w * h)
    sz = len(px)
    avih = b"".join(le(n) for n in (1_000_000, sz, 0, 0x10, frames, 0, 1, sz, w, h, 0, 0, 0, 0))
    strh = b"vidsDIB " + le(0) + le(0, 2) * 2 + b"".join(le(n) for n in (0, 1, 1, 0, frames, sz, 0xFFFFFFFF, 0)) + b"".join(le(n, 2) for n in (0, 0, w, h))
    strf = le(40) + le(w) + le(h) + le(1, 2) + le(24, 2) + le(0) + le(sz) + le(0) * 4
    hdrl = ch(b"LIST", b"hdrl" + ch(b"avih", avih) + ch(b"LIST", b"strl" + ch(b"strh", strh) + ch(b"strf", strf)))
    frame = ch(b"00db", px)
    movi = ch(b"LIST", b"movi" + frame * frames)
    idx = b"".join(b"00db" + le(0x10) + le(4 + i * len(frame)) + le(sz) for i in range(frames))
    path.write_bytes(ch(b"RIFF", b"AVI " + hdrl + movi + ch(b"idx1", idx)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18096)
    ap.add_argument("--display", default=":99")
    ap.add_argument("--time-limit", default="25s")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--record-video", action="store_true")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    profile_dir = out_dir / "chrome-profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    trace_path = out_dir / "trace.bin"
    video_path = out_dir / "session.mp4" if args.record_video else None

    tmp_root = Path(tempfile.mkdtemp(prefix="jf-r3-prop07-"))
    cfg_dir, cache_dir, media_dir = tmp_root / "config", tmp_root / "cache", tmp_root / "media"
    for d in (cfg_dir, cache_dir, media_dir):
        d.mkdir(parents=True, exist_ok=True)

    cname = f"jf-r3-prop07-{uuid.uuid4().hex[:8]}"
    base_url = f"http://127.0.0.1:{args.port}"
    xvfb_proc = chrome_proc = ffmpeg_proc = None

    try:
        subprocess.run(
            [
                "docker", "run", "-d", "--rm", "--name", cname,
                "-p", f"127.0.0.1:{args.port}:8096",
                "-v", f"{cfg_dir}:/config",
                "-v", f"{cache_dir}:/cache",
                "-v", f"{media_dir}:/media",
                rlbs.JELLYFIN_IMAGE,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        admin_pw = f"SqAdm-{uuid.uuid4().hex[:10]}!"
        api = rlbs.JellyfinAPI(base_url)
        pub = api.wait_ready()
        if not pub.get("StartupWizardCompleted", False):
            api.complete_wizard("admin", admin_pw)
        auth = api.authenticate("admin", admin_pw)
        admin_id = auth["User"]["Id"]
        server_id = auth["ServerId"]

        # Seed 3 movies in separate folders with .nfo files so names are deterministic
        for title, shade in (("Solaris_4K", 40), ("Solaris_1080p", 90), ("ControlMovie_Single", 150)):
            folder = media_dir / "movies" / title
            make_10min_avi(folder / f"{title}.avi", shade)
            (folder / f"{title}.nfo").write_text(
                f"<movie><title>{title}</title><runtime>10</runtime></movie>\n", encoding="utf-8"
            )

        api.add_movie_library("Movies", "/media/movies")
        movies = api.wait_for_movies(["Solaris_4K", "Solaris_1080p", "ControlMovie_Single"])
        id_4k, id_1080, id_ctrl = movies["Solaris_4K"], movies["Solaris_1080p"], movies["ControlMovie_Single"]

        # Merge Solaris_4K and Solaris_1080p into a multi-version movie
        api.request("POST", "/Videos/MergeVersions", query={"ids": f"{id_4k},{id_1080}"})
        time.sleep(1.0)
        # Detect which became primary (the one returned in GET /Items?Recursive=true&IncludeItemTypes=Movie)
        _, mlist = api.request("GET", "/Items", query={"Recursive": "true", "IncludeItemTypes": "Movie"})
        vis_ids = {it["Id"]: it["Name"] for it in mlist.get("Items", [])}
        if id_4k in vis_ids:
            primary_id, alt_id, primary_title = id_4k, id_1080, vis_ids[id_4k]
        else:
            primary_id, alt_id, primary_title = id_1080, id_4k, vis_ids.get(id_1080, "Solaris_1080p")

        t1 = "2026-12-20T19:00:00.0000000Z"
        t2 = "2026-12-20T19:15:00.0000000Z"
        # Step 1: Set BOTH primary and single-version control to partial progress (2 min of 10 min)
        for mid in (primary_id, id_ctrl):
            api.request("POST", f"/UserItems/{mid}/UserData", {
                "PlaybackPositionTicks": 1_200_000_000,
                "Played": False,
                "PlayCount": 1,
                "LastPlayedDate": t1,
            })
        _, resume_before = api.request("GET", f"/Users/{admin_id}/Items/Resume")
        resume_before_ids = [x["Id"] for x in resume_before.get("Items", [])]

        # Step 2: Mark alternate version Q AND single-version control as COMPLETELY WATCHED at t2 > t1
        for mid in (alt_id, id_ctrl):
            api.request("POST", f"/UserItems/{mid}/UserData", {
                "PlaybackPositionTicks": 0,
                "Played": True,
                "PlayCount": 1,
                "LastPlayedDate": t2,
            })
        _, resume_after = api.request("GET", f"/Users/{admin_id}/Items/Resume")
        resume_after_ids = [x["Id"] for x in resume_after.get("Items", [])]
        _, primary_ud = api.request("GET", f"/UserItems/{primary_id}/UserData")

        # Launch Xvfb + Chrome (no password popup)
        chrome_env = os.environ.copy()
        xvfb_proc = subprocess.Popen(
            ["Xvfb", args.display, "-screen", "0", "1280x720x24", "-ac", "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        time.sleep(1.0)
        chrome_env["DISPLAY"] = args.display

        default_dir = profile_dir / "Default"
        default_dir.mkdir(parents=True, exist_ok=True)
        (default_dir / "Preferences").write_text(
            json.dumps({"credentials_enable_service": False, "profile": {"password_manager_enabled": False}}),
            encoding="utf-8",
        )
        chrome_proc = subprocess.Popen(
            [
                str(rlbs.CHROME_BIN),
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
                "about:blank",
            ],
            env=chrome_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cdp_port = rlbs.wait_for_cdp_port(profile_dir, chrome_proc)

        fixture = {
            "server_id": server_id,
            "server_name": pub.get("ServerName", "Jellyfin"),
            "browser_user": "admin",
            "browser_user_id": admin_id,
            "browser_token": auth["AccessToken"],
            "browser_password": admin_pw,
            "target_route": "home",
            "session_storage": {
                "__sq_prop07_intent": {
                    "phase": "initial",
                    "primaryId": primary_id,
                    "primaryTitle": primary_title,
                    "controlId": id_ctrl,
                    "controlTitle": "ControlMovie_Single",
                }
            },
        }
        target_url = rlbs.pre_authenticate_browser(cdp_port, base_url, fixture)
        time.sleep(2.0)

        if video_path is not None:
            ffmpeg_proc = subprocess.Popen(
                [
                    "ffmpeg", "-y", "-loglevel", "warning",
                    "-f", "x11grab", "-framerate", "20", "-video_size", "1280x720",
                    "-i", f"{args.display}.0",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(video_path),
                ],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(2.0)  # hold initial Home Screen frame cleanly on video

        spec_path = Path(__file__).resolve().parent / "prop07_continue_watching_spec.ts"
        b_proc = subprocess.run(
            [
                str(rlbs.BOMBADIL_BIN), "browser", "test-external",
                target_url, str(spec_path),
                "--width", "1280", "--height", "720",
                "--remote-debugger", f"http://127.0.0.1:{cdp_port}/",
                "--time-limit", args.time_limit,
                "--output-path", str(trace_path),
                "--exit-on-violation",
            ],
            capture_output=True, text=True, timeout=120,
        )
        time.sleep(2.0)  # hold post-reload frame cleanly on video

        if ffmpeg_proc is not None:
            try:
                if ffmpeg_proc.stdin:
                    ffmpeg_proc.stdin.write(b"q\n")
                    ffmpeg_proc.stdin.flush()
                ffmpeg_proc.wait(timeout=10)
            except Exception:
                ffmpeg_proc.terminate()
            ffmpeg_proc = None

        summary = {
            "scenario": "b3_prop07_continue_watching",
            "targetImage": rlbs.JELLYFIN_IMAGE,
            "targetUrl": target_url,
            "bombadilExitCode": b_proc.returncode,
            "tracePath": str(trace_path),
            "videoPath": str(video_path) if video_path and video_path.exists() else None,
            "apiOracle": {
                "primaryId": primary_id,
                "primaryTitle": primary_title,
                "altId": alt_id,
                "controlId": id_ctrl,
                "resumeBeforeIds": resume_before_ids,
                "resumeAfterIds": resume_after_ids,
                "primaryStuckInResumeApi": primary_id in resume_after_ids,
                "controlClearedFromResumeApi": id_ctrl not in resume_after_ids,
                "primaryUserDataDto": primary_ud,
            },
            "bombadilStdoutTail": b_proc.stdout[-2500:],
            "bombadilStderrTail": b_proc.stderr[-1000:],
        }
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))
        return 0
    finally:
        for p in (ffmpeg_proc, chrome_proc, xvfb_proc):
            if p is not None and p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=5)
                except Exception:
                    p.kill()
        subprocess.run(["docker", "rm", "-f", cname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
