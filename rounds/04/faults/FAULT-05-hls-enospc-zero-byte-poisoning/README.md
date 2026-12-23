# `FAULT-05` — Transient `ENOSPC` on `/cache/transcodes` Serves `HTTP 200` Zero-Byte or Truncated HLS Segments and Fails to Auto-Clean Passively

- **Consolidated Package ID**: `FAULT-05`
- **Original Reports**: Round 2 [`FAULT-05`](../../../../faults/FAULT-05-hls-enospc-zero-byte-200-poisoning.md), refined by Round 3 disconfirming controls [`CTRL-F05`](../../../03/rejected-hypotheses.md#8-ctrl-f05-refining-round-2-fault-05--indefinite-playsessionid-poisoning--disproved-under-explicit-cleanup--narrowed)
- **Linked Property**: [`PROP-31`](../../../../properties/PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md) (`rev 2`)
- **Category**: Reliability / Media streaming & transcode recovery
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** (both controls + all 3 failure arms including the full 70-second passive wait reproduced locally in disposable Docker)

---

## 1. What Is Wrong (Plain Language)

When transcode scratch storage (`/cache/transcodes`, often mounted on a small RAM-backed `tmpfs`) runs out of space (`ENOSPC`), FFmpeg creates the output `.ts` inode (`0` bytes) and then crashes on `write()`. Jellyfin's dynamic HLS handler does not check whether the file is non-empty or whether FFmpeg exited with a non-zero status — it returns **`HTTP 200 OK` with `0` bytes** (or a silently **truncated non-zero `.ts`** when only ~36 KiB is free).

Even after disk space is freed:
1. Retrying the same `PlaySessionId` immediately still returns **`HTTP 200` / `0` bytes** because `GetDynamicSegment` short-circuits on `File.Exists(segmentPath)`.
2. Waiting **70 seconds** (past the 60-second transcode idle kill timer) **still** returns `HTTP 200` / `0` bytes because `OnFfMpegProcessExited` sets `job.HasExited = true` without deleting partial files, and `TranscodeManager.PingTimer` immediately short-circuits on `if (job.HasExited) { job.StopKillTimer(); return; }` — so the 60-second auto-clean timer is never scheduled.

*(Round 3 precision)*: The poisoning is **not** permanently unrecoverable — calling explicit `DELETE /Videos/ActiveEncodings?deviceId=...&playSessionId=...` deletes the 0-byte `.ts` files (after a 1.5 s delay) and allows the **exact same `PlaySessionId`** to recover cleanly with valid MPEG-TS video.

---

## 2. Why a User or Developer Might Care

Many self-hosted Jellyfin operators place `/cache/transcodes` on RAM (`tmpfs`) or a constrained scratch partition. A brief space spike from concurrent streams causes HLS players to receive `HTTP 200 OK` with `0` bytes (or truncated segments), causing playback to stall or corrupt instead of triggering a normal error retry. Because the passive 60-second kill timer never fires for already-exited `ENOSPC` jobs, orphaned 0-byte segments linger until the client explicitly calls `DELETE /Videos/ActiveEncodings`, starts a new `PlaySessionId`, or the server restarts.

---

## 3. Proposed Property & Justification

- **Property (`PROP-31`, rev 2)**: *HLS Partial-File Deletion & Transcode Error Recovery*
- **Rule**: An HLS segment request whose FFmpeg write fails with `ENOSPC` must return an explicit non-2xx HTTP error (never `HTTP 200` with `0` bytes or a truncated failed segment), clean up failed partial artifacts, and recover once scratch space returns.
- **Justification**: `HTTP 200 OK` signals a complete, valid MPEG-TS media segment to players and intermediate caches; serving failed 0-byte or truncated outputs breaks client error handling and stalls playback. *(Note: `PROP-31` also proposed testing `AggregateException` in `DeletePartialStreamFiles`; `FAULT-05` specifically exercises the `ENOSPC` `200`/0-byte, truncated-segment, and `PingTimer` non-cleanup defects.)*

---

## 4. Expected vs. Observed Behaviour

| Arm | Expected Behaviour | Observed Behaviour (Jellyfin `12.4.0`, Verified Fresh) |
|---|---|---|
| **Control A — Clean transcode** | `0.ts` returns `HTTP 200` with valid H.264/AAC MPEG-TS. | **PASS**: `HTTP 200`, `139,496 B`, `ffprobe valid=True`, `['video:h264', 'audio:aac']`. |
| **Violation 1 — `0 B` free on `/cache/transcodes`** | Non-2xx error; no 0-byte segment served; recovery after freeing space. | **VIOLATION**: Under `ENOSPC`, `0.ts` returned **`HTTP 200` / `0 B`** (0-byte `.m3u8`/`.ts` left on disk). Immediate retry after freeing space (same `PlaySessionId`) still returned **`HTTP 200` / `0 B`**. |
| **Violation 2 — 70s passive wait (`CTRL-F05` Arm 2)** | 60s kill timer removes orphaned failed job artifacts so retry recovers. | **VIOLATION**: After `70 s` idle with free space restored, retry still returned **`HTTP 200` / `0 B`** (`auto_recovered=False`). |
| **Control B — Explicit `DELETE /Videos/ActiveEncodings` (`CTRL-F05` Arm 1)** | Tests whether explicit teardown clears the poisoned artifact. | **PASS**: `DELETE` returned `204`; retrying the **same `PlaySessionId`** returned `HTTP 200`, `139,496 B`, `ffprobe valid=True` (`['video:h264', 'audio:aac']`) — disproving indefinite unrecoverability when explicit cleanup runs. |
| **Violation 3 — `36 KiB` free partial truncation (`CTRL-F05` Arm 3)** | Non-2xx error on mid-segment `ENOSPC` rather than serving truncated media as `200 OK`. | **VIOLATION**: Returned **`HTTP 200`**, `36,864 B` (~74% truncated vs `139,496 B` clean; `duration=2.796 s`). |

---

## 5. Minimal Reproduction Steps

Run the single self-contained command from the repository root:

```bash
./rounds/04/faults/FAULT-05-hls-enospc-zero-byte-poisoning/reproduce
```

Optional flags:
- `--skip-passive-wait` skips the 70-second passive wait for a faster ~25 s check.
- `--out-json /tmp/fault05-summary.json` saves machine-readable JSON.

What the command does automatically:
1. Launches a disposable Jellyfin `12.4.0` container with a `2 MiB` tmpfs mounted at `/cache/transcodes` and indexes a synthetic 18-second H.264/AAC MP4.
2. Runs Control A (clean `0.ts` verified with `ffprobe`), fills `/cache/transcodes` to `0 B` free, triggers `0.ts`, frees space, retries immediately and after `70 s`, runs Control B (`DELETE /Videos/ActiveEncodings` + same-session retry), tests the `36 KiB` partial truncation arm, prints Expected vs Actual, and cleans up.

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- **Prerequisites**: Local Linux/macOS host with `docker`, `python3` (stdlib only), `ffmpeg`, and `ffprobe`. No sudo or KVM required (uses Docker container-scoped `--mount type=tmpfs`).

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Jellyfin.Api/Controllers/DynamicHlsController.cs`:
  - `GetDynamicSegment` **L1435–1542**: **L1469–1474** serves existing `segmentPath` immediately if `File.Exists(segmentPath)` without checking `Length > 0` or prior FFmpeg failure.
  - `GetSegmentResult` **L1922–1992**: **L1931–1938** & **L1954–1991** treat `transcodingJob.HasExited` as completion without checking `ExitCode == 0`, falling through to **L1994–2011** → `FileStreamResponseHelpers.GetStaticFileResult` (`Jellyfin.Api/Helpers/FileStreamResponseHelpers.cs:104–109`, returning `HTTP 200`).
- `MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs`:
  - `PingTimer` **L145–172**: **L147–151** (`if (job.HasExited) { job.StopKillTimer(); return; }`) prevents the 60 s kill timer from ever running after FFmpeg exits on `ENOSPC`.
  - `KillTranscodingJobs` **L195–217** & `KillTranscodingJob` **L219–247**: **L240** calls `DeletePartialStreamFiles(job.Path!, job.Type, 0, 1500)` (explaining why explicit `DELETE /Videos/ActiveEncodings` recovers after ~1.5 s).
  - `StartFfMpeg` **L369–534**: **L504–509** exits its wait loop as soon as the 0-byte `ffmpegTargetFile` appears while `!HasExited`, missing the subsequent non-zero FFmpeg exit.
  - `OnTranscodeEndRequest` **L611–620** & `OnFfMpegProcessExited` **L641–661**: marks `HasExited = true` without deleting failed partial files.
- `Jellyfin.Api/Controllers/HlsSegmentController.cs`:
  - `StopEncodingProcess` (`DELETE /Videos/ActiveEncodings`) **L104–114** (invokes `KillTranscodingJobs` fire-and-forget at **L111**).

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: `HTTP 200` / `0 B` under `0 B` free, `HTTP 200` / `36,864 B` truncated segment under `36 KiB` free, failure to recover after `70 s` passive wait, and full recovery after explicit `DELETE /Videos/ActiveEncodings` (after the 1.5 s `Task.Delay`) are directly observed via HTTP and `ffprobe`.
- **Inferred root cause**: `File.Exists` shortcut + unchecked `HasExited` exit code + `PingTimer`'s `if (job.HasExited)` early return directly account for all three behaviours.
- **Note on `ffprobe` for truncated MPEG-TS**: Because MPEG-TS is stream-oriented, `ffprobe` returns `rc=0` on the truncated `36,864 B` segment (`duration=2.796 s`) by decoding its leading frames; the defect is serving a truncated failed FFmpeg output as `HTTP 200` (~74% smaller than the clean `139,496 B` segment).
- **Client behaviour boundary**: Well-behaved clients that explicitly call `DELETE /Videos/ActiveEncodings` or rotate `PlaySessionId` on playback stall can recover once space is freed; passive clients or HTTP caches reusing the URL remain stuck until explicit cleanup or restart.

---

## 9. Links to Evidence & Original Reports

- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) — Full 5-arm JSON summary with `ffprobe` stream/duration metrics
  - [evidence/stdout.txt](evidence/stdout.txt) — Complete fresh-run execution transcript
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-31`](../../../../properties/PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md)
  - Round 2 Report: [`FAULT-05`](../../../../faults/FAULT-05-hls-enospc-zero-byte-200-poisoning.md) (KVM boot `3772d1b7-e1ab-42db-97ae-89190c05305f`)
  - Round 3 Controls & Audits: [`CTRL-F05` in rejected-hypotheses.md](../../../03/rejected-hypotheses.md#8-ctrl-f05-refining-round-2-fault-05--indefinite-playsessionid-poisoning--disproved-under-explicit-cleanup--narrowed) (KVM boot `d4107288-78a5-4ea7-bbe5-dcd8d56b3abb`), [openai-sol-r2-audit.md](../../../03/reviews/openai-sol-r2-audit.md), [deepseek-pro-r2-audit.md](../../../03/reviews/deepseek-pro-r2-audit.md), [gemini-auditor-r2-audit.md](../../../03/reviews/gemini-auditor-r2-audit.md), [gemini-reviewer-r3-verdict.md](../../../03/reviews/gemini-reviewer-r3-verdict.md)
