[← Property Catalogue Index](../property-catalog.md) · [← PROP-27](PROP-27-parental-control-sql-vs-visibility-leak-prevention.md) · [PROP-29 →](PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md)

# `PROP-28` — Live Stream Consumer Reference-Count Conservation Across Idle Reap, Logout & Shared Close

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `4/6` (Impact `2`, Strength `1`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$hegel`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-04-P03 (Google Gemini research subagent #1)](../discovery/submissions/researcher-04.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-28
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Scarce hardware/tuner resource conservation across session lifecycle & Live TV stream sharing
provenance:
  independent_origins:
    - RESEARCHER-04-P03 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 split per critic-openai-a: elevated the deterministic session-exit leak bug
    (`CheckForIdlePlayback` omitting `LiveStreamId` and `ReportSessionEnded` not closing
    `session.PlayState.LiveStreamId`) as the primary rule, while marking `POST /LiveStreams/Close`
    + `OnPlaybackStopped` double-decrement idempotency as a secondary check/product decision, and
    required asserting exact fake `ILiveStream.Close()` identity and count.
source_evidence:
  - Emby.Server.Implementations/Session/SessionManager.cs :: CloseIfNeededAsync (L308-322), CloseLiveStreamIfNeededAsync (L325-362), ReportSessionEnded (L365-378 — does not close live stream), CheckForIdlePlayback (L639-676 — constructs PlaybackStopInfo WITHOUT LiveStreamId), OnPlaybackStart (L794-800), OnPlaybackStopped (L1073-1085, L1151-1154)
  - Emby.Server.Implementations/Library/MediaSourceManager.cs :: OpenLiveStreamInternal (L645-708), CloseLiveStream (L1007-1029)
  - Jellyfin.Api/Controllers/MediaInfoController.cs :: CloseLiveStream (L315-321)
expectation: >
  Given one or more sessions consuming a MediaSourceManager live stream L (tracked by fake
  `ILiveStream` with exact stream identity and Close() call counter):
  (1) Zero Tuner Leaks on Session Exit (Primary): Whenever every playback session playing L exits
  via normal `OnPlaybackStopped`, negative-PositionTicks `OnPlaybackStopped`, WebSocket disconnect
  (`CloseIfNeededAsync`), explicit Logout (`ReportSessionEnded`), or idle playback reaping
  (`CheckForIdlePlayback`), L's `ConsumerCount` MUST drop to 0, `L.Close()` MUST be invoked
  exactly once, and `MediaSourceManager.GetLiveStreamInfo(L)` MUST become null.
  (2) No Premature Over-Decrement on Shared Streams (Secondary): When N >= 2 consumers share L
  (`EnableStreamSharing == true`), one consumer ending via `POST /LiveStreams/Close` followed by
  `POST /Sessions/Playing/Stopped` MUST NOT decrement `ConsumerCount` twice or close L while
  another consumer remains active.
basis: inferred
alternative: >
  `POST /LiveStreams/Close` may be intended as an unconditional low-level close primitive rather
  than idempotent with `OnPlaybackStopped` (Part 2). However, leaking tuners forever on idle
  timeout or user logout (Part 1) contradicts SessionManager's explicit comment at L1076
  ("Ensure live stream is cleaned up before throwing, to prevent tuner resource leaks").
priority_and_reason: >
  High operational impact (4/6 due to multi-component LiveTV/Session harness setup). Hardware/IPTV
  tuners typically have 1–4 slots; leaking ConsumerCount on idle timeout exhausts all tuners until
  server restart.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  MediaSourceManager wired to SessionManager and fake `IMediaSourceProvider` returning trackable
  `ILiveStream` instances (both exclusive and `EnableStreamSharing=true`) recording identity,
  `ConsumerCount`, and `Close()` invocation count.
generator: >
  Generate 1..3 consumer histories opening L, calling `OnPlaybackStart(LiveStreamId=L)`, and
  terminating via {NormalStop, NegTicksStop, IdleReap(CheckForIdlePlayback), WebSocketDisconnect,
  Logout(ReportSessionEnded), DirectCloseThenStop}.
input_partitions:
  - "Single session opens L -> goes idle > 5 min -> CheckForIdlePlayback reaps session"
  - "Single session opens L -> POST /Sessions/Logout -> ReportSessionEnded fires"
  - "Two shared consumers on L (ConsumerCount=2) -> Consumer 1 calls DirectClose + OnPlaybackStopped (secondary)"
  - "Control: single session disconnects WebSocket via CloseIfNeededAsync (must close once)"
trigger_evidence: >
  `MediaSourceManager.GetLiveStreamInfo(L)` existed with expected `ConsumerCount` before
  termination, and the target exit path executed on the session.
oracle: >
  Let `A(t)` be active non-terminated consumers of L in the reference model:
  - While `A(t) > 0`: `GetLiveStreamInfo(L) != null`, `ConsumerCount == A(t)`, `L.CloseCount == 0`.
  - When `A(t) == 0`: `GetLiveStreamInfo(L) == null` and `L.CloseCount == 1` on the exact stream L.
smallest_plausible_counterexample: >
  (Hypothetical) Session A opens L (`ConsumerCount=1`), reports `OnPlaybackStart(LiveStreamId=L)`,
  then stalls > 5 min. `CheckForIdlePlayback` creates `PlaybackStopInfo` omitting `LiveStreamId` ->
  `OnPlaybackStopped` clears PlayState without closing L -> `A(t) == 0` yet `L.CloseCount == 0`
  and `ConsumerCount == 1` forever.
positive_control: >
  Current `CheckForIdlePlayback` and `ReportSessionEnded` leaving `GetLiveStreamInfo(L) != null`
  must be flagged.
negative_control: >
  Two shared sessions terminating via `OnPlaybackStopped` and `CloseIfNeededAsync` respectively
  yield `ConsumerCount 2 -> 1 -> 0` and `CloseCount == 1`; oracle accepts.
disconfirming_test: >
  Compare all four exit paths (`OnPlaybackStopped`, `CloseIfNeededAsync`, `ReportSessionEnded`,
  `CheckForIdlePlayback`) on identical single-consumer fake `ILiveStream` fixtures.
exclusion_criteria: >
  Exclude upstream tuner/origin EOF crashes unrelated to consumer teardown.
reproduction: >
  In-process MediaSourceManager + SessionManager harness invoking `CheckForIdlePlayback` and
  `ReportSessionEnded` deterministically.
bounded_progress:
  clock: "Server UTC clock (accelerated or direct CheckForIdlePlayback invocation)."
  start: "LastPlaybackCheckIn timestamp."
  deadline: "Idle threshold (5 min) + one sweep (5 min) = 10 min live (immediate in deterministic harness)."
  cancellation: "Fresh non-automated playback progress or explicit OnPlaybackStopped."
  timeout_verdict: "If session reaped (NowPlayingItem == null) yet L remains open with CloseCount == 0, classify as VIOLATION."
results: []
review: pending
```
