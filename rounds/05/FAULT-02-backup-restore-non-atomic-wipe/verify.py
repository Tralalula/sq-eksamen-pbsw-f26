#!/usr/bin/env python3
"""
Round 5 E2E verification wrapper for FAULT-02 (PROP-15).

Reuses the unmodified Round 4 helpers against a locally built patched Docker
image (without modifying any files under rounds/04/) to verify:
  - Control A: Valid archive (A_good.zip) restores BackupBox cleanly.
  - Control B: Missing manifest.json leaves LiveBox untouched.
  - Fixed 1: Missing Database/HistoryRow.json leaves LiveBox completely untouched
    (no split-brain config overwrite).
  - Fixed 2a: Truncated Database/BaseItems.json leaves LiveBox completely
    untouched (no 0-row DB wipe, no config overwrite).
  - Fixed 2b: Omitted Database/BaseItems.json rolls back the SQLite transaction
    and leaves LiveBox completely untouched.
  - Fresh Boundary: Truncated Database/Users.json leaves LiveBox intact, and a
    subsequent valid restore (A_good.zip) on the same directory succeeds cleanly.
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import shutil
import sys
import tempfile
import time
import zipfile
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
        / "FAULT-02-backup-restore-non-atomic-wipe"
        / "reproduce"
    )
    loader = importlib.machinery.SourceFileLoader("r4_fault02_reproduce", str(repro_path))
    spec = importlib.util.spec_from_loader("r4_fault02_reproduce", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.JELLYFIN_IMAGE = image
    return mod


def live_intact(res: dict[str, Any], baseline_items: int, live_user: str) -> bool:
    d = res["disk_after_restore"]
    dn = res["disk_after_normal_restart"]
    return bool(
        not res["restore_booted"]
        and res["normal_restart_booted"]
        and res["public_server_name"] == "LiveBox"
        and res["login_ok"] is True
        and d["system_xml_server_name"] == "LiveBox"
        and d["users"] == [live_user]
        and d["baseitems_count"] == baseline_items
        and d["sqlite_integrity"] == "ok"
        and dn["system_xml_server_name"] == "LiveBox"
        and dn["users"] == [live_user]
        and dn["baseitems_count"] == baseline_items
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Round 5 E2E verification for FAULT-02")
    ap.add_argument("--image", default="jellyfin-sq-patched:FAULT-02", help="Patched Docker image tag")
    ap.add_argument("--out-json", type=Path, help="Path to write sanitized JSON results")
    args = ap.parse_args()

    repro = load_round4_reproduce(args.image)
    t0 = time.monotonic()
    print(f"\n=== Round 5 E2E Verification: FAULT-02 (PROP-15) on {args.image} ===\n", flush=True)

    tmp_root = Path(tempfile.mkdtemp(prefix="jf-r5-f02-"))
    try:
        print("[1/7] Creating valid backup archive A_good.zip from S_backup (BackupBox / backup_admin)...", flush=True)
        backup_work = tmp_root / "s_backup"
        jf_common.make_synthetic_mp4(backup_work / "media" / "BackupMovie.mp4", color="navy", duration_s=5)
        with jf_common.DisposableJellyfin("r5-f02-sbackup", work_dir=backup_work, keep_workdir=True) as jf:
            jf.start()
            jf.client.complete_wizard(repro.BACKUP_USER, repro.BACKUP_PASS, server_name="BackupBox")
            jf.client.login(repro.BACKUP_USER, repro.BACKUP_PASS)
            jf.client.add_movie_library("BackupMovies", "/media")
            jf.client.wait_for_movies(["BackupMovie"])
            st_b, b_info = jf.client.request(
                "POST",
                "/Backup/Create",
                body={"Database": True, "Metadata": True, "Subtitles": False, "Trickplay": False},
                timeout=90.0,
            )
            if st_b != 200 or not isinstance(b_info, dict):
                raise RuntimeError(f"POST /Backup/Create failed: {st_b} {b_info}")
            jf.stop()

        zips = sorted((backup_work / "config" / "data" / "backups").glob("*.zip"))
        a_good = tmp_root / "A_good.zip"
        shutil.copy2(zips[-1], a_good)
        with zipfile.ZipFile(a_good) as zf:
            entries = sorted(zf.namelist())
        print(f"      Created A_good.zip ({a_good.stat().st_size} B, {len(entries)} entries)", flush=True)

        a_no_manifest = repro.derive_archive(a_good, tmp_root / "A_no_manifest.zip", drop_entry="manifest.json")
        a_no_history = repro.derive_archive(a_good, tmp_root / "A_no_history.zip", drop_entry="Database/HistoryRow.json")
        a_trunc_items = repro.derive_archive(a_good, tmp_root / "A_trunc_items.zip", truncate_entry="Database/BaseItems.json")
        a_omit_items = repro.derive_archive(a_good, tmp_root / "A_omit_items.zip", drop_entry="Database/BaseItems.json")
        a_trunc_users = repro.derive_archive(a_good, tmp_root / "A_trunc_users.zip", truncate_entry="Database/Users.json")

        print("[2/7] Building clean S_live template (LiveBox / live_admin)...", flush=True)
        live_template = tmp_root / "s_live_template"
        jf_common.make_synthetic_mp4(live_template / "media" / "LiveMovie.mp4", color="forestgreen", duration_s=5)
        with jf_common.DisposableJellyfin("r5-f02-slive", work_dir=live_template, keep_workdir=True) as jf:
            jf.start()
            jf.client.complete_wizard(repro.LIVE_USER, repro.LIVE_PASS, server_name="LiveBox")
            jf.client.login(repro.LIVE_USER, repro.LIVE_PASS)
            jf.client.add_movie_library("LiveMovies", "/media")
            jf.client.wait_for_movies(["LiveMovie"])
            jf.stop()
        baseline_live = repro.inspect_state(live_template / "config")
        base_items = baseline_live["baseitems_count"]
        print(f"      S_live baseline: {baseline_live}", flush=True)

        print("[3/7] Control A: Valid archive restore (A_good.zip)...", flush=True)
        ctrl_good, _ = repro.run_restore_attempt(
            "ctrl_good", live_template, a_good, tmp_root,
            expect_restore_ok=True, verify_login=(repro.BACKUP_USER, repro.BACKUP_PASS),
        )
        ctrl_good_ok = (
            ctrl_good["restore_booted"]
            and ctrl_good["disk_after_restore"]["system_xml_server_name"] == "BackupBox"
            and ctrl_good["disk_after_restore"]["users"] == [repro.BACKUP_USER]
            and ctrl_good["login_ok"] is True
        )
        print(f"      Control A: {'PASS' if ctrl_good_ok else 'FAIL'} ({ctrl_good['disk_after_restore']})", flush=True)

        print("[4/7] Control B: Missing manifest.json leaves S_live untouched...", flush=True)
        ctrl_no_manifest, _ = repro.run_restore_attempt(
            "ctrl_no_manifest", live_template, a_no_manifest, tmp_root,
            expect_restore_ok=False, verify_login=(repro.LIVE_USER, repro.LIVE_PASS),
        )
        ctrl_manifest_ok = live_intact(ctrl_no_manifest, base_items, repro.LIVE_USER)
        print(f"      Control B: {'PASS' if ctrl_manifest_ok else 'FAIL'} ({ctrl_no_manifest['disk_after_restore']})", flush=True)

        print("[5/7] Fixed Check 1 & 2a: Missing HistoryRow.json & Truncated BaseItems.json preserve S_live...", flush=True)
        fix_no_hist, _ = repro.run_restore_attempt(
            "fix_no_history", live_template, a_no_history, tmp_root,
            expect_restore_ok=False, verify_login=(repro.LIVE_USER, repro.LIVE_PASS),
        )
        fix_no_hist_ok = live_intact(fix_no_hist, base_items, repro.LIVE_USER)
        print(f"      Missing HistoryRow.json: {'PASS' if fix_no_hist_ok else 'FAIL'} ({fix_no_hist['disk_after_restore']})", flush=True)

        fix_trunc_items, _ = repro.run_restore_attempt(
            "fix_trunc_baseitems", live_template, a_trunc_items, tmp_root,
            expect_restore_ok=False, verify_login=(repro.LIVE_USER, repro.LIVE_PASS),
        )
        fix_trunc_items_ok = live_intact(fix_trunc_items, base_items, repro.LIVE_USER)
        print(f"      Truncated BaseItems.json: {'PASS' if fix_trunc_items_ok else 'FAIL'} ({fix_trunc_items['disk_after_restore']})", flush=True)

        print("[6/7] Fixed Check 2b: Omitted BaseItems.json rolls back transaction & preserves S_live...", flush=True)
        fix_omit_items, _ = repro.run_restore_attempt(
            "fix_omit_baseitems", live_template, a_omit_items, tmp_root,
            expect_restore_ok=False, verify_login=(repro.LIVE_USER, repro.LIVE_PASS),
        )
        fix_omit_items_ok = live_intact(fix_omit_items, base_items, repro.LIVE_USER)
        print(f"      Omitted BaseItems.json: {'PASS' if fix_omit_items_ok else 'FAIL'} ({fix_omit_items['disk_after_restore']})", flush=True)

        print("[7/7] Fresh Boundary: Truncated Users.json leaves S_live intact, then A_good.zip succeeds on same dir...", flush=True)
        b_trunc_users, survived_dir = repro.run_restore_attempt(
            "boundary_trunc_users", live_template, a_trunc_users, tmp_root,
            expect_restore_ok=False, verify_login=(repro.LIVE_USER, repro.LIVE_PASS),
        )
        b_trunc_users_ok = live_intact(b_trunc_users, base_items, repro.LIVE_USER)
        b_follow_good, _ = repro.run_restore_attempt(
            "boundary_follow_good", survived_dir, a_good, tmp_root,
            expect_restore_ok=True, verify_login=(repro.BACKUP_USER, repro.BACKUP_PASS),
        )
        b_follow_good_ok = (
            b_follow_good["restore_booted"]
            and b_follow_good["disk_after_restore"]["system_xml_server_name"] == "BackupBox"
            and b_follow_good["disk_after_restore"]["users"] == [repro.BACKUP_USER]
            and b_follow_good["login_ok"] is True
        )
        boundary_ok = b_trunc_users_ok and b_follow_good_ok
        print(
            f"      Boundary (trunc Users.json -> follow-up A_good.zip): "
            f"trunc_ok={b_trunc_users_ok}, follow_good_ok={b_follow_good_ok} -> {'PASS' if boundary_ok else 'FAIL'}",
            flush=True,
        )

        all_passed = bool(
            ctrl_good_ok
            and ctrl_manifest_ok
            and fix_no_hist_ok
            and fix_trunc_items_ok
            and fix_omit_items_ok
            and boundary_ok
        )

        summary = {
            "fault_id": "FAULT-02",
            "property_id": "PROP-15",
            "patched_image": args.image,
            "elapsed_s": round(time.monotonic() - t0, 2),
            "s_live_baseline": baseline_live,
            "control_valid_restore": {**ctrl_good, "passed": ctrl_good_ok},
            "control_missing_manifest": {**ctrl_no_manifest, "passed": ctrl_manifest_ok},
            "fixed_missing_historyrow": {**fix_no_hist, "fixed": fix_no_hist_ok},
            "fixed_truncated_baseitems": {**fix_trunc_items, "fixed": fix_trunc_items_ok},
            "fixed_omitted_baseitems": {**fix_omit_items, "fixed": fix_omit_items_ok},
            "boundary_truncated_users_and_followup_valid": {
                "truncated_users": {**b_trunc_users, "passed": b_trunc_users_ok},
                "followup_valid_restore": {**b_follow_good, "passed": b_follow_good_ok},
                "passed": boundary_ok,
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
        print(f"Control A (valid A_good.zip restore)         : {'PASS' if ctrl_good_ok else 'FAIL'}")
        print(f"Control B (missing manifest.json untouched)  : {'PASS' if ctrl_manifest_ok else 'FAIL'}")
        print(f"Fixed 1   (missing HistoryRow.json atomic)   : {'PASS' if fix_no_hist_ok else 'FAIL'}")
        print(f"Fixed 2a  (truncated BaseItems.json atomic)  : {'PASS' if fix_trunc_items_ok else 'FAIL'}")
        print(f"Fixed 2b  (omitted BaseItems.json rollback)  : {'PASS' if fix_omit_items_ok else 'FAIL'}")
        print(f"Boundary  (trunc Users.json + followup good) : {'PASS' if boundary_ok else 'FAIL'}")
        print(f"OVERALL VERDICT                              : {'VERIFIED FIXED' if all_passed else 'FAILED'}")
        print("=" * 78 + "\n", flush=True)
        return 0 if all_passed else 1
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
