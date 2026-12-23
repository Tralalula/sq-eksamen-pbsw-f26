#!/usr/bin/env python3
"""
Round 5 E2E verification wrapper for FAULT-07 (PROP-03).

Invokes the unmodified Round 4 reproduction scenarios against a locally built
patched Docker image (without modifying any files under rounds/04/), plus two
fresh boundary cases:
  1. Expendable-user deletion with private playlists owned by both the deleted
     and surviving admins (verifies post-DeleteUserAsync token revocation and
     owned-playlist cleanup without touching surviving users' playlists).
  2. Repeated rejected sole-admin DELETE requests when the sole admin owns both
     private and shared playlists (verifies idempotent zero-side-effect
     rejection without token revocation, deletion, or ownership transfer).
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
        / "FAULT-07-rejected-admin-delete-side-effects"
        / "reproduce"
    )
    loader = importlib.machinery.SourceFileLoader("r4_fault07_reproduce", str(repro_path))
    spec = importlib.util.spec_from_loader("r4_fault07_reproduce", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.JELLYFIN_IMAGE = image
    return mod


def run_boundary_expendable_cleanup(repro: Any) -> dict[str, Any]:
    print("[Boundary 1/2] Expendable admin deletion revokes target token & deletes only target's private playlist...", flush=True)
    with jf_common.DisposableJellyfin("r5-f07-b1") as jf:
        jf_common.make_synthetic_mp4(jf.media_dir / "Clip1.mp4", color="navy", duration_s=4)
        jf.start()
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="R5-F07-B1")
        auth1 = jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
        admin1_id = auth1["User"]["Id"]

        jf.client.add_movie_library("Movies", "/media")
        movies = jf.client.wait_for_movies(["Clip1"])

        admin2 = jf.client.create_user("admin2", repro.OTHER_PASS, is_admin=True)
        admin2_id = admin2["Id"]
        c2 = jf_common.JellyfinClient(jf.base_url, device_id="r5-f07-b1-admin2")
        auth2 = c2.login("admin2", repro.OTHER_PASS)
        admin2_token = auth2["AccessToken"]

        st_p1, p1 = jf.client.request(
            "POST",
            "/Playlists",
            body={"Name": "Admin1PrivateMix", "Ids": [movies["Clip1"]], "UserId": admin1_id, "IsPublic": False},
        )
        assert st_p1 == 200
        st_p2, p2 = c2.request(
            "POST",
            "/Playlists",
            body={"Name": "Admin2PrivateMix", "Ids": [movies["Clip1"]], "UserId": admin2_id, "IsPublic": False},
        )
        assert st_p2 == 200
        time.sleep(2.0)

        p1_pre = repro.playlist_exists_in_db(jf.config_dir, "Admin1PrivateMix")
        p2_pre = repro.playlist_exists_in_db(jf.config_dir, "Admin2PrivateMix")

        st_del, _ = jf.client.request("DELETE", f"/Users/{admin2_id}")
        st_a1_me, _ = jf.client.request("GET", "/Users/Me")
        st_a2_me, _ = jf.client.request("GET", "/Users/Me", token_override=admin2_token)
        st_a2_get, _ = jf.client.request("GET", f"/Users/{admin2_id}")
        st_p1_api, _ = jf.client.request("GET", f"/Playlists/{p1['Id']}/Items", query={"userId": admin1_id})
        p1_post = repro.playlist_exists_in_db(jf.config_dir, "Admin1PrivateMix")
        p2_post = repro.playlist_exists_in_db(jf.config_dir, "Admin2PrivateMix")

        passed = (
            st_del == 204
            and st_a1_me == 200
            and st_a2_me == 401
            and st_a2_get == 404
            and p1_pre
            and p2_pre
            and p1_post
            and not p2_post
            and st_p1_api == 200
        )
        print(
            f"      Boundary 1: DELETE={st_del}, admin1_me={st_a1_me}, admin2_old_token={st_a2_me}, "
            f"Admin1PrivateMix={p1_pre}->{p1_post} (api={st_p1_api}), Admin2PrivateMix={p2_pre}->{p2_post} -> {'PASS' if passed else 'FAIL'}",
            flush=True,
        )
        return {
            "delete_status": st_del,
            "admin1_me_status": st_a1_me,
            "admin2_old_token_me_status": st_a2_me,
            "admin2_get_status": st_a2_get,
            "admin1_playlist_db_before": p1_pre,
            "admin1_playlist_db_after": p1_post,
            "admin1_playlist_api_after": st_p1_api,
            "admin2_playlist_db_before": p2_pre,
            "admin2_playlist_db_after": p2_post,
            "passed": passed,
        }


def run_boundary_repeated_rejected_shared_and_private(repro: Any) -> dict[str, Any]:
    print("[Boundary 2/2] Repeated rejected sole-admin DELETE preserves token, private playlist & shared playlist...", flush=True)
    with jf_common.DisposableJellyfin("r5-f07-b2") as jf:
        jf_common.make_synthetic_mp4(jf.media_dir / "ClipA.mp4", color="seagreen", duration_s=4)
        jf.start()
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="R5-F07-B2")
        auth = jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
        admin_id = auth["User"]["Id"]
        old_token = auth["AccessToken"]

        jf.client.add_movie_library("Movies", "/media")
        movies = jf.client.wait_for_movies(["ClipA"])
        viewer = jf.client.create_user("viewer", repro.OTHER_PASS, is_admin=False)
        viewer_id = viewer["Id"]

        st_priv, priv = jf.client.request(
            "POST",
            "/Playlists",
            body={"Name": "SoleAdminPrivate", "Ids": [movies["ClipA"]], "UserId": admin_id, "IsPublic": False},
        )
        assert st_priv == 200

        st_sh, shared = jf.client.request(
            "POST",
            "/Playlists",
            body={
                "Name": "SoleAdminShared",
                "Ids": [movies["ClipA"]],
                "UserId": admin_id,
                "IsPublic": False,
                "Users": [{"UserId": viewer_id, "CanEdit": True}],
            },
        )
        assert st_sh == 200
        time.sleep(2.0)

        st_del1, _ = jf.client.request("DELETE", f"/Users/{admin_id}")
        st_me1, _ = jf.client.request("GET", "/Users/Me", token_override=old_token)
        st_del2, _ = jf.client.request("DELETE", f"/Users/{admin_id}")
        st_me2, _ = jf.client.request("GET", "/Users/Me", token_override=old_token)

        st_priv_api, _ = jf.client.request(
            "GET", f"/Playlists/{priv['Id']}/Items", query={"userId": admin_id}, token_override=old_token
        )
        st_sh_api, _ = jf.client.request(
            "GET", f"/Playlists/{shared['Id']}/Items", query={"userId": admin_id}, token_override=old_token
        )
        st_sh_users, sh_users = jf.client.request(
            "GET", f"/Playlists/{shared['Id']}/Users", token_override=old_token
        )
        # Verify viewer is still a share (ownership was not shifted to viewer and shares not stripped)
        share_user_ids = (
            sorted(jf_common.gid(u.get("UserId")) for u in sh_users if isinstance(u, dict))
            if isinstance(sh_users, list)
            else []
        )
        priv_db = repro.playlist_exists_in_db(jf.config_dir, "SoleAdminPrivate")
        shared_db = repro.playlist_exists_in_db(jf.config_dir, "SoleAdminShared")

        passed = (
            st_del1 == 400
            and st_del2 == 400
            and st_me1 == 200
            and st_me2 == 200
            and priv_db
            and shared_db
            and st_priv_api == 200
            and st_sh_api == 200
            and st_sh_users == 200
            and jf_common.gid(viewer_id) in share_user_ids
        )
        print(
            f"      Boundary 2: DELETE1={st_del1} (me={st_me1}), DELETE2={st_del2} (me={st_me2}), "
            f"priv={priv_db}/{st_priv_api}, shared={shared_db}/{st_sh_api}, shares_preserved={jf_common.gid(viewer_id) in share_user_ids} -> {'PASS' if passed else 'FAIL'}",
            flush=True,
        )
        return {
            "delete1_status": st_del1,
            "delete2_status": st_del2,
            "old_token_me_after_delete1": st_me1,
            "old_token_me_after_delete2": st_me2,
            "private_playlist_in_db": priv_db,
            "private_playlist_api": st_priv_api,
            "shared_playlist_in_db": shared_db,
            "shared_playlist_api": st_sh_api,
            "shared_users_status": st_sh_users,
            "viewer_still_in_shares": jf_common.gid(viewer_id) in share_user_ids,
            "passed": passed,
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Round 5 E2E verification for FAULT-07")
    ap.add_argument("--image", default="jellyfin-sq-patched:FAULT-07", help="Patched Docker image tag")
    ap.add_argument("--out-json", type=Path, help="Path to write sanitized JSON results")
    args = ap.parse_args()

    repro = load_round4_reproduce(args.image)
    t0 = time.monotonic()
    print(f"\n=== Round 5 E2E Verification: FAULT-07 (PROP-03) on {args.image} ===\n", flush=True)

    s1 = repro.run_stratum_user_count_1()
    ctrl = repro.run_control_two_admins()
    s2 = repro.run_stratum_2_and_optional_ui(None)
    b1 = run_boundary_expendable_cleanup(repro)
    b2 = run_boundary_repeated_rejected_shared_and_private(repro)

    s1_fixed = (
        s1["delete_status"] == 500
        and s1["old_token_me_status"] == 200
        and s1["playlist_in_db_before"]
        and s1["playlist_in_db_after"]
        and s1["playlist_api_after_relogin"] == 200
        and not s1["confirmed"]
    )
    s2_fixed = (
        s2["delete_status"] == 400
        and s2["old_token_me_status"] == 200
        and s2["playlist_in_db_before"]
        and s2["playlist_in_db_after"]
        and s2["playlist_api_after_relogin"] == 200
        and not s2["confirmed"]
    )
    all_passed = bool(s1_fixed and ctrl["passed"] and s2_fixed and b1["passed"] and b2["passed"])

    summary = {
        "fault_id": "FAULT-07",
        "property_id": "PROP-03",
        "patched_image": args.image,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "stratum_1_user_count_1_http_500": {**s1, "fixed": s1_fixed},
        "control_two_admins": ctrl,
        "stratum_2_admin_1_users_2_http_400": {**s2, "fixed": s2_fixed},
        "boundary_1_expendable_cleanup": b1,
        "boundary_2_repeated_rejected_shared_and_private": b2,
        "all_verified": all_passed,
    }

    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(
            json.dumps(jf_common.sanitize_for_evidence(summary), indent=2) + "\n",
            encoding="utf-8",
        )

    print("\n" + "=" * 78)
    print(f"Stratum 1 (userCount==1, HTTP 500) FIXED   : {'PASS' if s1_fixed else 'FAIL'}")
    print(f"Control   (adminCount==2, HTTP 204)        : {'PASS' if ctrl['passed'] else 'FAIL'}")
    print(f"Stratum 2 (admin=1, users=2, HTTP 400) FIXED: {'PASS' if s2_fixed else 'FAIL'}")
    print(f"Boundary 1 (expendable playlist cleanup)   : {'PASS' if b1['passed'] else 'FAIL'}")
    print(f"Boundary 2 (repeated reject + shared pl)   : {'PASS' if b2['passed'] else 'FAIL'}")
    print(f"OVERALL VERDICT                            : {'VERIFIED FIXED' if all_passed else 'FAILED'}")
    print("=" * 78 + "\n", flush=True)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
