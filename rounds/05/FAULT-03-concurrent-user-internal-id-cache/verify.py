#!/usr/bin/env python3
"""
Round 5 E2E verification wrapper for FAULT-03 (PROP-17).

Exercises the exact Round 4 FAULT-03 control & CPU-throttled 12-way concurrent
POST /Users/New trigger against a locally built patched Docker image (without
modifying any files under rounds/04/), plus two fresh boundary cases:
  1. Legacy pre-corrupted SQLite Users.InternalId collision (forced via SQLite
     UPDATE to simulate an already-corrupted 12.4.0 DB upgraded to the patch):
     verifies UserDataManager's GUID-keyed batch-LRU cache still isolates
     User B from User A's watch state.
  2. 6-way concurrent POST /Users/New with the exact same username under CPU
     throttling: verifies exactly 1 HTTP 200 and 5 clean HTTP 400 rejections
     (no HTTP 500s, single row in SQLite, unique InternalId).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import importlib.machinery
import importlib.util
import json
import sqlite3
import subprocess
import sys
import threading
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
        / "FAULT-03-concurrent-user-internal-id-cache"
        / "reproduce"
    )
    loader = importlib.machinery.SourceFileLoader("r4_fault03_reproduce", str(repro_path))
    spec = importlib.util.spec_from_loader("r4_fault03_reproduce", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.JELLYFIN_IMAGE = image
    return mod


def run_control_sequential(repro: Any) -> dict[str, Any]:
    print("[1/4] Control: Sequential user creation (4 users) produces distinct InternalIds & isolated UserData...", flush=True)
    with jf_common.DisposableJellyfin("r5-f03-ctrl") as jf_ctrl:
        jf_common.make_synthetic_mp4(jf_ctrl.media_dir / "Solaris_Control.mp4", color="darkblue", duration_s=10)
        jf_ctrl.start()
        jf_ctrl.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="R5-F03-Control")
        jf_ctrl.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
        jf_ctrl.client.add_movie_library("Movies", "/media")
        movies = jf_ctrl.client.wait_for_movies(["Solaris_Control"])
        m_id = movies["Solaris_Control"]

        seq_users = [jf_ctrl.client.create_user(f"seq_u_{i}", repro.USER_PASS) for i in range(4)]
        dup_rows = jf_common.db_query(
            jf_ctrl.config_dir,
            "SELECT InternalId, COUNT(*) AS cnt, GROUP_CONCAT(Username) AS names "
            "FROM Users GROUP BY InternalId HAVING COUNT(*) > 1",
        )
        c_a = jf_common.JellyfinClient(jf_ctrl.base_url)
        c_b = jf_common.JellyfinClient(jf_ctrl.base_url)
        c_a.login("seq_u_0", repro.USER_PASS)
        c_b.login("seq_u_1", repro.USER_PASS)
        c_a.request(
            "POST",
            f"/Users/{seq_users[0]['Id']}/Items/{m_id}/UserData",
            body={"IsFavorite": True, "Played": True, "PlaybackPositionTicks": 123456789},
        )
        b_batch = repro.get_batch_userdata(c_b, seq_users[1]["Id"], m_id)
        passed = (
            len(dup_rows) == 0
            and b_batch.get("Played") is False
            and b_batch.get("IsFavorite") is False
            and b_batch.get("PlaybackPositionTicks") == 0
        )
        print(f"      Control sequential: duplicate_groups={len(dup_rows)}, seq_u_1={b_batch} -> {'PASS' if passed else 'FAIL'}", flush=True)
        return {"duplicate_groups": len(dup_rows), "seq_u_1_batch_read": b_batch, "passed": passed}


def run_trigger_concurrent_12(repro: Any, concurrency: int = 12) -> dict[str, Any]:
    print(f"[2/4] Trigger: {concurrency} concurrent POST /Users/New under --cpus=0.12 (exact Round 4 trigger)...", flush=True)
    with jf_common.DisposableJellyfin("r5-f03-race") as jf:
        jf_common.make_synthetic_mp4(jf.media_dir / "Solaris_Episode.mp4", color="indigo", duration_s=12)
        jf.start(timeout_s=90.0)
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="R5-F03-Race")
        jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
        jf.client.add_movie_library("Movies", "/media")
        movies = jf.client.wait_for_movies(["Solaris_Episode"], timeout_s=60.0)
        movie_id = movies["Solaris_Episode"]

        subprocess.run(["docker", "update", "--cpus=0.12", jf.container_name], check=True, capture_output=True)

        barrier = threading.Barrier(concurrency)
        token = jf.client.token
        assert token is not None

        def create_one(idx: int) -> tuple[str, int | None, Any]:
            name = f"race_u_{idx}"
            cli = jf_common.JellyfinClient(jf.base_url, token=token, device_id=f"race-{idx}")
            barrier.wait(timeout=30.0)
            st, body = cli.request("POST", "/Users/New", body={"Name": name, "Password": repro.USER_PASS}, timeout=60.0)
            return name, st, body

        created_by_name: dict[str, str] = {}
        statuses: list[int | None] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as ex:
            for name, st, body in ex.map(create_one, range(concurrency)):
                statuses.append(st)
                if st == 200 and isinstance(body, dict) and body.get("Id"):
                    created_by_name[name] = body["Id"]

        subprocess.run(["docker", "update", "--cpus=2", jf.container_name], check=True, capture_output=True)

        collisions = jf_common.db_query(
            jf.config_dir,
            "SELECT InternalId, COUNT(*) AS cnt, GROUP_CONCAT(Username) AS names "
            "FROM Users GROUP BY InternalId HAVING COUNT(*) > 1 ORDER BY cnt DESC",
        )
        all_users_db = jf_common.db_query(
            jf.config_dir,
            "SELECT Username, InternalId FROM Users ORDER BY InternalId, Username",
        )
        distinct_ids = sorted({int(r["InternalId"]) for r in all_users_db})

        # Verify live watch-state isolation between race_u_0 and race_u_1 (warm + cold restart A-first -> B)
        u_a_id = created_by_name["race_u_0"]
        u_b_id = created_by_name["race_u_1"]
        cli_a = jf_common.JellyfinClient(jf.base_url, device_id="r5-dev-a")
        cli_b = jf_common.JellyfinClient(jf.base_url, device_id="r5-dev-b")
        cli_a.login("race_u_0", repro.USER_PASS)
        cli_b.login("race_u_1", repro.USER_PASS)
        cli_a.request(
            "POST",
            f"/Users/{u_a_id}/Items/{movie_id}/UserData",
            body={"IsFavorite": True, "Played": True, "PlaybackPositionTicks": 123456789},
        )
        warm_b_batch = repro.get_batch_userdata(cli_b, u_b_id, movie_id)
        warm_b_single = repro.get_single_userdata(cli_b, u_b_id, movie_id)

        jf.restart(timeout_s=120.0)
        cli_a2 = jf_common.JellyfinClient(jf.base_url, device_id="r5-dev-a2")
        cli_b2 = jf_common.JellyfinClient(jf.base_url, device_id="r5-dev-b2")
        cli_a2.login("race_u_0", repro.USER_PASS)
        cli_b2.login("race_u_1", repro.USER_PASS)
        _ = repro.get_batch_userdata(cli_a2, u_a_id, movie_id)
        cold_a_then_b = repro.get_batch_userdata(cli_b2, u_b_id, movie_id)

        fixed = (
            all(s == 200 for s in statuses)
            and len(created_by_name) == concurrency
            and len(collisions) == 0
            and len(distinct_ids) == concurrency + 1
            and warm_b_batch.get("Played") is False
            and warm_b_batch.get("IsFavorite") is False
            and warm_b_batch.get("PlaybackPositionTicks") == 0
            and warm_b_single.get("Played") is False
            and cold_a_then_b.get("Played") is False
            and cold_a_then_b.get("IsFavorite") is False
            and cold_a_then_b.get("PlaybackPositionTicks") == 0
        )
        print(
            f"      Concurrent 12x trigger: statuses={statuses}, collisions={len(collisions)}, "
            f"distinct_ids={len(distinct_ids)}/{concurrency + 1}, warm_b={warm_b_batch}, cold_a_then_b={cold_a_then_b} -> {'PASS' if fixed else 'FAIL'}",
            flush=True,
        )
        return {
            "concurrency": concurrency,
            "http_statuses": statuses,
            "sqlite_collisions": collisions,
            "distinct_internal_ids": distinct_ids,
            "warm_b_batch": warm_b_batch,
            "warm_b_single": warm_b_single,
            "cold_restart_a_first_then_b": cold_a_then_b,
            "fixed": fixed,
        }


def run_boundary_legacy_colliding_db(repro: Any) -> dict[str, Any]:
    print("[3/4] Boundary 1: Pre-existing SQLite duplicate InternalId rows stay isolated via GUID-keyed batch cache...", flush=True)
    with jf_common.DisposableJellyfin("r5-f03-b1") as jf:
        jf_common.make_synthetic_mp4(jf.media_dir / "LegacyMovie.mp4", color="teal", duration_s=10)
        jf.start()
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="R5-F03-B1")
        jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
        jf.client.add_movie_library("Movies", "/media")
        movies = jf.client.wait_for_movies(["LegacyMovie"])
        m_id = movies["LegacyMovie"]

        u_a = jf.client.create_user("legacy_a", repro.USER_PASS)
        u_b = jf.client.create_user("legacy_b", repro.USER_PASS)

        # Simulate an upgraded server whose SQLite DB already contains colliding InternalId=999
        jf.stop()
        db_file = jf.config_dir / "data" / "jellyfin.db"
        con = sqlite3.connect(str(db_file))
        try:
            con.execute("UPDATE Users SET InternalId = 999 WHERE Username IN ('legacy_a', 'legacy_b')")
            con.commit()
        finally:
            con.close()

        jf.restart(timeout_s=120.0)
        forced_dups = jf_common.db_query(
            jf.config_dir,
            "SELECT InternalId, COUNT(*) AS cnt, GROUP_CONCAT(Username) AS names "
            "FROM Users WHERE InternalId = 999 GROUP BY InternalId",
        )

        cli_a = jf_common.JellyfinClient(jf.base_url, device_id="r5-b1-a")
        cli_b = jf_common.JellyfinClient(jf.base_url, device_id="r5-b1-b")
        cli_a.login("legacy_a", repro.USER_PASS)
        cli_b.login("legacy_b", repro.USER_PASS)
        cli_a.request(
            "POST",
            f"/Users/{u_a['Id']}/Items/{m_id}/UserData",
            body={"IsFavorite": True, "Played": True, "PlaybackPositionTicks": 123456789},
        )
        a_batch = repro.get_batch_userdata(cli_a, u_a["Id"], m_id)
        b_batch = repro.get_batch_userdata(cli_b, u_b["Id"], m_id)

        passed = (
            len(forced_dups) == 1
            and forced_dups[0]["cnt"] == 2
            and a_batch.get("Played") is True
            and a_batch.get("IsFavorite") is True
            and b_batch.get("Played") is False
            and b_batch.get("IsFavorite") is False
            and b_batch.get("PlaybackPositionTicks") == 0
        )
        print(
            f"      Boundary 1 (forced duplicate InternalId=999): a_batch={a_batch}, b_batch={b_batch} -> {'PASS' if passed else 'FAIL'}",
            flush=True,
        )
        return {
            "forced_duplicate_rows": forced_dups,
            "legacy_a_batch": a_batch,
            "legacy_b_batch": b_batch,
            "passed": passed,
        }


def run_boundary_concurrent_duplicate_username(repro: Any) -> dict[str, Any]:
    print("[4/4] Boundary 2: 6 concurrent POST /Users/New with identical username -> 1x200, 5x400, 0x500...", flush=True)
    with jf_common.DisposableJellyfin("r5-f03-b2") as jf:
        jf.start()
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="R5-F03-B2")
        jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
        subprocess.run(["docker", "update", "--cpus=0.12", jf.container_name], check=True, capture_output=True)

        n = 6
        barrier = threading.Barrier(n)
        token = jf.client.token
        assert token is not None

        def create_dup(idx: int) -> int | None:
            cli = jf_common.JellyfinClient(jf.base_url, token=token, device_id=f"dup-{idx}")
            barrier.wait(timeout=30.0)
            st, _ = cli.request("POST", "/Users/New", body={"Name": "dup_race_user", "Password": repro.USER_PASS}, timeout=60.0)
            return st

        with concurrent.futures.ThreadPoolExecutor(max_workers=n) as ex:
            statuses = list(ex.map(create_dup, range(n)))

        subprocess.run(["docker", "update", "--cpus=2", jf.container_name], check=True, capture_output=True)
        rows = jf_common.db_query(jf.config_dir, "SELECT Username, InternalId FROM Users ORDER BY InternalId")
        dup_user_rows = [r for r in rows if r["Username"] == "dup_race_user"]
        distinct_ids = {int(r["InternalId"]) for r in rows}

        passed = (
            statuses.count(200) == 1
            and statuses.count(400) == n - 1
            and len(dup_user_rows) == 1
            and len(distinct_ids) == len(rows)
        )
        print(
            f"      Boundary 2 (same-name race): statuses={sorted(s or 0 for s in statuses)}, "
            f"db_users={rows} -> {'PASS' if passed else 'FAIL'}",
            flush=True,
        )
        return {
            "http_statuses": statuses,
            "db_users": rows,
            "passed": passed,
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Round 5 E2E verification for FAULT-03")
    ap.add_argument("--image", default="jellyfin-sq-patched:FAULT-03", help="Patched Docker image tag")
    ap.add_argument("--out-json", type=Path, help="Path to write sanitized JSON results")
    args = ap.parse_args()

    repro = load_round4_reproduce(args.image)
    t0 = time.monotonic()
    print(f"\n=== Round 5 E2E Verification: FAULT-03 (PROP-17) on {args.image} ===\n", flush=True)

    ctrl = run_control_sequential(repro)
    trig = run_trigger_concurrent_12(repro, concurrency=12)
    b1 = run_boundary_legacy_colliding_db(repro)
    b2 = run_boundary_concurrent_duplicate_username(repro)

    all_passed = bool(ctrl["passed"] and trig["fixed"] and b1["passed"] and b2["passed"])
    summary = {
        "fault_id": "FAULT-03",
        "property_id": "PROP-17",
        "patched_image": args.image,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "control_sequential": ctrl,
        "trigger_concurrent_12": trig,
        "boundary_1_legacy_colliding_db": b1,
        "boundary_2_concurrent_duplicate_username": b2,
        "all_verified": all_passed,
    }

    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(
            json.dumps(jf_common.sanitize_for_evidence(summary), indent=2) + "\n",
            encoding="utf-8",
        )

    print("\n" + "=" * 78)
    print(f"Control   (sequential 4 users)              : {'PASS' if ctrl['passed'] else 'FAIL'}")
    print(f"Trigger   (12x concurrent --cpus=0.12) FIXED: {'PASS' if trig['fixed'] else 'FAIL'}")
    print(f"Boundary 1 (legacy duplicate InternalId)    : {'PASS' if b1['passed'] else 'FAIL'}")
    print(f"Boundary 2 (6x concurrent duplicate name)   : {'PASS' if b2['passed'] else 'FAIL'}")
    print(f"OVERALL VERDICT                             : {'VERIFIED FIXED' if all_passed else 'FAILED'}")
    print("=" * 78 + "\n", flush=True)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
