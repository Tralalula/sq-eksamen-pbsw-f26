#!/usr/bin/env python3
"""
Round 5 E2E verification wrapper for FAULT-R3-02 (PROP-07).

Reuses the unmodified Round 4 helpers against a locally built patched Docker
image (without modifying any files under rounds/04/) to verify:
  - Control A: Single-version movie clears from /Items/Resume on completion.
  - Control B: Single & batch DTOs remain in parity (Played=True, Ticks=0).
  - Fixed Trigger: Completing merged alternate Q at t2 > t1 clears primary P
    from /Users/{uid}/Items/Resume immediately and across cold restart.
  - Boundary 1 (Rewatch): Starting playback of primary P at t3 > t2 after an
    older alternate completion puts P back into /Items/Resume.
  - Boundary 2 (Reverse direction): Alternate Q in progress at t4 > t3 surfaces
    Q (without double-listing P), and completing primary P at t5 > t4 clears
    /Items/Resume to [].
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "rounds" / "04" / "lib"))

import jf_common  # noqa: E402


def load_round4_reproduce(image: str) -> Any:
    jf_common.JELLYFIN_IMAGE = image
    repro_path = (
        REPO_ROOT
        / "rounds"
        / "04"
        / "faults"
        / "FAULT-R3-02-multiversion-continue-watching-stale-tile"
        / "reproduce"
    )
    loader = importlib.machinery.SourceFileLoader("r4_faultr302_reproduce", str(repro_path))
    spec = importlib.util.spec_from_loader("r4_faultr302_reproduce", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.JELLYFIN_IMAGE = image
    return mod


def main() -> int:
    ap = argparse.ArgumentParser(description="Round 5 E2E verification for FAULT-R3-02")
    ap.add_argument("--image", default="jellyfin-sq-patched:FAULT-R3-02", help="Patched Docker image tag")
    ap.add_argument("--out-json", type=Path, help="Path to write sanitized JSON results")
    args = ap.parse_args()

    repro = load_round4_reproduce(args.image)
    t0 = time.monotonic()
    print(f"\n=== Round 5 E2E Verification: FAULT-R3-02 (PROP-07) on {args.image} ===\n", flush=True)

    with jf_common.DisposableJellyfin("r5-r3-02") as jf:
        jf_common.make_synthetic_mp4(jf.media_dir / "Solaris_UHD" / "Solaris_UHD.mp4", color="midnightblue", duration_s=60)
        jf_common.make_synthetic_mp4(jf.media_dir / "Solaris_HD" / "Solaris_HD.mp4", color="darkslategray", duration_s=60)
        jf_common.make_synthetic_mp4(jf.media_dir / "ControlMovie_Single" / "ControlMovie_Single.mp4", color="darkgreen", duration_s=60)

        jf.start()
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="R5-R3-02")
        auth = jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
        admin_id = auth["User"]["Id"]

        jf.client.add_movie_library("Movies", "/media")
        movies = jf.client.wait_for_movies(["Solaris_UHD", "Solaris_HD", "ControlMovie_Single"])

        st_m, _ = jf.client.request(
            "POST",
            "/Videos/MergeVersions",
            query={"ids": f"{movies['Solaris_UHD']},{movies['Solaris_HD']}"},
        )
        assert st_m == 204
        time.sleep(1.0)

        _, lib = jf.client.request("GET", f"/Users/{admin_id}/Items", query={"Recursive": "true", "IncludeItemTypes": "Movie"})
        primary_name = next(it["Name"] for it in lib.get("Items", []) if it["Name"] in ("Solaris_UHD", "Solaris_HD"))
        alt_name = "Solaris_HD" if primary_name == "Solaris_UHD" else "Solaris_UHD"
        primary_id = movies[primary_name]
        alt_id = movies[alt_name]
        ctrl_id = movies["ControlMovie_Single"]
        print(f"[1/5] Merged pair: primary={primary_name}, alternate={alt_name}; control=ControlMovie_Single", flush=True)

        # Partial progress on primary P and ControlMovie_Single at t1
        t1 = "2026-12-20T10:00:00.0000000Z"
        for iid in (primary_id, ctrl_id):
            jf.client.request(
                "POST",
                f"/Users/{admin_id}/Items/{iid}/UserData",
                body={"Played": False, "PlaybackPositionTicks": 200_000_000, "LastPlayedDate": t1},
            )
        resume_before = repro.get_resume_names(jf, admin_id)
        print(f"      Resume before completion: {resume_before}", flush=True)

        # Complete ControlMovie_Single and merged alternate Q at t2 > t1
        t2 = "2026-12-20T12:00:00.0000000Z"
        for iid in (ctrl_id, alt_id):
            jf.client.request(
                "POST",
                f"/Users/{admin_id}/Items/{iid}/UserData",
                body={"Played": True, "PlaybackPositionTicks": 0, "LastPlayedDate": t2},
            )

        print("[2/5] Checking DTO parity & /Items/Resume after alternate completion...", flush=True)
        _, single_ud = jf.client.request("GET", f"/UserItems/{primary_id}/UserData")
        _, batch_resp = jf.client.request(
            "GET",
            f"/Users/{admin_id}/Items",
            query={"Recursive": "true", "IncludeItemTypes": "Movie", "EnableUserData": "true"},
        )
        batch_ud = next(
            (it["UserData"] for it in batch_resp.get("Items", []) if jf_common.gid(it["Id"]) == jf_common.gid(primary_id)),
            {},
        )
        resume_after = repro.get_resume_names(jf, admin_id)
        print(
            f"      Single DTO: Played={single_ud.get('Played')}, Ticks={single_ud.get('PlaybackPositionTicks')}\n"
            f"      Batch DTO : Played={batch_ud.get('Played')}, Ticks={batch_ud.get('PlaybackPositionTicks')}\n"
            f"      /Items/Resume after alternate completion: {resume_after}",
            flush=True,
        )

        print("[3/5] Checking cold restart persistence...", flush=True)
        jf.restart()
        jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
        resume_post_restart = repro.get_resume_names(jf, admin_id)
        print(f"      /Items/Resume after cold restart: {resume_post_restart}", flush=True)

        print("[4/5] Boundary 1 (Rewatch): Partial progress on primary P at t3 > t2 re-enters Continue Watching...", flush=True)
        t3 = "2026-12-20T14:00:00.0000000Z"
        jf.client.request(
            "POST",
            f"/Users/{admin_id}/Items/{primary_id}/UserData",
            body={"Played": False, "PlaybackPositionTicks": 250_000_000, "LastPlayedDate": t3},
        )
        resume_rewatch = repro.get_resume_names(jf, admin_id)
        print(f"      /Items/Resume on rewatch (t3 > t2): {resume_rewatch}", flush=True)

        print("[5/5] Boundary 2 (Reverse direction): Alternate Q partial at t4 > t3, then primary P completed at t5 > t4...", flush=True)
        t4 = "2026-12-20T16:00:00.0000000Z"
        jf.client.request(
            "POST",
            f"/Users/{admin_id}/Items/{alt_id}/UserData",
            body={"Played": False, "PlaybackPositionTicks": 300_000_000, "LastPlayedDate": t4},
        )
        resume_alt_in_progress = repro.get_resume_names(jf, admin_id)

        t5 = "2026-12-20T18:00:00.0000000Z"
        jf.client.request(
            "POST",
            f"/Users/{admin_id}/Items/{primary_id}/UserData",
            body={"Played": True, "PlaybackPositionTicks": 0, "LastPlayedDate": t5},
        )
        resume_reverse_completed = repro.get_resume_names(jf, admin_id)
        print(
            f"      /Items/Resume alt partial (t4): {resume_alt_in_progress}; "
            f"after primary completed (t5): {resume_reverse_completed}",
            flush=True,
        )

        ctrl_single_cleared = "ControlMovie_Single" in resume_before and "ControlMovie_Single" not in resume_after
        dto_parity_holds = (
            single_ud.get("Played") is True
            and single_ud.get("PlaybackPositionTicks") == 0
            and batch_ud.get("Played") is True
            and batch_ud.get("PlaybackPositionTicks") == 0
        )
        alt_completion_fixed = (
            primary_name in resume_before
            and resume_after == []
            and resume_post_restart == []
        )
        b1_rewatch_ok = resume_rewatch == [primary_name]
        b2_reverse_ok = resume_alt_in_progress == [alt_name] and resume_reverse_completed == []

        all_passed = bool(
            ctrl_single_cleared
            and dto_parity_holds
            and alt_completion_fixed
            and b1_rewatch_ok
            and b2_reverse_ok
        )

        summary = {
            "fault_id": "FAULT-R3-02",
            "property_id": "PROP-07",
            "patched_image": args.image,
            "elapsed_s": round(time.monotonic() - t0, 2),
            "primary_version": primary_name,
            "alternate_version": alt_name,
            "observations": {
                "resume_before": resume_before,
                "resume_after_alt_completion": resume_after,
                "resume_after_cold_restart": resume_post_restart,
                "resume_on_rewatch_t3": resume_rewatch,
                "resume_alt_in_progress_t4": resume_alt_in_progress,
                "resume_after_reverse_primary_completion_t5": resume_reverse_completed,
                "single_dto": {
                    "Played": single_ud.get("Played"),
                    "PlaybackPositionTicks": single_ud.get("PlaybackPositionTicks"),
                },
                "batch_dto": {
                    "Played": batch_ud.get("Played"),
                    "PlaybackPositionTicks": batch_ud.get("PlaybackPositionTicks"),
                },
            },
            "checks": {
                "control_single_version_cleared": ctrl_single_cleared,
                "control_dto_parity_holds": dto_parity_holds,
                "fixed_alt_completion_clears_resume": alt_completion_fixed,
                "boundary_1_rewatch_reenters_resume": b1_rewatch_ok,
                "boundary_2_reverse_direction_clears_resume": b2_reverse_ok,
            },
            "all_verified": all_passed,
        }

        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(
                json.dumps(jf_common.sanitize_for_evidence(summary), indent=2) + "\n",
                encoding="utf-8",
            )

        print("\n" + "=" * 78)
        print(f"Control A (single-version movie clears)      : {'PASS' if ctrl_single_cleared else 'FAIL'}")
        print(f"Control B (single vs batch DTO parity)       : {'PASS' if dto_parity_holds else 'FAIL'}")
        print(f"Fixed     (alt completion clears + restart)  : {'PASS' if alt_completion_fixed else 'FAIL'}")
        print(f"Boundary 1 (rewatch primary at t3 > t2)      : {'PASS' if b1_rewatch_ok else 'FAIL'}")
        print(f"Boundary 2 (reverse: alt t4 -> primary t5)   : {'PASS' if b2_reverse_ok else 'FAIL'}")
        print(f"OVERALL VERDICT                              : {'VERIFIED FIXED' if all_passed else 'FAILED'}")
        print("=" * 78 + "\n", flush=True)
        return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
