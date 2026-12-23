# Round 4 — Independently Reproducible Evidence Packages & Developer Review Dashboard

This directory packages the consolidated **functional correctness, data integrity, and reliability** findings from Rounds 2 and 3 into **10 standalone, one-command reproducible evidence packages** and a **self-contained HTML developer review dashboard**, enabling two human developers to evaluate each finding independently and decide which warrant regression tests and fixes.

- **Target Software**: Jellyfin Server `12.4.0` (Git tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771` (Docker config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`)
- **Prior Rounds Preserved**: All Round 1, Round 2, and Round 3 artifacts remain completely unchanged. No Jellyfin source code has been modified and no fixes have been implemented.
- **Human Evaluations**: Every evaluation field in `rounds/04/index.html` and in every `rounds/04/faults/<id>/review.md` is intentionally left **blank/unanswered** for independent review by two human developers.

---

## Quick Start for Developers

### 1. Browse the Review Dashboard
Open [`rounds/04/index.html`](index.html) directly in any browser (works fully offline via `file://` or via a local HTTP server such as `python3 -m http.server -d rounds/04 8080`).

The dashboard provides:
- Browsable cards and filters across all **10 in-scope packages** plus the **5 separated security-sensitive reports** and **disproved/narrowed ledger**.
- Embedded playback of actual Jellyfin `12.4.0` Web UI MP4 recordings and critical-moment screenshots.
- Machine-readable JSON evidence and raw execution transcripts.
- One-click copy for every single-command reproduction script.
- Two completely independent, blank evaluation forms (**Developer 1** and **Developer 2**) per finding, with privacy-toggle and JSON/Markdown export.

### 2. Reproduce Any Finding in One Command
From the repository root, execute any package's `reproduce` script (each creates a fresh disposable Jellyfin `12.4.0` container on an ephemeral localhost port, runs passing control(s) and the trigger, runs an independent oracle, prints Expected vs. Actual outcomes, and cleans up automatically):

```bash
./rounds/04/faults/<fault-id>-<slug>/reproduce
```

Prerequisites for local runs: `docker` (with pinned image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`), `python3` (stdlib only), `ffmpeg`, `ffprobe`, `sqlite3`. Optional `--media-dir` UI re-recording also uses `Xvfb` and `google-chrome` / `chromium`. Optional remote KVM (`FAULT-01 --with-kvm-eio`) and RewindVM (`FAULT-04 --mode rewindvm`) modes read `$SCALEWAY_IP` from the operator's environment (never hardcoded).

---

## Consolidated Package Index (`rounds/04/faults/`)

| Fault ID | Linked Property | Category | UI Video & PNGs | Single-Command Reproducer | Package & Review |
|---|---|---|---|---|---|
| **`FAULT-01`** | [`PROP-30`](../../properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md) | Data integrity / Reliability | Backend (XML + KVM `dm-flakey`) | `./rounds/04/faults/FAULT-01-config-enospc-eio-divergence/reproduce` | [README](faults/FAULT-01-config-enospc-eio-divergence/README.md) · [review](faults/FAULT-01-config-enospc-eio-divergence/review.md) |
| **`FAULT-02`** | [`PROP-15`](../../properties/PROP-15-backup-restore-atomicity-faults.md) | Data integrity / Recovery | Backend (CLI + SQLite + XML) | `./rounds/04/faults/FAULT-02-backup-restore-non-atomic-wipe/reproduce` | [README](faults/FAULT-02-backup-restore-non-atomic-wipe/README.md) · [review](faults/FAULT-02-backup-restore-non-atomic-wipe/review.md) |
| **`FAULT-03`** | [`PROP-17`](../../properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md) | Data integrity / Concurrency | **Yes** (`mp4` + 3 `png`) | `./rounds/04/faults/FAULT-03-concurrent-user-internal-id-cache/reproduce` | [README](faults/FAULT-03-concurrent-user-internal-id-cache/README.md) · [review](faults/FAULT-03-concurrent-user-internal-id-cache/review.md) |
| **`FAULT-04`** | [`PROP-21`](../../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (Part 1) | Data integrity / Concurrency | Backend (Docker + RewindVM) | `./rounds/04/faults/FAULT-04-concurrent-admin-demotion-zero-admins/reproduce` | [README](faults/FAULT-04-concurrent-admin-demotion-zero-admins/README.md) · [review](faults/FAULT-04-concurrent-admin-demotion-zero-admins/review.md) |
| **`FAULT-05`** | [`PROP-31`](../../properties/PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md) | Reliability / Streaming | Backend (`ffprobe` + HTTP) | `./rounds/04/faults/FAULT-05-hls-enospc-zero-byte-poisoning/reproduce` | [README](faults/FAULT-05-hls-enospc-zero-byte-poisoning/README.md) · [review](faults/FAULT-05-hls-enospc-zero-byte-poisoning/review.md) |
| **`FAULT-07`** *(+ `FAULT-R3-04`)* | [`PROP-03`](../../properties/PROP-03-atomic-rejection-delete-user.md) | Functional / Data integrity | **Yes** (`mp4` + 4 `png`) | `./rounds/04/faults/FAULT-07-rejected-admin-delete-side-effects/reproduce` | [README](faults/FAULT-07-rejected-admin-delete-side-effects/README.md) · [review](faults/FAULT-07-rejected-admin-delete-side-effects/review.md) |
| **`FAULT-08`** | [`PROP-21`](../../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (Part 2) | Functional / Reliability *(policy disputed)* | **Yes** (`mp4` + 3 `png`) | `./rounds/04/faults/FAULT-08-login-lockout-counter-and-admin-disable/reproduce` | [README](faults/FAULT-08-login-lockout-counter-and-admin-disable/README.md) · [review](faults/FAULT-08-login-lockout-counter-and-admin-disable/review.md) |
| **`FAULT-R3-01`** | [`PROP-24`](../../properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md) | Functional correctness | **Yes** (`mp4` + 3 `png`) | `./rounds/04/faults/FAULT-R3-01-shared-playlist-visibility-reorder/reproduce` | [README](faults/FAULT-R3-01-shared-playlist-visibility-reorder/README.md) · [review](faults/FAULT-R3-01-shared-playlist-visibility-reorder/review.md) |
| **`FAULT-R3-02`** | [`PROP-07`](../../properties/PROP-07-multi-version-resume-watched-state-dto-parity.md) | Functional correctness | **Yes** (`mp4` + 3 `png`) | `./rounds/04/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/reproduce` | [README](faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/README.md) · [review](faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/review.md) |
| **`FAULT-R3-03`** | [`PROP-11`](../../properties/PROP-11-boxset-collection-ordered-set-persistence.md) *(emergent)* | Functional / Metadata | **Yes** (`mp4` + 3 `png`) | `./rounds/04/faults/FAULT-R3-03-boxset-displayorder-silent-reset/reproduce` | [README](faults/FAULT-R3-03-boxset-displayorder-silent-reset/README.md) · [review](faults/FAULT-R3-03-boxset-displayorder-silent-reset/review.md) |

---

## Additional Round 4 Documents

- [consolidation.md](consolidation.md) — Complete 16-report accounting ledger (10 in-scope packages + 1 merged duplicate + 5 separated security reports + disproved/narrowed/inconclusive items)
- [security-manual-review.md](security-manual-review.md) — Separate manual-review queue for the 5 security-sensitive Round 2 findings (`FAULT-06`, `FAULT-09`, `FAULT-10`, `FAULT-11`, `FAULT-12`)
- [index.html](index.html) — Self-contained offline developer review dashboard
- [lib/jf_common.py](lib/jf_common.py) & [lib/browser_capture.py](lib/browser_capture.py) — Shared zero-dependency Python 3 stdlib container lifecycle and Chrome/FFmpeg capture helpers
