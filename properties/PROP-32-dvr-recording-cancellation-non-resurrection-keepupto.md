[← Property Catalogue Index](../property-catalog.md) · [← PROP-31](PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md)

# `PROP-32` — DVR Recording Pre-Start Cancellation, Timer Non-Resurrection & `KeepUpTo` Failure-Retention Floor

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `4/6` (Impact `2`, Strength `1`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$hegel`, `$fault-injection`
- **Independent origin(s)**: [RESEARCHER-04-P07 (Google Gemini research subagent #1)](../discovery/submissions/researcher-04.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-32
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time DVR timer lifecycle integrity & failure-safe recording retention
provenance:
  independent_origins:
    - RESEARCHER-04-P07 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 refined per critic-openai-a: removed hard-coded `.ts` extension assumption (uses actual
    pre-existing non-empty recording paths from timers/library), elevated pre-start cancellation
    (`CancellationToken.None` in `RecordStream`) and standalone timer non-resurrection as the
    strongest claims, and marked `KeepUpTo` eager-deletion tradeoff as a product decision.
source_evidence:
  - src/Jellyfin.LiveTv/DefaultLiveTvService.cs :: CancelSeriesTimerAsync (L147-165), CancelTimerInternal (L168-188)
  - src/Jellyfin.LiveTv/Recordings/RecordingsManager.cs :: CancelRecording (L294-300), RecordStream (L309-330 uses CancellationToken.None in pre-start metadata/media open; L349-362 OnStarted invokes EnforceKeepUpTo; L375-379 maps OperationCanceledException to Completed; L414-423 re-inserts timer via AddOrUpdate if file exists), EnforceKeepUpTo (L653-727)
  - src/Jellyfin.LiveTv/Recordings/DirectRecorder.cs (L49-60, L91-95) — calls `onStarted()` immediately after creating empty output file before copying media bytes
expectation: >
  Given a DVR recording managed by `DefaultLiveTvService`, `TimerManager`, and `RecordingsManager`:
  (1) Pre-Start Cancellation Responsiveness: Cancelling a timer via `CancelTimerAsync` BEFORE
  `OnStarted` executes MUST abort recording startup rather than ignoring cancellation via
  `CancellationToken.None` during metadata/media-open calls and launching a recording anyway.
  (2) Cancelled Standalone Timer Non-Resurrection: When a user explicitly cancels an active
  standalone timer T (which `CancelTimerInternal` deletes from `TimerManager`), the unwinding
  `RecordStream` cleanup MUST NOT silently re-insert T back into `TimerManager` as `Completed`
  contrary to user cancellation (unless partial-recording retention is explicitly modeled distinctly
  from active/resurrected timers).
  (3) `KeepUpTo` Failure-Retention Floor (Product-Protective): When a series timer has `KeepUpTo = K >= 1`
  and K valid non-empty prior recordings exist, if a new recording fails with 0 valid bytes written
  (e.g., tuner/stream failure immediately after file creation), `EnforceKeepUpTo` MUST NOT have
  already permanently deleted one of the K prior valid recordings, leaving `< K` valid recordings.
basis: inferred
alternative: >
  For (2), keeping a partial recording playable as a completed entry may be intentional UX, though
  re-inserting a deleted standalone timer as `Completed` contradicts `CancelTimerInternal`'s
  deletion. For (3), eager deletion in `OnStarted` may be an intentional low-disk-space strategy
  (tracked in Open Product Questions). Part (1) (`CancellationToken.None` ignoring cancellation)
  has no legitimate defense.
priority_and_reason: >
  High user-data impact (4/6 due to DVR recorder/timer fixture complexity and product-decision
  nuance on Parts 2–3). Failing DVR recordings silently delete older good episodes under `KeepUpTo=1`.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [hegel, fault-injection]
preconditions: >
  DefaultLiveTvService + TimerManager + RecordingsManager wired to a controllable fake recorder /
  media source (allowing deterministic pre-start stall, partial-bytes write + cancel, or
  0-byte-file-then-fail).
generator: >
  Three targeted scenarios:
  (1) Stall media-open pre-start -> call CancelTimerAsync -> release media-open;
  (2) Start standalone recording writing >0 bytes -> call CancelTimerAsync -> await RecordStream;
  (3) Series with `KeepUpTo = K in {1, 2}` and K valid non-empty recordings on disk -> trigger new
      recording that creates output file, invokes `onStarted()`, then throws stream error (0 bytes).
input_partitions:
  - "Pre-start cancel during RecordStream metadata/stream open"
  - "Mid-recording cancel of standalone timer after >0 bytes written"
  - "KeepUpTo=1 with 1 valid old recording -> new recording fails immediately after onStarted (0 bytes)"
  - "Control: KeepUpTo=1 with 1 valid old recording -> new recording succeeds with valid bytes (old pruned, count stays 1)"
trigger_evidence: >
  (1) CancelTimerAsync returned before OnStarted; (2) CancelTimerInternal deleted timer while
  RecordStream was in-flight; (3) Fake recorder invoked `onStarted()` then threw with 0 bytes copied.
oracle: >
  - (1) No output media recording starts / `OnStarted` call count == 0 after pre-start cancel.
  - (2) Cancelled standalone timer T is NOT resurrected as an unexpected `Completed` timer contradicting deletion.
  - (3) After failed 0-byte recording, count of pre-existing valid non-empty recording files (any
        extension tracked by timers/library) MUST still be `>= K`.
smallest_plausible_counterexample: >
  (Hypothetical) Series has `KeepUpTo=1` and valid `Ep01.ts` (500 MB). `Ep02` starts: `DirectRecorder`
  creates 0-byte `Ep02.ts`, calls `onStarted()` -> `EnforceKeepUpTo` immediately deletes `Ep01.ts` ->
  tuner stream fails with 0 bytes copied -> user now has 0 valid episodes instead of 1.
positive_control: >
  Current `DirectRecorder` calling `onStarted()` before copying bytes + `EnforceKeepUpTo` deleting
  prior recording on startup must fail Part (3) when stream errors immediately.
negative_control: >
  Deferring `EnforceKeepUpTo` until recording completes with >0 bytes preserves `Ep01` on failure
  and prunes `Ep01` on success; oracle accepts.
intervention: >
  Inject deterministic stream-copy exception right after `onStarted()` in fake recorder, paired
  with clean successful recording control.
disconfirming_test: >
  Run the 3 deterministic scenarios in a RecordingsManager unit harness using a fake IRecorder.
exclusion_criteria: >
  Exclude recordings that legitimately complete with valid media bytes (where `KeepUpTo` pruning
  of the oldest recording IS expected).
reproduction: >
  Unit/fault harness over `RecordingsManager`, `TimerManager`, and fake `IRecorder`.
results: []
review: pending
```
