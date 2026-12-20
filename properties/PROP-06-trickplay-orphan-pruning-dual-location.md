[← Property Catalogue Index](../property-catalog.md) · [← PROP-05](PROP-05-userdata-retired-key-precedence-cache-coherence.md) · [PROP-07 →](PROP-07-multi-version-resume-watched-state-dto-parity.md)

# `PROP-06` — Trickplay Orphan Database Pruning Must Check Both Local Metadata and Media-Side Tile Locations

- **Tier**: Tier 1 — Primary Round-2 Execution Shortlist
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-03-P06 (DeepSeek deepseek-v4-pro)](../discovery/submissions/researcher-03.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-06
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipeline & storage-migration data durability (Trickplay metadata/DB consistency)
provenance:
  independent_origins:
    - RESEARCHER-03-P06 (DeepSeek deepseek-v4-pro)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 corrected line citations (L140-175 in TrickplayManager.cs) and tightened the oracle
    from generic folder existence to strict `*.jpg` tile presence per critic-openai-b, matching
    HasTrickplayTiles semantics and avoiding false failures on empty or non-jpg directories.
source_evidence:
  - 'Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs :: DiscoverExistingTrickplayAsync (L140-175) — explicit comment at L145-146: "Checking both locations avoids dropping rows mid-SaveTrickplayWithMedia migration", deletion guard `!HasTrickplayTiles(localDir) && !HasTrickplayTiles(mediaDir)` (L151-156)'
  - Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs :: MoveGeneratedTrickplayDataAsync (L83-124), HasTrickplayTiles
expectation: >
  During TrickplayManager.DiscoverExistingTrickplayAsync for an item with an existing
  TrickplayInfos database row (width W, tile size T):
  (1) The DB row MUST be preserved whenever valid `*.jpg` tile image files exist in EITHER the
  local metadata trickplay directory OR the media-side trickplay directory (regardless of the
  current `SaveTrickplayWithMedia` toggle state, protecting mid-migration libraries).
  (2) The DB row MUST be pruned as orphaned ONLY when NEITHER location contains any `*.jpg` tile
  files (including when directories are absent, empty, or contain only non-`.jpg` files).
basis: documented
alternative: >
  One might expect discovery to consult only the currently configured `SaveTrickplayWithMedia`
  location. However, source comments at L145-146 explicitly document checking both locations as a
  deliberate invariant to prevent destructive DB row loss while migrating trickplay storage modes.
priority_and_reason: >
  Rank #6 (6/6). Trickplay generation is CPU/GPU-expensive across large libraries; falsely
  pruning valid DB rows during a storage-mode toggle forces hours of unnecessary regeneration,
  while failing to prune truly missing rows leaves broken scrubbing previews in clients.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  In-memory SQLite DB with seeded TrickplayInfos row for a Video item at width W, temp filesystem
  providing distinct local metadata and media-side directories, and TrickplayManager wired to
  configurable LibraryOptions.SaveTrickplayWithMedia in {true, false}.
generator: >
  Cross-product of:
  - localDir state in {absent, empty_dir, non_jpg_only, valid_jpg_tiles}
  - mediaDir state in {absent, empty_dir, non_jpg_only, valid_jpg_tiles}
  - SaveTrickplayWithMedia in {true, false}
  - multi-resolution rows (e.g. 320px present, 640px orphaned)
input_partitions:
  - "localDir has *.jpg, mediaDir absent, SaveTrickplayWithMedia = true (mid-migration to media)"
  - "localDir absent, mediaDir has *.jpg, SaveTrickplayWithMedia = false (mid-migration to local)"
  - "Both dirs exist with valid *.jpg tiles"
  - "Both dirs exist but contain only empty subdirs or .txt/.png non-jpg files (must prune)"
  - "Both dirs absent (must prune)"
  - "Two resolutions (320px has tiles, 640px empty) -> only 640px pruned, 320px preserved"
trigger_evidence: >
  DiscoverExistingTrickplayAsync ran to completion without CancellationToken cancellation,
  inspected the seeded TrickplayInfos row(s), and saved DB changes.
oracle: >
  Independent boolean predicate on the filesystem snapshot before discovery:
  `hasTiles(dir) := dir exists and contains >= 1 '*.jpg' file in the expected width-subdir`.
  `shouldKeep(row) := hasTiles(localDir(row)) OR hasTiles(mediaDir(row))`.
  After DiscoverExistingTrickplayAsync completes, query TrickplayInfos in SQLite directly:
  row presence MUST equal `shouldKeep(row)` for every seeded row.
smallest_plausible_counterexample: >
  (Hypothetical) Library has `SaveTrickplayWithMedia = true`; existing 320px `0.jpg` tiles still
  reside in local metadata dir while media dir has none yet. Discovery checks only mediaDir and
  deletes the valid TrickplayInfos row.
positive_control: >
  (a) Mutant checking only the active configured location fails the cross-mode migration partitions;
  (b) Mutant checking Directory.Exists instead of `*.jpg` presence fails the empty/non-jpg directory partition.
negative_control: >
  Both local and media dirs contain valid `0.jpg` -> row retained; both absent -> row deleted;
  oracle accepts.
disconfirming_test: >
  Run all 4x4x2 = 32 combinations of (localDir state x mediaDir state x SaveTrickplayWithMedia)
  against DiscoverExistingTrickplayAsync and verify exact agreement with `shouldKeep(row)`.
exclusion_criteria: >
  Exclude cancelled discovery runs (CancellationToken triggered mid-scan) and I/O permission errors
  preventing directory enumeration.
reproduction: >
  Unit/integration test using temp directory + in-memory SQLite JellyfinDbContext + TrickplayManager
  looping over the 32-cell fixture matrix.
results: []
review: pending
```
