[← Property Catalogue Index](../property-catalog.md) · [← PROP-06](PROP-06-trickplay-orphan-pruning-dual-location.md) · [PROP-08 →](PROP-08-hls-equal-length-playlist-runtime-conservation.md)

# `PROP-07` — Multi-Version Media Aggregate Resume & Watched-State Consistency Across Selector and DTO Paths

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-02-P02 (OpenAI gpt-5.5-2026-04-23)](../discovery/submissions/researcher-02.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

```yaml
id: PROP-07
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Multi-version media playback resume & completion consistency across selector and DTO layers
provenance:
  independent_origins:
    - RESEARCHER-02-P02 (OpenAI gpt-5.5-2026-04-23)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 required end-to-end verification across all three layers (VersionPlaybackSelector,
    VersionResumeData.ApplyTo, and DtoService.GetBaseItemDtos / UserDataManager.GetUserDataDto)
    and mandated recording/freezing GetAllVersions() order before tie-breaking checks.
source_evidence:
  - Emby.Server.Implementations/Library/UserDataManager.cs :: GetResumeUserData, GetResumeUserDataBatch, GetUserDataDto (L263-356, L407-426)
  - MediaBrowser.Controller/Library/VersionPlaybackSelector.cs :: SelectMostRecentlyPlayed<T> (L7-57)
  - MediaBrowser.Controller/Library/VersionResumeData.cs :: ApplyTo (L7-39)
  - Emby.Server.Implementations/Dto/DtoService.cs :: GetBaseItemDtos (L171-180), AttachUserSpecificInfo (L671-685)
  - tests/Jellyfin.Server.Implementations.Tests/Library/VersionResumeDataTests.cs
expectation: >
  For a primary Video item P (with PrimaryVersionId == null) having >= 2 versions V = GetAllVersions()
  in a fixed recorded order:
  (1) Selector Eligibility & Precedence: Eligibility is `PlaybackPositionTicks > 0 || Played`
  (missing user-data rows treated as ineligible). The winning version MUST be the eligible version
  with maximum LastPlayedDate (null treated as DateTime.MinValue; ties broken by first encountered
  in V's recorded order).
  (2) DTO Propagation Parity: Both single-item GetUserDataDto and batch DtoService.GetBaseItemDtos
  MUST reflect VersionResumeData.ApplyTo: Played is OR'd with the winner's Played, LastPlayedDate
  is maxed, and when a DIFFERENT version finished (Played == true, Position == 0) more recently
  than the primary's partial progress, PlaybackPositionTicks and PlayedPercentage MUST be cleared
  to 0 rather than leaving stale resume state from the older version.
basis: documented
alternative: >
  No legitimate alternative exists for primary vs alternate disagreement when VersionResumeData
  explicitly implements cross-version Continue Watching aggregation. Order of ties may vary if
  GetAllVersions() order is unstable; therefore tests must freeze V's order before selecting.
priority_and_reason: >
  High (6/6). Multi-version movies (e.g., 4K HDR + 1080p SDR) are a core Jellyfin workflow;
  broken DTO batch propagation leaves finished movies stuck in Continue Watching or loses progress.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Primary video P with 2..4 linked alternate versions in fixed GetAllVersions() order, user U,
  and UserDataManager + DtoService wired to in-memory SQLite.
generator: >
  Generate per-version tuples (Played in {true, false}, PositionTicks in {0, partial},
  LastPlayedDate in {null, t1, t2, t3}, RunTimeTicks > 0) across 2..4 versions; evaluate through
  GetResumeUserData, GetResumeUserDataBatch, GetUserDataDto, and DtoService.GetBaseItemDtos.
input_partitions:
  - "Primary partially watched at t1; alternate finished (Played=true, Pos=0) at t2 > t1"
  - "Primary unplayed; alternate partially watched at t1"
  - "All versions ineligible (Played=false, Pos=0, even with non-null LastPlayedDate)"
  - "Exact timestamp tie (t1 == t2) or both null LastPlayedDate under fixed GetAllVersions() order"
  - "Batch DTO query mixing primary multi-version items and single-version items"
trigger_evidence: >
  Recorded GetAllVersions() list has length >= 2, P.PrimaryVersionId == null, and both single
  and batch DTO paths returned UserItemDataDto for P.
oracle: >
  Independent model over recorded V: filter eligible (Pos > 0 || Played), pick first argmax
  by (LastPlayedDate ?? DateTime.MinValue). Apply model rule to primary UserItemDataDto and assert
  exact equality on Played, LastPlayedDate, PlaybackPositionTicks, and PlayedPercentage across
  GetUserDataDto AND DtoService.GetBaseItemDtos.
smallest_plausible_counterexample: >
  (Hypothetical) Primary has Position=5000 at t1; Alternate has Played=true, Position=0 at t2 > t1.
  DtoService.GetBaseItemDtos fails to invoke resumeData.ApplyTo and returns PlaybackPositionTicks=5000
  while GetUserDataDto returns 0.
positive_control: >
  Stubbing GetResumeUserDataBatch to return empty dictionary in DtoService must fail the batch
  DTO assertion when an alternate version is newer.
negative_control: >
  Single-version video or multi-version with only primary watched matches primary UserData directly;
  oracle accepts.
disconfirming_test: >
  Compare GetUserDataDto(P) vs DtoService.GetBaseItemDtos([P])[0].UserData across 200 generated
  multi-version playback histories.
exclusion_criteria: >
  Exclude items where GetAllVersions() order mutates non-deterministically between read and model
  snapshot, or where RunTimeTicks <= 0 when testing PlayedPercentage.
reproduction: >
  Extend VersionResumeDataTests to drive DtoService.GetBaseItemDtos alongside GetUserDataDto on
  generated multi-version fixtures.
results: []
review: pending
```
