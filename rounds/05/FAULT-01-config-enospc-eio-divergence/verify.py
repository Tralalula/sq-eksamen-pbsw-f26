#!/usr/bin/env python3
"""
Round 5 E2E verification wrapper for FAULT-01 (PROP-30).

Invokes the unmodified Round 4 Control and ENOSPC arms against a locally built
patched Docker image (without editing any files under rounds/04/), plus two
fresh boundary cases:
  1. Named configuration (POST /System/Configuration/branding) under ENOSPC
     (4 KiB free): verifies HTTP 500, live memory preserved, branding.xml valid
     on disk, zero leftover *.tmp files, and clean recovery once space is freed.
  2. Strict 0-byte-free ENOSPC on POST /System/Configuration: verifies temp-file
     creation failure still preserves live memory and system.xml cleanly and
     recovers once space is freed.
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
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
        / "FAULT-01-config-enospc-eio-divergence"
        / "reproduce"
    )
    loader = importlib.machinery.SourceFileLoader("r4_fault01_reproduce", str(repro_path))
    spec = importlib.util.spec_from_loader("r4_fault01_reproduce", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.JELLYFIN_IMAGE = image
    return mod


def list_tmp_files(jf: jf_common.DisposableJellyfin) -> list[str]:
    p = jf.docker_exec("sh", "-c", "ls -a /config/config | grep '\\.tmp$' || true", check=False)
    return [ln.strip() for ln in p.stdout.splitlines() if ln.strip()]


def run_boundary_named_config_enospc(repro: Any) -> dict[str, Any]:
    print("[Boundary 1/2] Named config (branding.xml) under ENOSPC (4 KiB free) + zero .tmp leaks + recovery...", flush=True)
    with jf_common.DisposableJellyfin(
        "r5-f01-b1",
        extra_docker_args=["--mount", "type=tmpfs,dst=/config/config,tmpfs-size=1048576,tmpfs-mode=1777"],
    ) as jf:
        (jf.config_dir / "config").mkdir(parents=True, exist_ok=True)
        jf.start()
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="R5-F01-B1")
        jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)

        st0, _ = jf.client.request(
            "POST",
            "/System/Configuration/branding",
            body={"LoginDisclaimer": "Branding-Baseline", "CustomCss": "", "SplashscreenEnabled": False},
        )
        assert st0 == 204

        jf.docker_exec(
            "sh",
            "-ec",
            (
                "avail_kb=$(df -Pk /config/config | awk 'NR==2 {print $4}'); "
                "fill_kb=$((avail_kb - 4)); "
                "if [ \"$fill_kb\" -lt 1 ]; then fill_kb=1; fi; "
                "dd if=/dev/zero of=/config/config/.enospc_filler bs=1024 count=$fill_kb 2>/dev/null || true"
            ),
        )

        big_disclaimer = "Branding-ENOSPC-UNCOMMITTED-" + ("X" * 12000)
        st_fail, _ = jf.client.request(
            "POST",
            "/System/Configuration/branding",
            body={"LoginDisclaimer": big_disclaimer, "CustomCss": "", "SplashscreenEnabled": False},
        )
        st_live, live_branding = jf.client.request("GET", "/System/Configuration/branding")
        tmp_leftovers = list_tmp_files(jf)

        xml_raw = jf.docker_exec("cat", "/config/config/branding.xml", check=False).stdout
        xml_valid = False
        disk_disclaimer = None
        try:
            root = ET.fromstring(xml_raw)
            xml_valid = True
            disk_disclaimer = root.findtext("LoginDisclaimer")
        except ET.ParseError:
            pass

        # Free space and verify clean recovery on the same running container
        jf.docker_exec("rm", "-f", "/config/config/.enospc_filler")
        st_rec, _ = jf.client.request(
            "POST",
            "/System/Configuration/branding",
            body={"LoginDisclaimer": "Branding-Recovered", "CustomCss": "", "SplashscreenEnabled": False},
        )
        st_rec_get, rec_branding = jf.client.request("GET", "/System/Configuration/branding")
        tmp_after_rec = list_tmp_files(jf)

        passed = (
            st_fail == 500
            and st_live == 200
            and isinstance(live_branding, dict)
            and live_branding.get("LoginDisclaimer") == "Branding-Baseline"
            and xml_valid
            and disk_disclaimer == "Branding-Baseline"
            and len(tmp_leftovers) == 0
            and st_rec == 204
            and st_rec_get == 200
            and isinstance(rec_branding, dict)
            and rec_branding.get("LoginDisclaimer") == "Branding-Recovered"
            and len(tmp_after_rec) == 0
        )
        print(
            f"      Boundary 1: ENOSPC POST={st_fail}, live={live_branding.get('LoginDisclaimer')!r}, "
            f"disk_valid={xml_valid} ({disk_disclaimer!r}), tmp_leftovers={tmp_leftovers}, "
            f"recovery POST={st_rec} ({rec_branding.get('LoginDisclaimer')!r}) -> {'PASS' if passed else 'FAIL'}",
            flush=True,
        )
        return {
            "enospc_post_status": st_fail,
            "live_disclaimer_after_500": live_branding.get("LoginDisclaimer") if isinstance(live_branding, dict) else None,
            "disk_xml_valid": xml_valid,
            "disk_disclaimer_after_500": disk_disclaimer,
            "tmp_leftovers_after_500": tmp_leftovers,
            "recovery_post_status": st_rec,
            "recovery_live_disclaimer": rec_branding.get("LoginDisclaimer") if isinstance(rec_branding, dict) else None,
            "tmp_leftovers_after_recovery": tmp_after_rec,
            "passed": passed,
        }


def run_boundary_zero_bytes_free(repro: Any) -> dict[str, Any]:
    print("[Boundary 2/2] Strict 0-byte-free ENOSPC on POST /System/Configuration + recovery...", flush=True)
    with jf_common.DisposableJellyfin(
        "r5-f01-b2",
        extra_docker_args=["--mount", "type=tmpfs,dst=/config/config,tmpfs-size=1048576,tmpfs-mode=1777"],
    ) as jf:
        (jf.config_dir / "config").mkdir(parents=True, exist_ok=True)
        jf.start()
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="Sentinel-ZeroFree")
        jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)

        st0, base_cfg = jf.client.request("GET", "/System/Configuration")
        assert st0 == 200 and isinstance(base_cfg, dict)
        base_cfg["ServerName"] = "Sentinel-ZeroFree"
        st_b, _ = jf.client.request("POST", "/System/Configuration", body=base_cfg)
        assert st_b == 204

        # Fill tmpfs to 0 bytes free
        jf.docker_exec("sh", "-c", "dd if=/dev/zero of=/config/config/.enospc_filler bs=4096 2>/dev/null || true")
        df_zero = jf.docker_exec("sh", "-c", "df -Pk /config/config | awk 'NR==2 {print $2, $3, $4}'").stdout.strip()

        payload = repro.make_large_config_payload(base_cfg, "ZeroBytes-UNCOMMITTED")
        st_fail, _ = jf.client.request("POST", "/System/Configuration", body=payload)
        st_live, live_cfg = jf.client.request("GET", "/System/Configuration")
        xml_after_fail, _ = repro.read_container_xml(jf)
        tmp_leftovers = list_tmp_files(jf)

        # Free space and verify normal save works again
        jf.docker_exec("rm", "-f", "/config/config/.enospc_filler")
        rec_payload = dict(base_cfg)
        rec_payload["ServerName"] = "ZeroBytes-Recovered"
        st_rec, _ = jf.client.request("POST", "/System/Configuration", body=rec_payload)
        st_rec_get, rec_cfg = jf.client.request("GET", "/System/Configuration")
        xml_rec, _ = repro.read_container_xml(jf)

        passed = (
            st_fail == 500
            and st_live == 200
            and live_cfg.get("ServerName") == "Sentinel-ZeroFree"
            and xml_after_fail.get("valid_xml") is True
            and xml_after_fail.get("server_name") == "Sentinel-ZeroFree"
            and len(tmp_leftovers) == 0
            and st_rec == 204
            and st_rec_get == 200
            and rec_cfg.get("ServerName") == "ZeroBytes-Recovered"
            and xml_rec.get("valid_xml") is True
            and xml_rec.get("server_name") == "ZeroBytes-Recovered"
        )
        print(
            f"      Boundary 2 (df={df_zero}): POST={st_fail}, live={live_cfg.get('ServerName')!r}, "
            f"disk_valid={xml_after_fail.get('valid_xml')} ({xml_after_fail.get('server_name')!r}), "
            f"tmp={tmp_leftovers}, recovery={st_rec}/{rec_cfg.get('ServerName')!r} -> {'PASS' if passed else 'FAIL'}",
            flush=True,
        )
        return {
            "df_zero_kb": df_zero,
            "enospc_post_status": st_fail,
            "live_server_name_after_500": live_cfg.get("ServerName"),
            "disk_xml_after_500": xml_after_fail,
            "tmp_leftovers": tmp_leftovers,
            "recovery_post_status": st_rec,
            "recovery_server_name": rec_cfg.get("ServerName"),
            "recovery_xml": xml_rec,
            "passed": passed,
        }


def run_enospc_arm_with_tmpfs_snapshot(repro: Any) -> dict[str, Any]:
    """
    Runs the exact Round 4 Vector A ENOSPC scenario (1 MiB tmpfs on /config/config,
    4 KiB left free, 40-repo ~14 KiB payload) and extracts the live tmpfs /config/config
    directory via `docker exec tar` (rather than `docker cp`, which skips tmpfs mounts)
    so the reboot container truly boots from the surviving on-disk system.xml.
    """
    print("[2/2] Running ENOSPC trigger arm (1 MiB tmpfs on /config/config, 4 KiB left free + tmpfs-accurate reboot)...", flush=True)
    with jf_common.DisposableJellyfin(
        "r5-f01-enospc",
        extra_docker_args=["--mount", "type=tmpfs,dst=/config/config,tmpfs-size=1048576,tmpfs-mode=1777"],
    ) as jf:
        (jf.config_dir / "config").mkdir(parents=True, exist_ok=True)
        jf.start()
        jf.client.complete_wizard(repro.ADMIN_USER, repro.ADMIN_PASS, server_name="Sentinel-Baseline")
        jf.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)

        st0, base_cfg = jf.client.request("GET", "/System/Configuration")
        assert st0 == 200 and isinstance(base_cfg, dict)
        base_cfg["ServerName"] = "Sentinel-Baseline"
        base_cfg["UICulture"] = "en-US"
        st_base, _ = jf.client.request("POST", "/System/Configuration", body=base_cfg)
        assert st_base == 204
        xml_baseline, _ = repro.read_container_xml(jf)
        print(
            f"      Baseline committed: ServerName={xml_baseline.get('server_name')!r}, "
            f"size={xml_baseline.get('size')} B, valid_xml={xml_baseline.get('valid_xml')}",
            flush=True,
        )

        fill_res = jf.docker_exec(
            "sh",
            "-ec",
            (
                "avail_kb=$(df -Pk /config/config | awk 'NR==2 {print $4}'); "
                "fill_kb=$((avail_kb - 4)); "
                "if [ \"$fill_kb\" -lt 1 ]; then fill_kb=1; fi; "
                "dd if=/dev/zero of=/config/config/.enospc_filler bs=1024 count=$fill_kb 2>/dev/null || true; "
                "df -Pk /config/config | awk 'NR==2 {print $2, $3, $4}'"
            ),
        )
        df_after_fill = fill_res.stdout.strip()
        print(f"      Tmpfs after fill (1K-blocks total used avail): {df_after_fill}", flush=True)

        payload = repro.make_large_config_payload(base_cfg, "AgonyBox-ENOSPC-UNCOMMITTED")
        st_post, post_body = jf.client.request("POST", "/System/Configuration", body=payload)
        st_live, live_cfg = jf.client.request("GET", "/System/Configuration")
        xml_after_500, _ = repro.read_container_xml(jf)
        tmp_leftovers = list_tmp_files(jf)

        print(
            f"      Under ENOSPC: POST={st_post}, live GET ServerName={live_cfg.get('ServerName')!r}, "
            f"disk valid_xml={xml_after_500.get('valid_xml')} size={xml_after_500.get('size')} B, "
            f"tmp_leftovers={tmp_leftovers}",
            flush=True,
        )

        # Copy the actual tmpfs /config/config files (minus .enospc_filler) onto the host dir
        # before stopping the container, emulating freeing disk space + restarting on the same disk.
        host_cfg_dir = jf.config_dir / "config"
        host_cfg_dir.mkdir(parents=True, exist_ok=True)
        jf.docker_exec("rm", "-f", "/config/config/.enospc_filler")
        tar_proc = subprocess.run(
            ["docker", "exec", jf.container_name, "tar", "-C", "/config/config", "-cf", "-", "."],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        subprocess.run(
            ["tar", "-C", str(host_cfg_dir), "-xf", "-"],
            input=tar_proc.stdout,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        jf.stop()
        jf.remove_container()

        with jf_common.DisposableJellyfin(
            "r5-f01-enospc-reboot",
            work_dir=jf.work_dir,
            keep_workdir=True,
        ) as jf_reboot:
            pub_after = jf_reboot.start()
            assert pub_after is not None
            jf_reboot.client.login(repro.ADMIN_USER, repro.ADMIN_PASS)
            st_after, after_cfg = jf_reboot.client.request("GET", "/System/Configuration")
            xml_after = jf_common.parse_xml_file(host_cfg_dir / "system.xml")

        print(
            f"      After space freed + restart: GET ServerName={after_cfg.get('ServerName')!r}, "
            f"Public ServerName={pub_after.get('ServerName')!r}, "
            f"IsStartupWizardCompleted={after_cfg.get('IsStartupWizardCompleted')}, "
            f"xml_valid={xml_after.get('valid_xml')} ({xml_after.get('size')} B)",
            flush=True,
        )

        reproduced = (
            st_post == 500
            and st_live == 200
            and live_cfg.get("ServerName") == "AgonyBox-ENOSPC-UNCOMMITTED"
            and xml_after_500.get("valid_xml") is False
            and st_after == 200
            and after_cfg.get("ServerName") == ""
        )
        return {
            "reproduced": reproduced,
            "df_after_fill_kb": df_after_fill,
            "baseline_xml": xml_baseline,
            "enospc_post_status": st_post,
            "enospc_post_body": str(post_body)[:200],
            "live_get_status": st_live,
            "live_server_name_after_500": live_cfg.get("ServerName"),
            "live_fanout_after_500": live_cfg.get("LibraryScanFanoutConcurrency"),
            "disk_xml_after_500": xml_after_500,
            "tmp_leftovers_after_500": tmp_leftovers,
            "post_restart_public_server_name": pub_after.get("ServerName"),
            "post_restart_config_server_name": after_cfg.get("ServerName"),
            "post_restart_wizard_completed": after_cfg.get("IsStartupWizardCompleted"),
            "post_restart_xml": xml_after,
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Round 5 E2E verification for FAULT-01")
    ap.add_argument("--image", default="jellyfin-sq-patched:FAULT-01", help="Patched Docker image tag")
    ap.add_argument("--out-json", type=Path, help="Path to write sanitized JSON results")
    args = ap.parse_args()

    repro = load_round4_reproduce(args.image)
    t0 = time.monotonic()
    print(f"\n=== Round 5 E2E Verification: FAULT-01 (PROP-30) on {args.image} ===\n", flush=True)

    ctrl = repro.run_control_arm()
    enospc = run_enospc_arm_with_tmpfs_snapshot(repro)
    b1 = run_boundary_named_config_enospc(repro)
    b2 = run_boundary_zero_bytes_free(repro)

    enospc_fixed = (
        enospc["enospc_post_status"] == 500
        and enospc["live_get_status"] == 200
        and enospc["live_server_name_after_500"] == "Sentinel-Baseline"
        and enospc["disk_xml_after_500"].get("valid_xml") is True
        and enospc["disk_xml_after_500"].get("server_name") == "Sentinel-Baseline"
        and enospc["post_restart_config_server_name"] == "Sentinel-Baseline"
        and enospc["post_restart_xml"].get("valid_xml") is True
        and enospc["post_restart_xml"].get("server_name") == "Sentinel-Baseline"
        and not enospc["reproduced"]
    )
    all_passed = bool(ctrl["passed"] and enospc_fixed and b1["passed"] and b2["passed"])

    summary = {
        "fault_id": "FAULT-01",
        "property_id": "PROP-30",
        "patched_image": args.image,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "control": ctrl,
        "enospc_arm": {**enospc, "fixed": enospc_fixed},
        "boundary_1_named_config_enospc": b1,
        "boundary_2_zero_bytes_free": b2,
        "all_verified": all_passed,
    }

    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(
            json.dumps(jf_common.sanitize_for_evidence(summary), indent=2) + "\n",
            encoding="utf-8",
        )

    print("\n" + "=" * 78)
    print(f"Control    (unconstrained 40-repo payload) : {'PASS' if ctrl['passed'] else 'FAIL'}")
    print(f"Vector A   (ENOSPC 4 KiB free + restart)   : {'PASS' if enospc_fixed else 'FAIL'}")
    print(f"Boundary 1 (branding.xml ENOSPC + recovery): {'PASS' if b1['passed'] else 'FAIL'}")
    print(f"Boundary 2 (0-byte-free ENOSPC + recovery) : {'PASS' if b2['passed'] else 'FAIL'}")
    print(f"OVERALL VERDICT                            : {'VERIFIED FIXED' if all_passed else 'FAILED'}")
    print("=" * 78 + "\n", flush=True)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
