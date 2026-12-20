[← Property Catalogue Index](../property-catalog.md) · [← PROP-23](PROP-23-websocket-async-disposal-send-serialization-cleanup.md) · [PROP-25 →](PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md)

# `PROP-24` — Playlist Multiplicity, Order Persistence & Hidden-Child Preservation Under Filtered Moves

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `2`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$hegel`, `$bombadil`
- **Independent origin(s)**: [RESEARCHER-02-P03 (OpenAI gpt-5.5-2026-04-23)](../discovery/submissions/researcher-02.md); [RESEARCHER-02-P04 (OpenAI gpt-5.5-2026-04-23)](../discovery/submissions/researcher-02.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

```yaml
id: PROP-24
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Shared playlist ordering, duplicate-entry durability & hidden-item integrity under visibility filtering
provenance:
  independent_origins:
    - RESEARCHER-02-P03 (OpenAI gpt-5.5-2026-04-23)
    - RESEARCHER-02-P04 (OpenAI gpt-5.5-2026-04-23)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 merged both playlist structural invariants and applied critic-deepseek's corrections:
    (1) Modeled resolved addable media items (excluding expandable Folder/MusicArtist/MusicGenre
        containers from raw-ID equality, testing expansion in its own partition);
    (2) Required DB persistence & reload check of `LinkedChildren` `(ParentId, SortOrder)`;
    (3) Separated unambiguous hidden-child preservation (never deleted/duplicated/reordered) from
        the product-question placement semantics of `newIndex` (visible projection vs full list).
source_evidence:
  - Emby.Server.Implementations/Playlists/PlaylistManager.cs :: AddToPlaylistInternal (L216-274), DetermineAdjustedIndex (L304-312), MoveItemAsync (L314-361), UpdatePlaylist (L604-638)
  - Jellyfin.Api/Controllers/PlaylistsController.cs :: MoveItem (L408-435), GetPlaylistItems (L513-567)
  - MediaBrowser.Controller/Playlists/Playlist.cs :: GetManageableItems (L159-170), IsVisible (L234-258)
  - src/Jellyfin.Database/Jellyfin.Database.Implementations/ModelConfiguration/LinkedChildConfiguration.cs — primary key `(ParentId, SortOrder)` enabling duplicates
  - tests/Jellyfin.Server.Implementations.Tests/Playlists/PlaylistManagerTests.cs (L8-39)
expectation: >
  (1) Ordered Multiset Durability: Adding or updating a playlist with resolved non-container media
  items (including repeated occurrences such as `[A, A, B, A]`) MUST preserve exact multiplicity
  and relative order across SQLite persistence (`LinkedChildren` `(ParentId, SortOrder)`), fresh
  reload, and paged reads (`GetPlaylistItems` across page boundaries).
  (2) Hidden-Child Preservation Under Shared Visibility-Filtered Moves: When a shared editor with
  `CanEdit=true` who can see only a subset of playlist entries invokes `MoveItemAsync(entryId, newIndex)`
  for a visible unique entry (`0 <= newIndex < visibleCount`), EVERY hidden entry MUST survive
  with exact multiplicity 1 and identical relative order among hidden entries (never dropped,
  duplicated, or reordered), AND the editor's post-move visible projection MUST match moving
  `entryId` to `newIndex` in the visible list.
basis: documented
alternative: >
  If product owners define `newIndex` as full-playlist index rather than visible-projection index,
  the visible-projection placement clause would change (tracked in Open Product Questions), while
  ordered-multiset persistence and hidden-child preservation remain indisputable invariants.
priority_and_reason: >
  High (5/6). Shared playlists with parental/library visibility restrictions and playlists with
  duplicate songs are everyday features; dropping hidden entries or silently collapsing duplicates
  on repository reload causes silent user data loss.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [hegel, bombadil]
preconditions: >
  SQLite-backed PlaylistManager + Playlist repository; pool of non-container media items (Audio/Video)
  labeled visible or hidden for shared editor U_edit, plus admin reader observing full LinkedChildren.
generator: >
  (a) Duplicate suite: sequences of Add(resolved_ids_with_dups), UpdateIds(seq), ReloadFromDb,
      ReadPaged(startIndex, limit);
  (b) Filtered-move suite: full playlists of length 3..12 with >= 1 hidden and >= 2 visible unique
      items (hidden before/between/after visible items), applying MoveItemAsync for visible entries
      and `newIndex in [0, visibleCount-1]`.
input_partitions:
  - "Add [A, A, B, A] -> persist -> reload from SQLite -> read across page size 2"
  - "Shared move with hidden entries before, between, and after visible items (e.g. [H1, V1, H2, V2, V3])"
  - "Move visible item to first (0), last (visibleCount-1), and no-op (oldVisibleIndex == newIndex)"
  - "Container expansion partition (separate): adding MusicArtist expands to resolved tracks"
trigger_evidence: >
  DB reload executed from fresh repository query; for moves, pre-move full sequence contained >= 1
  hidden item for U_edit and `MoveItemAsync` returned without exception.
oracle: >
  - Duplicate suite: reloaded SQLite `(ParentId, SortOrder) -> ChildId` sequence and concatenated
    paged `GetPlaylistItems` equal model list with exact multiplicity and order.
  - Filtered-move suite: admin-observed hidden subsequence `[x for x in post if isHidden(x)]` MUST
    equal `[x for x in pre if isHidden(x)]` exactly; U_edit's visible subsequence MUST equal
    independent visible-list move of `entryId` to `newIndex`.
smallest_plausible_counterexample: >
  (Hypothetical) (a) Add [A, A, B, A] -> reload returns [A, B] (duplicates collapsed on save).
  (b) Full playlist [H1, V1, H2, V2, V3]; U_edit moves V3 to visible index 0 -> H1 or H2 dropped
      or reordered to [H2, H1].
positive_control: >
  (a) Set-deduplicating playlist save fails [A, A, B, A];
  (b) Rebuilding LinkedChildren from `accessibleChildren` alone fails hidden preservation.
negative_control: >
  Playlist with all-visible distinct items [V1, V2, V3] moved to index 0 produces [V3, V1, V2];
  oracle accepts.
disconfirming_test: >
  Persist [A, A, B, A] to real SQLite via `UpdateToRepositoryAsync` and reload; run 100 generated
  filtered-move sequences and verify full-sequence hidden preservation.
exclusion_criteria: >
  Exclude duplicate ItemIds from MoveItem/RemoveItem (current `PlaylistItemId` uses non-unique
  `ItemId`); exclude `newIndex` out of `[0, visibleCount-1]` (bounds validation is separate).
reproduction: >
  PlaylistManager + real SQLite BaseItemRepository integration harness.
results: []
review: pending
```
