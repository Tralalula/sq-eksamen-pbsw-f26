# `FAULT-05` — Transient `ENOSPC` on `/cache/transcodes` Causes Silent `HTTP 200` Zero-Byte HLS Segment Poisoning That Persists After Space Recovery

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-05`
- **Linked property**: [`PROP-31`](../properties/PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md) (`rev 2`)
- **Severity / User Impact**: **High** — During transient `ENOSPC` on transcode scratch storage (commonly a small RAM/tmpfs mount), Jellyfin serves `HTTP 200 OK` with **0 bytes** instead of an error AND leaves a poisoned 0-byte `.ts` segment on disk so that retrying the same `PlaySessionId` continues returning `HTTP 200` with `0` bytes indefinitely even after disk space is freed.
- **Expected behaviour**: An HLS segment request whose FFmpeg write fails with `ENOSPC` must return an HTTP `5xx` error (never `200 OK` with `0` bytes), clean up any 0-byte partial artifact, and succeed with valid media bytes once space is restored.
- **Basis**: Inferred streaming reliability contract (`DynamicHlsController.GetDynamicSegment` returns existing segment files on disk without rejecting 0-byte failed/truncated outputs).
- **Competing interpretation**: None. Serving a `0`-byte `200 OK` MPEG-TS segment permanently breaks HLS players (which cache/accept `200` and stall decoding) and blocks session recovery after space is reclaimed.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `3772d1b7-e1ab-42db-97ae-89190c05305f`, `/nix/store/mgsyj3f29anfxc6d447py3y0svm8z6wi-sq-guest`)

## Minimal Reproduction

1. Mount a `256 KiB` tmpfs on `/cache/transcodes` (`mount -t tmpfs -o size=256k tmpfs /trial/hls1b/cache/transcodes`) and boot Jellyfin `12.4.0` with an indexed H.264/AAC MP4 episode (`Beacon S01E01.mp4`).
2. Fetch `GET /Videos/{epId}/main.m3u8?MediaSourceId={epId}&VideoCodec=h264&AudioCodec=aac&VideoBitrate=100000&AudioBitrate=64000&PlaySessionId=hls-enospc-1&SegmentContainer=ts&TranscodingMaxAudioChannels=2&api_key={token}` (`HTTP 200`) and parse the exact first segment URL (`hls1/main/0.ts?...`).
3. Fill `/cache/transcodes/.fill` to `0` bytes free (`256 KiB`).
4. Request the parsed segment URL (`PlaySessionId=hls-enospc-1`).
5. Delete `/cache/transcodes/.fill` (restoring `256 KiB` free space).
6. Retry the **same** segment URL (`PlaySessionId=hls-enospc-1`), and separately request the same URL with a fresh `PlaySessionId=hls-enospc-2` (control).

## Trigger Evidence, Observations & Independent Oracle

- **Under `ENOSPC` (`PlaySessionId=hls-enospc-1`)**:
  - `GET /Videos/.../hls1/main/0.ts?...` returned **`HTTP 200`** with **`0` bytes** (`seg_under_enospc_status: 200`, `seg_under_enospc_len: 0`).
  - Leftover files in `/cache/transcodes`: `9f15b87c93447465335cc13613f61398.m3u8` and 0-byte `9f15b87c93447465335cc13613f613980.ts`.
- **After freeing space (same `PlaySessionId=hls-enospc-1`)**:
  - Retrying the identical URL STILL returned **`HTTP 200`** with **`0` bytes** (`retry_same_session_status: 200`, `retry_same_session_bytes: 0`) — poisoned segment never regenerated!
- **Control (fresh `PlaySessionId=hls-enospc-2` after freeing space)**:
  - Returned **`HTTP 200`** with **`212,252` bytes** of valid MPEG-TS video (`FFmpeg exited with code 0`).
- **Additional `tc netem` + `Toxiproxy` HLS observation (`9076e69d-c7ec-4f70-ba33-1e8cc3e85f18`)**: Cutting 4 HLS segment downloads mid-transfer via Toxiproxy `limit_data: 2048` under `tc netem` (`100ms +/-50ms, 12% loss, 1% corrupt, 10% reorder`) caused `IncompleteRead(1783 bytes read, 262921 more expected)` and left `12` partial `.m3u8`/`.ts` files in `/cache/transcodes` after network recovery.

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `3772d1b7-e1ab-42db-97ae-89190c05305f` | `ENOSPC` on `/cache/transcodes` (`0 B` free) | `PlaySessionId=hls-enospc-1` | Yes (0-byte `.ts` created under `ENOSPC`) | **`HTTP 200`, `0` bytes** | **VIOLATION** | `campaign1b_dmflakey_backup_hls.json` (`exp_hls_enospc_real_segment`) |
| `3772d1b7-e1ab-42db-97ae-89190c05305f` | Post-recovery retry (same session, space freed) | `PlaySessionId=hls-enospc-1` | Yes (space freed) | **`HTTP 200`, `0` bytes** (persistent poison) | **VIOLATION** | `campaign1b_dmflakey_backup_hls.json` |
| `3772d1b7-e1ab-42db-97ae-89190c05305f` | Control (fresh session after space freed) | `PlaySessionId=hls-enospc-2` | Yes | `HTTP 200`, `212,252` bytes | **Qualified Pass (Control)** | `campaign1b_dmflakey_backup_hls.json` |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
