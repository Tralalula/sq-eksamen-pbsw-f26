[← Property Catalogue Index](../property-catalog.md) · [← PROP-30](PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md) · [PROP-32 →](PROP-32-dvr-recording-cancellation-non-resurrection-keepupto.md)

# `PROP-31` — HLS Partial-File Deletion Retry Resilience (`AggregateException` Bypass) & Mid-Start Transcode Cleanup

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `4/6` (Impact `2`, Strength `1`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$fault-injection`, `$rewindvm`
- **Independent origin(s)**: [RESEARCHER-06-P07 (Google Gemini research subagent #2)](../discovery/submissions/researcher-06.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-31
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Fault recovery & resource cleanup in FFmpeg transcoding / dynamic HLS pipelines
provenance:
  independent_origins:
    - RESEARCHER-06-P07 (Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 refocused per critic-openai-b onto the sharpest, most source-certain defect first:
    `DeleteHlsPartialStreamFiles` wraps transient `IOException`s in `AggregateException`, bypassing
    `DeletePartialStreamFiles`'s `catch (IOException)` retry loop and leaking segment files on disk;
    kept mid-start cancellation/Stop-Dispose race cleanup as a secondary bounded check.
source_evidence:
  - MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs :: DeletePartialStreamFiles, DeleteHlsPartialStreamFiles (L301-319) — wraps IOExceptions into AggregateException, bypassing the outer IOException retry loop
  - MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs :: StartFfMpeg (L438-514) — registers job via OnTranscodeBeginning BEFORE log creation/process start; file-wait loop cancellation path
  - MediaBrowser.MediaEncoding/Transcoding/TranscodingJob.cs :: Stop (L296-323), Dispose (L330-341) — Dispose nulls `Process` without taking `_processLock` held by Stop
expectation: >
  (1) HLS Partial-File Deletion Retry (Primary): When `TranscodeManager.DeletePartialStreamFiles`
  deletes HLS segment artifacts and one or more segment files transiently fail deletion with
  `IOException` (e.g., brief antivirus/reader lock) on attempt 1..k (k < retry limit) before
  becoming deletable, the retry loop MUST retry and delete ALL partial HLS segment files — NEVER
  aborting retries early because `DeleteHlsPartialStreamFiles` wrapped `IOException` inside
  `AggregateException`.
  (2) Mid-Start Failure / Cancellation Cleanup (Secondary): If `StartFfMpeg` fails during log
  creation (e.g., ENOSPC on `LogDirectoryPath`) or is cancelled during startup wait, no orphan
  `ffmpeg` process or phantom `_activeTranscodingJobs` entry may remain after teardown settles,
  and concurrent `Stop()` vs `Exited`/`Dispose()` MUST NOT throw `NullReferenceException`.
basis: inferred
alternative: >
  For Part (2), active HLS transcode jobs intentionally stay alive for a kill-timer grace period
  during normal playback; therefore Part (2) applies strictly to failed/cancelled startup paths.
  For Part (1), `DeletePartialStreamFiles` explicitly implements a retry loop for `IOException`,
  so bypassing that retry loop via `AggregateException` is unambiguously unintended.
priority_and_reason: >
  High operational impact (4/6 due to I/O fault injection / process harness). Leaked HLS segments
  silently fill transcode temp disks (often small RAM/tmpfs mounts), crashing all server playback.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [fault-injection, rewindvm]
preconditions: >
  TranscodeManager with controllable filesystem/deletion fault hook (or temporary file lock on one
  HLS `.ts`/`.mp4` segment) and disposable transcode directory.
generator: >
  (1) Seed 3..10 HLS segment files; inject transient `IOException` on attempt 1 (and attempt 1..2)
      for 1 or 2 files, succeeding on next attempt; invoke `DeletePartialStreamFiles` with HLS path;
  (2) Inject log-creation failure or cancellation token during `StartFfMpeg` and concurrent
      `Stop()`/`Dispose()` bursts.
input_partitions:
  - "Single HLS segment throws transient IOException on attempt 1, succeeds on attempt 2"
  - "Multiple HLS segments throw transient IOException on attempt 1, succeed on attempt 2"
  - "Control: progressive single-file stream throws transient IOException on attempt 1 (retries & deletes)"
  - "StartFfMpeg fails on log stream creation (ENOSPC) or cancels mid-wait"
trigger_evidence: >
  Attempt 1 deletion threw `IOException` on target segment file (logged/counted by fault hook),
  and fault cleared before retry budget expired.
oracle: >
  - Primary: After `DeletePartialStreamFiles` completes, 0 target HLS segment files remain on disk
    AND retry count >= 2 was observed on the transiently locked file.
  - Secondary: 0 orphan ffmpeg processes, 0 leaked active jobs for the failed PlaySessionId, and
    0 `NullReferenceException` from concurrent `Stop()`/`Dispose()`.
smallest_plausible_counterexample: >
  (Hypothetical) HLS job stops with segments `[s0.ts, s1.ts]`. `s1.ts` throws transient `IOException`
  on attempt 1. `DeleteHlsPartialStreamFiles` wraps it in `AggregateException`; `DeletePartialStreamFiles`
  catches only `IOException`, logs error, does NOT retry, and leaves `s1.ts` leaked on disk forever.
positive_control: >
  Current `DeleteHlsPartialStreamFiles` wrapping `IOException` in `AggregateException` fails the
  single-transient-IOException HLS partition while the progressive control passes.
negative_control: >
  Unwrapping/retrying `IOException` (or retrying per-file inside `DeleteHlsPartialStreamFiles`)
  deletes all segments on attempt 2; oracle accepts.
intervention: >
  Deterministic transient `IOException` injection on segment file deletion (or FUSE/mock IFileSystem)
  paired with matched clean deletion control.
disconfirming_test: >
  Invoke `DeletePartialStreamFiles` on a 2-segment HLS directory where segment 2 throws `IOException`
  once, and check whether segment 2 is deleted on retry.
exclusion_criteria: >
  Exclude persistent unrecoverable I/O errors exceeding the retry count; exclude active non-failed
  HLS playback jobs within their kill-timer grace window.
reproduction: >
  Unit/fault-injection harness targeting `TranscodeManager.DeletePartialStreamFiles` + `TranscodingJob`.
results: []
review: pending
```
