# Independent Property Discovery — Jellyfin Server 12.4.0

**Researcher:** researcher-03  
**Target revision:** 83d0d0e7f76e23e2e085c8ff67d28b772d35967d  
**Perspective:** Media pipelines, streaming, transcoding/HLS, seeking/byte-ranges, media naming/parsing, subtitles, Trickplay, image caching & resource cleanup  
**Campaign:** jf12.4-r1-2026-12-20  

All proposals below are grounded in files actually read inside this packet. `results` is left empty and `review` is `pending`, per discovery-stage rules.

---

## RESEARCHER-03-P01 — HLS VOD main-playlist segment timeline conserves total runtime exactly

```yaml
id: RESEARCHER-03-P01
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipelines, streaming, transcoding/HLS, seeking/byte-ranges
source_evidence:
  - path: target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs
    symbol: DynamicHlsPlaylistGenerator.ComputeEqualLengthSegments
    lines: "188-213"
  - path: target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs
    symbol: DynamicHlsPlaylistGenerator.CreateMainPlaylist
    lines: "34-107"
  - path: target/tests/Jellyfin.MediaEncoding.Hls.Tests/Playlist/DynamicHlsPlaylistGeneratorTests.cs
    symbol: ComputeEqualLengthSegments_Valid_Success_Data
    lines: "63-75"
expectation: >
  When CreateMainPlaylist takes the equal-length path (i.e., video is not remuxing,
  MediaSourceId is null, or keyframe extraction is disallowed/fails), the generated
  VOD main playlist's per-segment `actualSegmentLengthTicks` values, parsed out of the
  emitted `&actualSegmentLengthTicks=` query parameters in segment URIs, sum exactly
  to the input `request.TotalRuntimeTicks`. Equivalently, the final segment's
  `runtimeTicks + actualSegmentLengthTicks` equals `request.TotalRuntimeTicks`.
  Additionally `runtimeTicks` values are strictly increasing and the first is 0.
basis: inferred
alternative: >
  A legitimate failure-looking observation could arise from the fractional-framerate
  adjustment in DynamicHlsController.GetVariantPlaylistInternal: it deliberately
  changes the desired segment length before calling the generator, so if the oracle
  compared against the original `DesiredSegmentLengthMs` rather than the emitted
  tick sum, it would reject valid output. The disconfirming test below excludes that
  case by using only the equal-length path with an integer target framerate, or by
  directly invoking CreateMainPlaylist with a plain request.
priority_and_reason: >
  Clients use `actualSegmentLengthTicks` for segment-by-segment seek bookkeeping.
  A first/last segment whose length ticks do not total the stream runtime would
  desynchronize `runtimeTicks` after the final segment and break resume-on-final-segment
  logic. The property is falsifiable with a small generated playlist.
preconditions: >
  The equal-length path is selected (no remuxing metadata extraction succeeds, or
  request has no MediaSourceId), DesiredSegmentLengthMs > 0, TotalRuntimeTicks > 0.
generator: >
  Build a CreateMainPlaylistRequest with TotalRuntimeTicks drawn from boundary sets
  (1 tick, one second, one segment minus 1 tick, one segment exactly, one segment
  plus 1 tick, many whole segments). Generate DesiredSegmentLengthMs as small,
  medium, and large relative to total runtime. Keep SegmentContainer as "ts" to use
  the equal-length path and an ordinary EndpointPrefix/QueryString.
input_partitions:
  - purpose: ordinary traffic (whole segments only)
    exposure: plan to run ~40 cases
  - purpose: remainder segment present (runtime not divisible by segment length)
    exposure: ~40 cases
  - purpose: degenerate boundaries (single-tick runtime, 2x segment length, exact segment)
    exposure: ~10 cases
trigger_evidence: >
  Parsing the returned playlist must produce segment URIs with the query parameter
  name `actualSegmentLengthTicks`. The number of parsed segment URIs equals the
  expected segment count computed from the formula in ComputeEqualLengthSegments.
  This proves the segment-emitting loop executed and the emitted URI parameters,
  not just an internal list, were observed.
oracle: >
  Observation point: the string returned by
  `DynamicHlsPlaylistGenerator.CreateMainPlaylist` (public method, called by
  Jellyfin.Api DynamicHlsController.GetVariantPlaylistInternal). Independent rule:
  parse all `actualSegmentLengthTicks=` values and all `runtimeTicks=` values from
  the generated segment URIs. Verify first runtimeTicks == 0, each runtimeTicks
  equals the previous runtimeTicks plus the previous actualSegmentLengthTicks, and
  the final runtimeTicks + final actualSegmentLengthTicks == input TotalRuntimeTicks,
  with integer tick arithmetic. Tolerance: 0 ticks.
smallest_plausible_counterexample:
  label: hypothetical
  detail: >
    A request with TotalRuntimeTicks = 1000 and DesiredSegmentLengthMs = 600000
    returns a playlist whose only `actualSegmentLengthTicks` is 900, so the sum is
    900 rather than 1000. This could occur if the generator used milliseconds
    truncation rather than tick arithmetic for the final remainder.
positive_control: >
  A deliberately broken generator that drops one tick from the final
  `actualSegmentLengthTicks` query parameter must be rejected by the oracle (sum
  mismatch). This confirms the oracle can detect the target defect and is not
  trivially passing on any output.
negative_control: >
  The existing unit-test case (DesiredSegmentLengthMs=6000,
  TotalRuntimeTicks=MsToTicks(20123), segments=[6,6,6,2.123]) is marked correct:
  the emitted tick sum must equal MsToTicks(20123). A correct implementation must be
  accepted.
intervention: optional
disconfirming_test: >
  Directly call ComputeEqualLengthSegments with the same inputs and verify the
  returned segment seconds match the deltas of the parsed runtimeTicks/actualSegmentLengthTicks.
  If they match, the timeline contradiction is real; if they differ only after the
  fractional-framerate adjustment, reclassify as an excluded-call case rather than
  a violation.
exclusion_criteria: >
  Exclude runs where the request would take the keyframe-derived path, where
  DesiredSegmentLengthMs or TotalRuntimeTicks is non-positive (existing
  InvalidOperationException), and where the playlist string does not contain both
  `runtimeTicks` and `actualSegmentLengthTicks` for every segment (can't verify the
  timeline; mark inconclusive rather than passing).
reproduction: >
  Construct a CreateMainPlaylistRequest with MediaSourceId null, IsRemuxingVideo false,
  SegmentContainer "ts", DesiredSegmentLengthMs 6000, TotalRuntimeTicks for 20123 ms.
  Invoke CreateMainPlaylist. Parse the returned playlist segment queries.
results: []
review: pending
```

---

## RESEARCHER-03-P02 — Keyframe-based segmentation must yield positive segments whose boundaries are non-decreasing and whose tick sum equals effective duration

```yaml
id: RESEARCHER-03-P02
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipelines, streaming, transcoding/HLS
source_evidence:
  - path: target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs
    symbol: DynamicHlsPlaylistGenerator.ComputeSegments
    lines: "155-186"
  - path: target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs
    symbol: DynamicHlsPlaylistGenerator.TryExtractKeyframes
    lines: "109-131"
  - path: target/src/Jellyfin.MediaEncoding.Keyframes/KeyframeData.cs
    symbol: KeyframeData
    lines: "15-29"
  - path: target/tests/Jellyfin.MediaEncoding.Hls.Tests/Playlist/DynamicHlsPlaylistGeneratorTests.cs
    symbol: ComputeSegments_Valid_Success_Data
    lines: "77-104"
expectation: >
  For any KeyframeData and positive desiredSegmentLengthMs, ComputeSegments returns
  a non-empty list of strictly positive segment lengths when TotalDuration (or the
  clamped effective duration) is positive. The corresponding cumulative cut points
  are strictly increasing, and the sum of the returned segment lengths, converted
  with the same tick arithmetic used by the generator, equals the effective total
  duration. The effective duration is max(TotalDuration, last keyframe tick), which
  the function applies when TotalDuration is zero or less than the final keyframe.
basis: inferred
alternative: >
  If an ffprobe/Matroska extractor reports zero or missing duration, the clamp in
  ComputeSegments intentionally substitutes the last keyframe. An oracle that compared
  against raw TotalDuration would mark this legitimate clamp as a failure. The rule
  is therefore stated over the effective duration, and the zero-duration case is
  specifically separated.
priority_and_reason: >
  Remuxing HLS uses these segments to build a VOD playlist. A dropped, zero, or
  negative segment at the end of a keyframe track can corrupt seek positions and,
  when duration is missing, turn a valid file into a zero-length playlist. This is
  non-obvious because keyframe input can omit a final zero keyframe or start at a
  non-zero cue time.
preconditions: >
  KeyframeData constructed directly (pathological and realistic): empty keyframe
  list, single-keyframe list, keyframes containing 0, keyframes lacking 0, keyframe
  ticks equal to TotalDuration, TotalDuration 0, TotalDuration < last keyframe.
generator: >
  Draw small synthetic KeyframeData objects from the partitions below. Compute the
  effective duration independently, then invoke ComputeSegments and compare the tick
  sum after applying Convert.ToInt64(seconds * TicksPerSecond) to every returned
  element.
input_partitions:
  - purpose: standard ordered keyframes starting at 0
    exposure: ~5 cases
  - purpose: keyframes that do not start at 0 and have a remainder after the last keyframe
    exposure: ~5 cases
  - purpose: exact coincidence of keyframes and cut times
    exposure: ~5 cases
  - purpose: zero or missing duration with last keyframe overshoot
    exposure: ~5 cases
  - purpose: empty keyframe list (whole-duration single segment)
    exposure: ~3 cases
trigger_evidence: >
  The returned list is non-empty and the observed segment count matches the
  independent boundary simulation. If the list is empty for a positive effective
  duration, the trigger is reached and the rule is violated. If the input made an
  effective duration zero, mark the case excluded (ComputeSegments returns empty).
oracle: >
  Observation point: static method ComputeSegments. Independent rule: from the input
  KeyframeData, compute effectiveDuration = TotalDuration > 0
  ? TotalDuration
  : (TotalDuration < lastKeyframe ? lastKeyframe : 0). If effectiveDuration > 0,
  require the returned doubles converted to ticks to sum to effectiveDuration plus
  or minus one tick (rounding headroom from ToInt64 conversion), require every
  element > 0, and require the cumulative boundaries to be non-decreasing.
smallest_plausible_counterexample:
  label: hypothetical
  detail: >
    keyframeTicks = [MsToTicks(10000)] and totalDuration = 0 with
    desiredSegmentLengthMs = 10000 currently clamps to effective duration 10 s and
    yields [10.0]. A regression that returns an empty list or [0.0] would violate
    the rule while still compiling.
positive_control: >
  A deliberately wrong version that subtracts 1 tick from the final segment length
  must be rejected by the tick-sum oracle.
negative_control: >
  The existing test `ComputeSegments_ZeroDurationOvershoot_ClampsToDuration`
  (KeyframeData(0, [MsToTicks(10000)]), desired 6000, expected [10.0]) must be
  accepted.
intervention: optional
disconfirming_test: >
  For a given violating case, recompute the exact expected segment boundaries from
  the input keyframes with an independent script and confirm a materially different
  segment count or length set. If the observed output equals the independent model,
  the original expectation is wrong rather than the implementation.
exclusion_criteria: >
  Exclude inputs where effectiveDuration <= 0 and where desiredSegmentLengthMs <= 0
  (not meaningful for ComputeSegments). Exclude generated cases where the input
  keyframe list is not sorted ascending, because extractors promise sorted cue times;
  sort before invoking if naturally drawn from an unsorted set.
reproduction: >
  Call DynamicHlsPlaylistGenerator.ComputeSegments(new KeyframeData(MsToTicks(0), new[]
  { MsToTicks(10000) }), 6000). Expected [10.0].
results: []
review: pending
```

---

## RESEARCHER-03-P03 — Subtitle delivery method `Encode` must suppress external subtitle entry in HLS master playlist

```yaml
id: RESEARCHER-03-P03
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipelines, streaming, transcoding/HLS, subtitles
source_evidence:
  - path: target/Jellyfin.Api/Helpers/DynamicHlsHelper.cs
    symbol: DynamicHlsHelper.GetMasterPlaylistInternal
    lines: "192-210"
  - path: target/Jellyfin.Api/Helpers/DynamicHlsHelper.cs
    symbol: DynamicHlsHelper.AddSubtitles
    lines: "675-711"
  - path: target/Jellyfin.Api/Helpers/DynamicHlsHelper.cs
    symbol: DynamicHlsHelper.AppendPlaylist
    lines: "363-368"
expectation: >
  In a master HLS playlist, when a subtitle stream is selected and
  SubtitleDeliveryMethod is Encode (burn-in), no `#EXT-X-MEDIA:TYPE=SUBTITLES` line
  may be emitted for that subscription, even when text subtitle streams exist and
  `EnableSubtitlesInManifest` is true. The presence of a burned-in subtitle stream
  must produce exactly one delivery path: rendered video packets, not also an
  external `subs` group referenced by the stream variants.
basis: documented
alternative: >
  A benign implementation could still emit the subtitle MEDIA entry but omit the
  `SUBTITLES` attribute on variants when the selected stream is burned in, giving an
  unused orphan entry. Under the current code path the group is cleared before
  AddSubtitles is called, so an observed orphan MEDIA line is a legitimate
  failure of the documented intent, not an alternative interpretation.
priority_and_reason: >
  Users watching with forced burn-in subtitles (e.g. graphical subtitles that cannot
  be converted to WebVTT) would receive duplicate subtitle tracks or a dangling
  group in clients that read the MEDIA section independently of the STREAM-INF
  attributes. The invariant spans the subtitle-group selection and the variant
  builder.
preconditions: >
  HttpContext exists and is a GET (not HEAD). state.MediaSource has at least one
  IsTextSubtitleStream. state.SubtitleStream is non-null. SubtitleDeliveryMethod is
  Encode. VideoRequest.EnableSubtitlesInManifest is true.
generator: >
  Build a StreamState (or call the private method indirectly) with two text subtitle
  streams and one selected subtitle stream, method Encode. Vary EnableSubtitlesInManifest
  true/false and SubtitleStream null/non-null. Inspect the returned master playlist.
input_partitions:
  - purpose: Encode with selected subtitle and manifest subtitles enabled
    exposure: ~5 cases
  - purpose: Hls delivery with selected subtitle (control; must include MEDIA entry)
    exposure: ~5 cases
  - purpose: Encode with selected subtitle and manifest subtitles disabled
    exposure: ~3 cases
  - purpose: no selected subtitle
    exposure: ~3 cases
trigger_evidence: >
  The emitted playlist contains at least one `#EXT-X-STREAM-INF` generated by
  AppendPlaylist for a video source, and the request context has a selected subtitle
  stream with SubtitleDeliveryMethod == Encode. Thus we know the burned-in decision
  path was executed, rather than merely never having any subtitle streams.
oracle: >
  Observation point: the master playlist returned by DynamicHlsHelper. Independent
  rule: for every selected subtitle stream whose delivery method is Encode, the
  returned playlist must contain zero `#EXT-X-MEDIA:TYPE=SUBTITLES` entries carried
  for that subscription, and no variant's SUBTITLES attribute points to a `subs`
  group generated from the burned-in stream. For the control Hls-method run, at
  least one `#EXT-X-MEDIA:TYPE=SUBTITLES` entry must be present.
smallest_plausible_counterexample:
  label: hypothetical
  detail: >
    One selected forced subtitle stream plus a second unselected full-subs stream,
    method Encode. If the implementation computes subtitleGroup from all
    IsTextSubtitleStream entries before the Encode check, the master playlist
    contains a MEDIA entry listing the burned-in stream as an external subs group.
positive_control: >
  A flawed writer that unconditionally appends MEDIA entries for all subtitle
  streams in Encode mode must be rejected.
negative_control: >
  A request with SubtitleDeliveryMethod Hls and a selected subtitle stream must be
  accepted only if it includes an external subtitle MEDIA entry. This ensures the
  oracle is not merely passing on absent subtitles.
intervention: optional
disconfirming_test: >
  For the same state object, set SubtitleDeliveryMethod to Hls and confirm a MEDIA
  entry appears. If that also disappears, the test setup lacks subtitle streams and
  the observation is inconclusive rather than a defect.
exclusion_criteria: >
  Exclude HEAD requests and runs where no `#EXT-X-STREAM-INF` is produced (not a
  video master playlist). Exclude runs where SubtitleDeliveryMethod is Drop, since
  AddSubtitles intentionally returns early.
reproduction: >
  Request a video master HLS playlist with subtitleMethod=Encode,
  subtitleStreamIndex selecting a text subtitle stream, and
  enableSubtitlesInManifest=true. Inspect the returned `.m3u8` for TYPE=SUBTITLES.
results: []
review: pending
```

---

## RESEARCHER-03-P04 — fMP4 init segment must be addressed by the same `-1` filename used in `EXT-X-MAP`

```yaml
id: RESEARCHER-03-P04
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipelines, streaming, transcoding/HLS, seeking/byte-ranges
source_evidence:
  - path: target/Jellyfin.Api/Controllers/DynamicHlsController.cs
    symbol: DynamicHlsController.GetDynamicSegment
    lines: "1452-1479"
  - path: target/Jellyfin.Api/Controllers/DynamicHlsController.cs
    symbol: DynamicHlsController.GetCommandLineArguments
    lines: "1600-1619"
  - path: target/Jellyfin.Api/Controllers/DynamicHlsController.cs
    symbol: DynamicHlsController.GetSegmentPath
    lines: "1916-1922"
  - path: target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs
    symbol: DynamicHlsPlaylistGenerator.CreateMainPlaylist
    lines: "69-81"
expectation: >
  For an HLS fMP4 stream, the generated main playlist emits an `#EXT-X-MAP:URI`
  whose segment index is `-1`. The corresponding segment request for that URI must
  be handled as an init-file request (segmentId == -1), and the resulting transcode
  command must name the same `-1` init file through `-hls_fmp4_init_filename`
  (Windows) or the output filename convention on non-Windows builds. Thus the
  requested URI, the segment path computed before the retarget, and ffmpeg's written
  header file all refer to filename `...-1.mp4`.
basis: inferred
alternative: >
  ASP.NET could normalize `-1` in the URL differently (e.g. treat it as a negative
  literal but reject it before reaching the controller), so a failing observation
  must first demonstrate the route enters GetDynamicSegment with segmentId == -1.
  The disconfirming test includes a routing-level assertion before the ffmpeg
  filename assertion.
priority_and_reason: >
  fMP4 HLS playback in popular clients starts by requesting the `EXT-X-MAP` init
  segment. A mismatch between the URI and the file produced by ffmpeg yields a
  404 or corrupted init data and dead playback. This is a subtle cross-layer
  invariant involving playlist generation, URL routing, segment locking, and ffmpeg
  arguments.
preconditions: >
  SegmentContainer is "mp4", a non-live fMP4 HLS stream is requested, and the main
  playlist includes `#EXT-X-MAP`. The server is running so the route can be invoked
  (or the test builds the three components independently).
generator: >
  Request the main playlist for a static fMP4 source. Parse the `#EXT-X-MAP` URI.
  Then issue the corresponding segment request with segmentId -1 and the same query
  string. Capture the transcode command or the file written by ffmpeg and compare
  names.
input_partitions:
  - purpose: fMP4 init via `-1` segment id
    exposure: ~5 cases
  - purpose: fMP4 ordinary segment (id >= 0) as control
    exposure: ~5 cases
  - purpose: TS container (no init segment)
    exposure: ~3 cases
trigger_evidence: >
  The playlist contains `#EXT-X-MAP:URI="...-1.mp4..."` and the subsequent request
  for that URI produced a non-error response or an observed transcode whose
  `-hls_fmp4_init_filename` argument ends in `-1.mp4`.
oracle: >
  Observation points: (a) DynamicHlsPlaylistGenerator.CreateMainPlaylist output for
  mp4, (b) DynamicHlsController.GetDynamicSegment's segmentPath for segmentId -1,
  (c) DynamicHlsController.GetCommandLineArguments for mp4. Independent rule: for
  `segmentId == -1`, the `segmentPath` built before the `segmentId = 0` retarget has
  suffix `-1.mp4`, and the ffmpeg command argument mentions an init file whose base
  name ends in `-1.mp4` (or exactly the same path). The playlisted URI and the
  produced path must agree after normalizing directory prefixes.
smallest_plausible_counterexample:
  label: hypothetical
  detail: >
    The playlist emits `...-1.mp4`, but after `segmentId = 0` assignment the segment
    path is recomputed as `...0.mp4` before ffmpeg is started, so ffmpeg writes
    `0.mp4` while the client requests `-1.mp4`. This would break fMP4 playback
    despite both components individually looking correct.
positive_control: >
  A fake TranscodeManager that writes the init header to `0.mp4` instead of `-1.mp4`
  must be rejected by the path-agreement oracle.
negative_control: >
  The current code path in GetDynamicSegment must be accepted: segmentPath is built
  with -1 before the `segmentId = 0` retarget; the oracle should see both the init
  request and the matching init-name convention.
intervention: optional
disconfirming_test: >
  Assert first that a request to the route with `-1` as the segment id reaches
  GetDynamicSegment (trigger). If routing rejects `-1` outright, the property is not
  falsified by a file mismatch but by a routing defect; record it separately.
exclusion_criteria: >
  Exclude non-mp4 segment containers and non-fMP4 playlists. Exclude runs where no
  ffmpeg process is created and the segment already exists (the code returns an
  existing file). Exclude Windows vs non-Windows path-format differences that do not
  change the filename stem.
reproduction: >
  Generate a VOD fMP4 main playlist and observe the `EXT-X-MAP` URI ending in
  `-1.mp4`. Start the init request; verify that ffmpeg receives
  `-hls_fmp4_init_filename ... -1.mp4`.
results: []
review: pending
```

---

## RESEARCHER-03-P05 — `ProgressiveFileStream.Dispose` is idempotent and notifies the transcode job exactly once

```yaml
id: RESEARCHER-03-P05
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipelines, streaming, transcoding/HLS, resource cleanup
source_evidence:
  - path: target/MediaBrowser.Controller/Streaming/ProgressiveFileStream.cs
    symbol: ProgressiveFileStream.Dispose
    lines: "141-165"
  - path: target/MediaBrowser.Controller/Streaming/ProgressiveFileStream.cs
    symbol: ProgressiveFileStream.StopReading
    lines: "175-181"
  - path: target/MediaBrowser.Controller/Streaming/ProgressiveFileStream.cs
    symbol: ProgressiveFileStream.ReadAsync
    lines: "107-126"
expectation: >
  When a ProgressiveFileStream wraps a transcoding job, calling Dispose twice (or
  more) must result in exactly one OnTranscodeEndRequest notification to the
  transcode manager, the underlying stream must be disposed, and the second Dispose
  must not throw. The `_disposed` flag must prevent both repeated notification and
  repeated base disposal. For the no-job live-stream constructor, repeated Dispose
  must likewise be safe and never call OnTranscodeEndRequest.
basis: inferred
alternative: >
  If OnTranscodeEndRequest itself is asynchronous or re-entrant in a way the manager
  tolerates duplicate calls, a double notification may be harmless at the manager
  level. The requirement here is at the stream layer: the stream must not emit two
  notifications, separately observable with a recording fake manager.
priority_and_reason: >
  ASP.NET response disposal can happen more than once (error + normal completion).
  Double-notifying a transcoding job can prematurely kill a shared transcode used by
  other clients, leading to playback stalls. This is a stateful cleanup invariant.
preconditions: >
  Create ProgressiveFileStream with an existing file and a recording
  ITranscodeManager/TranscodingJob. Dispose once, then dispose again.
generator: >
  Use a fake ITranscodeManager that counts OnTranscodeEndRequest invocations and a
  fake TranscodingJob. Invoke Dispose once and twice. Repeat with the no-job
  constructor.
input_partitions:
  - purpose: job non-null, single dispose
    exposure: ~5 cases
  - purpose: job non-null, double dispose
    exposure: ~5 cases
  - purpose: job null, double dispose
    exposure: ~5 cases
trigger_evidence: >
  The first Dispose reaches the `_transcodeManager?.OnTranscodeEndRequest(_job)` call
  because `_job` is non-null and `disposing` is true. The recording fake confirms the
  manager was invoked. A second Dispose continuing past the `_disposed` guard would
  record a second invocation and establish the violation.
oracle: >
  Observation point: the fake manager's call count and the fake stream's Dispose
  count. Independent rule: after N Dispose calls with the same instance, manager
  call count is 1 when `_job` is non-null and 0 when `_job` is null, stream disposed
  exactly once, and no exception propagates.
smallest_plausible_counterexample:
  label: hypothetical
  detail: >
    Because `_disposed = true` is set in the `finally` block after `_stream.Dispose`,
    an exception from the first `_stream.Dispose()` prevents the flag from being set
    and skips OnTranscodeEndRequest. A second Dispose then re-disposes the stream and
    calls OnTranscodeEndRequest, causing a late double notification while the first
    notification was lost.
positive_control: >
  A version without the `_disposed` guard that calls OnTranscodeEndRequest on every
  Dispose must be rejected (call count > 1).
negative_control: >
  The current `_disposed` flag must be accepted; one Dispose yields exactly one
  notification and a second Dispose yields no additional notification.
intervention: >
  To exercise the dispose-failure path, inject a stream whose Dispose throws once.
  Observe whether OnTranscodeEndRequest is invoked at all.
disconfirming_test: >
  Replace the throwing stream's Dispose with a non-throwing implementation while
  keeping the same call pattern. If double dispose then produces exactly one
  notification, the earlier failure is an exception-path defect, not a per-call
  duplicate.
exclusion_criteria: >
  Exclude runs where the underlying stream contract itself permits throwing from
  Dispose; in that case separate `exception-path cleanup` from `duplicate Dispose`.
  Exclude runs where the job manager is null while `_job` is non-null, because the
  production constructor treats a null manager with a non-null job as fatal.
reproduction: >
  Construct ProgressiveFileStream(filePath, job, recordingManager). Call Dispose();
  call Dispose(); assert manager call count == 1 and stream disposed once.
results: []
review: pending
```

---

## RESEARCHER-03-P06 — Trickplay orphan DB rows must be removed only when tiles are absent from both local and media locations

```yaml
id: RESEARCHER-03-P06
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipelines, Trickplay, image caching & resource cleanup
source_evidence:
  - path: target/Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs
    symbol: TrickplayManager.DiscoverExistingTrickplayAsync
    lines: "140-175"
  - path: target/Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs
    symbol: TrickplayManager.MoveGeneratedTrickplayDataAsync
    lines: "83-124"
  - path: target/Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs
    symbol: TrickplayManager.GetTrickplayDirectory
    lines: "151-153"
expectation: >
  During trickplay discovery, a database trickplay row (`TrickplayInfos` entry) is
  marked orphaned and deleted only if no on-disk images exist in EITHER the local
  metadata location OR the media-side location. If tiles exist in one location while
  the other is configured as the current target (as happens mid-`SaveTrickplayWithMedia`
  migration), the row must be preserved. Orphan removal must be a Boolean AND over
  `HasTrickplayTiles(localDir)` and `HasTrickplayTiles(mediaDir)`.
basis: documented
alternative: >
  A conservative implementation that never deletes orphaned rows would also satisfy
  "no premature deletion" but would fail the documented cleanup intent. The stated
  rule therefore pairs preservation (no premature deletion) with deletion only when
  both locations are empty. A legitimate observing run must first demonstrate at
  least one truly empty/empty pair to prove deletion still works; otherwise this is
  the wrong negative direction of the rule.
priority_and_reason: >
  Users with `SaveTrickplayWithMedia` toggled mid-migration could have their DB
  entries silently removed if the check looked at only one directory; subsequent
  rescans would regenerate all trickplay images. This is a cross-directory,
  configuration-sensitive cleanup invariant.
preconditions: >
  A Video entity with known RunTimeTicks, EnableTrickplayImageExtraction enabled,
  and one or more existing TrickplayInfo DB rows whose on-disk folders match at
  least one trickplay directory.
generator: >
  Set up fixture directories: (local has tiles, media empty); (local empty, media has
  tiles); (both empty); (both non-empty); (neither directory exists). Run
  DiscoverExistingTrickplayAsync and inspect DB rows before/after.
input_partitions:
  - purpose: tiles in local only
    exposure: ~3 cases
  - purpose: tiles in media only
    exposure: ~3 cases
  - purpose: tiles in both
    exposure: ~3 cases
  - purpose: tiles in neither
    exposure: ~3 cases
trigger_evidence: >
  The function enters the orphan-scan loop and calls HasTrickplayTiles for both
  candidate directories for the seeded row. This is confirmed by the row remaining
  present (non-deletion) or by the deletion in the empty/empty case. A row with one
  location populated reaching the deletion branch would be the violation.
oracle: >
  Observation point: database TrickplayInfos table after calling
  DiscoverExistingTrickplayAsync and the filesystem state. Independent rule: for the
  trimmed row id, row exists after the scan iff at least one of the two candidate
  directories contains `*.jpg` tiles; row is deleted iff neither contains tiles.
smallest_plausible_counterexample:
  label: hypothetical
  detail: >
    A row with images in the media-side directory but an empty local directory is
    deleted, because the implementation tests only the currently configured local
    directory. Playback then loses trickplay in the next GET until a full rescan
    regernates the files.
positive_control: >
  A version that tests only `localDir` must be rejected when mediaDir has tiles and
  localDir is empty.
negative_control: >
  The current code must be accepted: the empty/empty pair deletes the row; the
  media-only and local-only pairs preserve it.
intervention: optional
disconfirming_test: >
  After observing a preserved row, manually delete all files from the populated
  directory and rerun discovery. If and only if both directories are then empty does
  the row disappear. This confirms the AND condition and not a no-op scanner.
exclusion_criteria: >
  Exclude rows whose filesystem directories cannot be resolved through
  GetTrickplayDirectory for a reason unrelated to file presence. Exclude runs where
  cancellation terminates the loop before scanning the seeded row (preconditions not
  met, mark unconclusive), and where the fixture lacks the Regex-matching directory
  names required by the discovery loop.
reproduction: >
  Seed one TrickplayInfo row with tiles only in the media-side location and no local
  directory. Run DiscoverExistingTrickplayAsync. Verify the DB row remains and no
  deletion query targets it.
results: []
review: pending
```

---

## RESEARCHER-03-P07 — `MatroskaKeyframeExtractor` with missing/zero duration must yield a clampable keyframe set preserving a positive stream duration

```yaml
id: RESEARCHER-03-P07
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipelines, transcoding/HLS, media probing
source_evidence:
  - path: target/src/Jellyfin.MediaEncoding.Keyframes/Matroska/MatroskaKeyframeExtractor.cs
    symbol: MatroskaKeyframeExtractor.GetKeyframeData
    lines: "20-74"
  - path: target/src/Jellyfin.MediaEncoding.Keyframes/Matroska/MatroskaKeyframeExtractor.cs
    symbol: MatroskaKeyframeExtractor.ScaleToTicks
    lines: "76-86"
  - path: target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs
    symbol: DynamicHlsPlaylistGenerator.ComputeSegments
    lines: "157-160"
  - path: target/tests/Jellyfin.MediaEncoding.Hls.Tests/Playlist/DynamicHlsPlaylistGeneratorTests.cs
    symbol: ComputeSegments_ZeroDurationOvershoot_ClampsToDuration
    lines: "18-22"
expectation: >
  When a Matroska container omits or reports a zero `Duration`, GetKeyframeData must
  return keyframe ticks whose final tick is non-negative and scoped to the video
  track, with TotalDuration 0. ComputeSegments consuming that result must treat the
  last keyframe as the effective duration (clamping), and for at least the single
  keyframe case produce a positive segment. The scalar conversion from cue time to
  ticks must not silently truncate to zero for a non-zero cue time.
basis: inferred
alternative: >
  If the Matroska Cues block is empty while the file still plays, the effective
  duration is the real stream duration from the `Info` section. A legitate
  implementation could return the Info duration rather than zero. The property
  focuses on the observed zero/absent-duration path; a non-zero Info duration would
  bypass the clamp and thus is not a counterexample.
priority_and_reason: >
  Remuxing an MKV without a Duration element and with a single cue point previously
  produced a zero-duration HLS playlist because the downstream consumer used
  TotalDuration directly. The clamp prevents empty playlists. A regression in the
  clamp or in cue-time scaling would silently break the VOD playlist size.
preconditions: >
  A Matroska file with a Tracks section containing one video track, a Cues section
  containing at least one cue point, no Duration, and a known TimestampScale (e.g.
  1,000,000 ns). Extract keyframes through GetKeyframeData.
generator: >
  Build or dump fixture MKVs with (a) Duration absent and one video cue, (b) Duration
  0 and several video cues, (c) Duration present and multiple tracks (audio + video),
  (d) Duration present and non-zero cue times. Run GetKeyframeData and then feed the
  KeyframeData into DynamicHlsPlaylistGenerator.ComputeSegments.
input_partitions:
  - purpose: absent Duration, one cue
    exposure: ~5 cases
  - purpose: Duration 0, multiple cues
    exposure: ~5 cases
  - purpose: Duration present but less than last cue
    exposure: ~5 cases
  - purpose: Duration present, normal
    exposure: ~5 cases
trigger_evidence: >
  The extractor returns non-empty KeyframeTicks and the final ComputeSegments call
  executes the clamp statement at lines 157-160. For a single keyframe, the returned
  segment list is non-empty and positive. If KeyframeTicks is empty or the final
  segment is zero, the trigger was reached and the rule is violated.
oracle: >
  Observation points: KeyframeData returned by MatroskaKeyframeExtractor and the list
  returned by DynamicHlsPlaylistGenerator.ComputeSegments. Independent rule: each
  tick equals unsigned cueTime * TimestampScale / 100 (with double conversion
  rounding for the double overload); if Data TotalDuration <= 0 and exactly one
  keyframe exists, ComputeSegments returns a single segment whose value is the
  keyframe seconds (positive); if multiple keyframes exist, segments sum to the
  effective last keyframe.
smallest_plausible_counterexample:
  label: hypothetical
  detail: >
    A one-cue MKV with absent Duration produces KeyframeTicks [10000] and
    TotalDuration 0. If the consumer skips the clamp and uses TotalDuration directly,
    ComputeSegments returns an empty list, and the generated playlist has no segments.
positive_control: >
  A variant of ComputeSegments that omits the clamp must be rejected when passed
  KeyframeData(0, [10000 ticks]) because it yields no segments.
negative_control: >
  The existing unit test `ComputeSegments_ZeroDurationOvershoot_ClampsToDuration`
  must be accepted (KeyframeData(0, [MsToTicks(10000)]), desired 6000, returns
  [10.0]).
intervention: optional
disconfirming_test: >
  Use an independent EBML parser to confirm the fixture genuinely has no Duration.
  If an external parser reports a non-zero duration, the fixture is invalid and the
  case must be reclassed, not used as a violation.
exclusion_criteria: >
  Exclude Matroska files where the Cues section is empty, where no video track
  exists, or where Duration is non-zero but less than the first cue (outside the
  documented clamp domain). Exclude cases where NEbml API version changes alter
  Cues parsing; record the version when reporting.
reproduction: >
  Create an MKV with one video track, TimestampScale 1,000,000, one CuePoint with
  cue time 10,000, and no Duration. GetKeyframeData returns [10,000*1,000,000/100]
  ticks, TotalDuration 0. ComputeSegments returns [10.0].
results: []
review: pending
```

---

## Open Product Questions

1. **HLS `runtimeTicks`/`actualSegmentLengthTicks` rounding.** The generator renders `EXTINF` seconds to six decimal places but the query uses nearest-tick `Convert.ToInt64`. Is sub-tick precision promised to clients, or is nearest-tick the accepted contract? A test asserting exact 1-to-1 text/number agreement would reject many harmless float representations; the inverse too-weak oracle accepts silent drift.

2. **Keyframe candidate ordering and duplicates.** `ComputeSegments` assumes keyframes are strictly ascending and finite. Neither `KeyframeData` nor the extractors validate duplicates or ordering. Should consumers normalize/sort, or should every extractor guarantee sorted unique cues? This is currently an implicit cross-component contract with no runtime enforcement.

3. **`ProgressiveFileStream` exception-path notification.** `Dispose` calls `_stream.Dispose()` before `OnTranscodeEndRequest`. If the wrapped stream throws during Dispose, the job notification is skipped and `_disposed` is still set in `finally`. Is losing the end notification acceptable, or should job cleanup be in its own `finally`?

4. **fMP4 `-1` route semantics.** The code treats numeric segment `-1` as `init` at the route boundary while also rewriting `segmentId = 0` internally. Does ASP.NET routing guarantee that `-1` reaches the controller for all deployments, and is `-1` an officially supported URL shape or an internal implementation detail that clients should not construct directly?

5. **Trickplay orphan cleanup with concurrent migration.** `DiscoverExistingTrickplayAsync` reads both locations and deletes rows outside a filesystem lock. What is the expected behavior if `MoveGeneratedTrickplayDataAsync` is running concurrently and files are mid-move? The OR-of-two-locations check reduces but does not eliminate this race.

6. **Matroska duration authority.** The extractor prefers container `Info` Duration but does not probe the actual stream duration. If `Info` is missing while the video stream has a duration, the system relies on the clamp. Is that an accepted trade-off or a known inconsistency to document?

## Coverage Gaps

- **Emby.Naming parsing paths** (episode/subtitle/multi-version) were not individually examined this round, despite being high-value for media naming/parsing invariants. The directory and tests are structured well but require separate focused traversal.
- **Live (non-VOD) HLS segment end/last-file deletion retry loop** (`DeleteLastFile`, retry up to 5) was observed but not converted into a bounded-progress property due to IO race complexity; it remains a candidate for a follow-up schedule-variation specification.
- **Playlist builder DoVi backward-compatibility mutations** were read but not finalized as a separate property. The internal state restoration (OutputVideoCodec, Level) deserves a stricter stateful-sequence spec than time allowed.
- **Subtitle JSON/SubtitleEdit parsing and Trickplay tile regex parsing** were not explored; their parser error boundaries would produce strong property candidates.
- **Image cache cleanup (Skia, image processors)** and **byte-range serving in progressive streams** are still under-explored relative to the assigned perspective.
