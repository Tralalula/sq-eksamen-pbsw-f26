[← Property Catalogue Index](../property-catalog.md) · [← PROP-24](PROP-24-playlist-multiplicity-order-hidden-child-preservation.md) · [PROP-26 →](PROP-26-non-admin-user-scope-request-helpers.md)

# `PROP-25` — HLS Keyframe Segmentation Monotonicity, Matroska Zero-Duration Clamping & fMP4 `-1` Init Addressing

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `2`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-03-P02 (DeepSeek deepseek-v4-pro)](../discovery/submissions/researcher-03.md); [RESEARCHER-03-P04 (DeepSeek deepseek-v4-pro)](../discovery/submissions/researcher-03.md); [RESEARCHER-03-P07 (DeepSeek deepseek-v4-pro)](../discovery/submissions/researcher-03.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-25
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media transcoding/remuxing pipeline invariants across Matroska extraction, HLS segmentation & fMP4 init serving
provenance:
  independent_origins:
    - RESEARCHER-03-P02 (DeepSeek deepseek-v4-pro)
    - RESEARCHER-03-P04 (DeepSeek deepseek-v4-pro)
    - RESEARCHER-03-P07 (DeepSeek deepseek-v4-pro)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 merged 03-P02, 03-P04, and 03-P07 per critic-openai-b with three crucial precision fixes:
    (1) Narrowed ComputeSegments positivity/strict-monotonicity domain to strictly increasing unique
        keyframes (duplicate keyframes are not rejected by KeyframeData);
    (2) Corrected exact effective-duration clamp formula to match source L157-160:
        `effectiveDuration = keyframeTicks.Count > 0 && TotalDuration < lastKeyframe ? lastKeyframe : TotalDuration`;
    (3) Made fMP4 `-1` init filename oracle platform-aware (Unix passes basename only to ffmpeg
        `-hls_fmp4_init_filename`, Windows passes full prefix path) and added independent greedy-cut simulation.
source_evidence:
  - src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs :: CreateMainPlaylist (L69-81 #EXT-X-MAP), ComputeSegments (L155-186)
  - src/Jellyfin.MediaEncoding.Keyframes/Matroska/MatroskaKeyframeExtractor.cs :: GetKeyframeData (L20-74), ScaleToTicks (L76-86)
  - Jellyfin.Api/Controllers/DynamicHlsController.cs :: GetDynamicSegment (L1452-1479), GetCommandLineArguments (L1600-1608), GetSegmentPath (L1916-1922)
  - tests/Jellyfin.MediaEncoding.Hls.Tests/Playlist/DynamicHlsPlaylistGeneratorTests.cs (L77-104)
expectation: >
  (1) Keyframe Segmentation & Clamping: For any positive desiredSegmentLengthMs and KeyframeData
  with strictly increasing unique non-negative KeyframeTicks (within non-overflow tick range),
  let `effectiveDuration = (KeyframeTicks.Count > 0 && TotalDuration < KeyframeTicks[^1]) ? KeyframeTicks[^1] : TotalDuration`.
  When `effectiveDuration > 0`, `ComputeSegments` MUST return a non-empty array of strictly positive
  segment lengths whose tick sum equals `effectiveDuration` exactly and whose cumulative cut points
  match the independent greedy cut simulation (`cut when keyframe >= desiredCutTime`).
  (2) Matroska Video-Track Scoping: `MatroskaKeyframeExtractor.GetKeyframeData` on a multi-track
  MKV (including missing/zero container `Duration`) MUST return ONLY video-track cue timestamps
  scaled by `timestampScale / 100` (excluding audio/subtitle cues), feeding cleanly into (1)'s clamp.
  (3) fMP4 `-1` Init Segment Parity: For `SegmentContainer == "mp4"`, the `#EXT-X-MAP:URI` emitted
  by `CreateMainPlaylist` MUST address segment `-1`, `GetDynamicSegment` MUST compute the `-1`
  init `segmentPath` BEFORE resetting `segmentId = 0`, and ffmpeg `-hls_fmp4_init_filename` MUST
  match that init filename (basename on Unix, full prefix path on Windows).
basis: documented
alternative: >
  Duplicate identical keyframes in malformed files are unvalidated by `KeyframeData` and may yield
  zero-length segments; therefore Part (1) explicitly scopes to strictly increasing unique keyframes
  (while duplicate keyframes are recorded as an open question/edge partition).
priority_and_reason: >
  High (5/6). Keyframe/fMP4 init mismatches break HLS video playback startup (404 on init.mp4)
  or cause frozen frames/unseekable timelines on MKVs lacking container duration headers.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [hegel]
preconditions: >
  Unit/property harness over DynamicHlsPlaylistGenerator, MatroskaKeyframeExtractor (with synthetic
  minimal EBML/MKV byte buffers), and DynamicHlsController.
generator: >
  (1) Strictly increasing non-negative keyframe tick arrays (empty, 1 element, dense, sparse) x
      TotalDuration in {0, < lastKeyframe, == lastKeyframe, > lastKeyframe} x desiredSegmentLengthMs;
  (2) Synthetic MKV fixtures with video + audio cues and missing/zero Duration;
  (3) fMP4 playlist + DynamicHlsController segment path & CLI argument capture.
input_partitions:
  - "Empty keyframes + positive TotalDuration -> single segment [TotalDuration]"
  - "Zero TotalDuration + non-empty video keyframes -> clamped to lastKeyframe, positive segments"
  - "Positive TotalDuration < lastKeyframe -> clamped to lastKeyframe"
  - "Multi-track MKV (video + audio cues, missing Duration) -> only video cues extracted"
  - "fMP4 #EXT-X-MAP URI vs GetSegmentPath(-1) vs -hls_fmp4_init_filename (Unix basename / Windows full)"
trigger_evidence: >
  Effective duration > 0 and branch reached (clamped vs unclamped; MKV parsed; fMP4 map emitted
  with init file not pre-existing on disk).
oracle: >
  (1) Independent greedy-cut reference implementation over (effectiveDuration, keyframes, desiredMs):
      exact array equality, all segments > 0, sum == effectiveDuration.
  (2) MKV output equals exact expected scaled video-only cue list.
  (3) Parsed `#EXT-X-MAP` URI resolves to segment `-1` matching `GetSegmentPath(..., -1)` basename
      and `-hls_fmp4_init_filename` argument (platform-aware).
smallest_plausible_counterexample: >
  (Hypothetical) (a) Zero-duration MKV with video cues [0, 5s, 10s] fails to clamp TotalDuration
  and returns empty segment array; (b) GetDynamicSegment resets `segmentId = 0` before calling
  `GetSegmentPath`, requesting `0.mp4` instead of `-1.mp4` init segment.
positive_control: >
  Mutant dropping the clamp at L157-160, leaking audio cues into keyframes, or swapping the order
  of `segmentId = 0` and `GetSegmentPath` must be caught.
negative_control: >
  Valid strictly increasing keyframes with TotalDuration >= lastKeyframe and matching `-1.mp4`
  init mapping passes; oracle accepts.
disconfirming_test: >
  Run 500 generated strictly-increasing KeyframeData cases + multi-track zero-duration MKV +
  fMP4 controller round-trip check; separately probe duplicate keyframes `[0, 6s, 6s, 10s]`.
exclusion_criteria: >
  Exclude unsorted or duplicate keyframes from Part (1) strict positivity; exclude synthetic
  timestampScale values overflowing `Int64`; exclude already-existing init files from CLI capture.
reproduction: >
  Property tests in Jellyfin.MediaEncoding.Hls.Tests and Jellyfin.Api.Tests.
results: []
review: pending
```
