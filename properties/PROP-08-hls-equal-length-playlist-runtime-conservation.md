[← Property Catalogue Index](../property-catalog.md) · [← PROP-07](PROP-07-multi-version-resume-watched-state-dto-parity.md) · [PROP-09 →](PROP-09-plugin-image-path-confinement-symlink-escape.md)

# `PROP-08` — HLS VOD Equal-Length Main Playlist Timeline & `#EXTINF` Runtime Conservation

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-03-P01 (DeepSeek deepseek-v4-pro)](../discovery/submissions/researcher-03.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-08
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media streaming timeline & playlist arithmetic conservation
provenance:
  independent_origins:
    - RESEARCHER-03-P01 (DeepSeek deepseek-v4-pro)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 incorporated two critic-openai-b corrections:
    (1) Explicitly excluded `#EXT-X-MAP` init URI (`actualSegmentLengthTicks=0`) from segment
        counting/summation by parsing only media segment URIs immediately following `#EXTINF` lines;
    (2) Strengthened oracle to verify `#EXTINF` duration consistency with `actualSegmentLengthTicks`
        and narrowed throw-domain exclusion to actual code guard (`desiredSegmentLengthMs == 0 || totalRuntimeTicks == 0`).
source_evidence:
  - src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs :: CreateMainPlaylist (L34-110), ComputeEqualLengthSegments (L188-213)
  - tests/Jellyfin.MediaEncoding.Hls.Tests/Playlist/DynamicHlsPlaylistGeneratorTests.cs (L63-75)
expectation: >
  When DynamicHlsPlaylistGenerator.CreateMainPlaylist takes the equal-length fallback path
  (!IsRemuxingVideo || MediaSourceId == null || !TryExtractKeyframes) for positive
  totalRuntimeTicks and positive desiredSegmentLengthMs (for both `.ts` and `.mp4` containers):
  (1) Every media segment entry (i.e., URI immediately following an `#EXTINF:` line, excluding
  any `#EXT-X-MAP` init line) has strictly positive `actualSegmentLengthTicks`;
  (2) The sum of `actualSegmentLengthTicks` across all media segments equals `totalRuntimeTicks`
  exactly (zero tick drift);
  (3) For segment index i, `runtimeTicks` equals the cumulative sum of preceding segments'
  `actualSegmentLengthTicks`, and the `#EXTINF` duration matches `actualSegmentLengthTicks / 1e7`
  within HLS formatting tolerance (<= 1e-6 s);
  (4) The media segment count equals `ComputeEqualLengthSegments(desiredSegmentLengthMs, totalRuntimeTicks).Length`.
basis: documented
alternative: >
  HLS `#EXTINF` decimal formatting rounds to fixed decimal places (which is allowed within 1e-6 s),
  whereas query-string integer ticks (`runtimeTicks`, `actualSegmentLengthTicks`) are exact integer
  arithmetic and must conserve totalRuntimeTicks with zero drift.
priority_and_reason: >
  High (6/6). Segment tick drift causes seeking offsets, audio/video desync, premature playback
  termination, or infinite buffering on the final segment across all HLS clients.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  DynamicHlsPlaylistGenerator with positive TotalRuntimeTicks (1 tick .. 24 hours), positive
  desiredSegmentLengthMs (100ms .. 60000ms), and equal-length trigger satisfied.
generator: >
  Generate tuples (totalRuntimeTicks, desiredSegmentLengthMs, segmentContainer in {"ts", "mp4"},
  equalLengthBranch in {notRemuxing, nullMediaSourceId, keyframeExtractionFalse}), including
  exact multiples, off-by-1 tick remainders, very short runtimes (< 1 segment), and 10+ hour streams.
input_partitions:
  - "Exact multiple: totalRuntimeTicks % (desiredSegmentLengthMs * 10000) == 0 (ts and mp4)"
  - "Tiny trailing remainder: +1 tick and +1ms past an exact segment boundary"
  - "Runtime shorter than 1 segment length (single segment)"
  - "fMP4 container (.mp4) emitting #EXT-X-MAP with runtimeTicks=0&actualSegmentLengthTicks=0"
  - "Zero invalid-input partition: desiredSegmentLengthMs == 0 or totalRuntimeTicks == 0 (expect exception)"
trigger_evidence: >
  Parsed M3U8 playlist contains `#EXT-X-ENDLIST` (VOD), `>= 1` `#EXTINF` lines, and was generated
  via the equal-length branch (confirmed by parameters).
oracle: >
  Independent M3U8 parser extracting ONLY (`#EXTINF` duration, next-line URI query params
  `runtimeTicks` and `actualSegmentLengthTicks`) pairs, ignoring `#EXT-X-MAP`.
  Assert:
  - sum(actualSegmentLengthTicks) == totalRuntimeTicks (exact);
  - all actualSegmentLengthTicks > 0;
  - runtimeTicks[i] == sum_{j < i} actualSegmentLengthTicks[j];
  - abs(extinfSeconds[i] - actualSegmentLengthTicks[i] / 10_000_000.0) <= 1e-6;
  - segment count == expected independent integer ceiling/floor formula.
smallest_plausible_counterexample: >
  (Hypothetical) totalRuntimeTicks = 60_000_001 (6s + 1 tick), desiredSegmentLengthMs = 6000 ->
  rounding drops the 1-tick remainder so sum(actualSegmentLengthTicks) == 60_000_000 != 60_000_001,
  or `#EXTINF` emits wrong seconds while query params look right.
positive_control: >
  Mutant truncating the final partial segment or emitting wrong `#EXTINF` duration while keeping
  query params intact must be caught.
negative_control: >
  fMP4 VOD playlist with `#EXT-X-MAP` line (0 ticks) + valid equal-length `#EXTINF` segments
  summing to totalRuntimeTicks must be accepted.
disconfirming_test: >
  Run 500 generated (runtimeTicks, segmentLengthMs, container) triples across `.ts` and `.mp4`
  and verify exact tick conservation and `#EXTINF` agreement.
exclusion_criteria: >
  Exclude live/non-VOD streams without totalRuntimeTicks and exclude non-positive inputs outside
  the documented zero-throw partition.
reproduction: >
  Direct property test against DynamicHlsPlaylistGenerator.CreateMainPlaylist in
  Jellyfin.MediaEncoding.Hls.Tests.
results: []
review: pending
```
