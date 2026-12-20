[← Property Catalogue Index](../property-catalog.md) · [← PROP-04](PROP-04-non-mutating-session-redaction-telemetry-parity.md) · [PROP-06 →](PROP-06-trickplay-orphan-pruning-dual-location.md)

# `PROP-05` — UserData Retired-Key Precedence, Write Agreement & Cache Coherence Across Metadata Churn

- **Tier**: Tier 1 — Primary Round-2 Execution Shortlist
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-02-P01 (OpenAI gpt-5.5-2026-04-23)](../discovery/submissions/researcher-02.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

```yaml
id: PROP-05
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Stateful persistence of watched/resume/favorite state across metadata key changes and LRU caching
provenance:
  independent_origins:
    - RESEARCHER-02-P01 (OpenAI gpt-5.5-2026-04-23)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated two critical findings from critic-deepseek:
    (1) Added a mandatory metadata-reversion / DB-rehydration step to catch wrong implementations
        that delete retired-key rows instead of updating them in agreement;
    (2) Documented and handled the SaveUserData cache quirk where userData.Key ends up set to the
        LAST current key (GetUserDataKeys()[^1]) in _cache, preventing false failures while
        exposing cache-vs-DB Key divergence explicitly.
source_evidence:
  - Emby.Server.Implementations/Library/UserDataManager.cs :: SaveUserData (L50-109), GetUserDataBatch (L197-260), GetUserData (L369-377), ResolveUserDataRow (L386-404)
  - tests/Jellyfin.Server.Implementations.Tests/Library/UserDataManagerTests.cs :: GetUserData_RowsUnderCurrentAndRetiredKeys_PrefersCurrentKeyRow, SaveUserData_RowUnderRetiredKey_IsKeptInAgreement (L97-248)
expectation: >
  For a single user U and persisted item I whose GetUserDataKeys() evolves across metadata edits
  (leaving retired custom-data-key rows alongside current-key rows for the same (U.Id, I.Id)):
  (1) Read Precedence: Across both GetUserData and GetUserDataBatch (cache-warm and DB-fallback),
  rows matching an earlier key in I.GetUserDataKeys() MUST outrank later current keys and retired
  keys regardless of database insertion order; if only retired keys exist, the retired row is
  returned; if no rows exist, a default UserItemData keyed by GetUserDataKeys()[0] is returned.
  (2) Write Agreement & Retention: SaveUserData MUST update all existing same-(U, I) rows
  (current AND retired) to agree on semantic fields (Played, PlayCount, PlaybackPositionTicks,
  IsFavorite, Likes, LastPlayedDate, Rating, AudioStreamIndex, SubtitleStreamIndex) WITHOUT
  deleting retired rows, so reverting metadata to a prior key still observes the newly saved state.
  (3) Cache Coherence: A post-save cached GetUserDataBatch read MUST agree semantically with a
  fresh DB-backed GetUserData read (and record any Key discrepancy where SaveUserData mutates
  userData.Key to GetUserDataKeys()[^1] before caching).
basis: documented
alternative: >
  Retired-key rows might be treated as immutable historical snapshots rather than kept in
  agreement, or deleted on write. However, UserDataManagerTests explicitly tests
  SaveUserData_RowUnderRetiredKey_IsKeptInAgreement and comments explain retired rows exist to
  survive incomplete refreshes and delete/re-add lifecycles without resurrecting stale progress.
priority_and_reason: >
  Rank #5 (6/6). Watched state, Continue Watching resume positions, and favorites are among the
  highest-value durable user data in Jellyfin; subtle key-precedence or cache-coherence bugs
  resurrect stale playback state after metadata edits.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Fresh in-memory SQLite DB + UserDataManager with an item class supporting changing
  GetUserDataKeys() (e.g., AudioBook with mutable Album/AlbumArtist/IndexNumber/Name) and 1..2 users.
generator: >
  Generate stateful sequences over {SaveUserData(U, I, fields), MutateMetadataKeys(I, meta_k),
  RevertMetadataKeys(I, prior_meta), ClearCache, ReadSingle(U, I), ReadBatch(U, [I])}, varying
  row insertion order (retired-before-current vs current-before-retired) and multi-user presence.
input_partitions:
  - "Retired row inserted BEFORE current row; read via GetUserData and GetUserDataBatch"
  - "SaveUserData with Played=true, Position=0 while retired row has Position=111 -> revert metadata -> read (must see Played=true, Position=0)"
  - "No primary current key row, only secondary current key + retired key"
  - "SaveUserData followed immediately by warm-cache GetUserDataBatch vs cold-cache GetUserData (cache coherence)"
  - "Two users U1, U2 on same item I: saving U1 must leave U2's rows untouched"
trigger_evidence: >
  Logged ordered GetUserDataKeys() before/after metadata mutation confirming >= 1 key retired
  while I.Id stayed constant, DB row keys present before/after SaveUserData, and cache hit/miss mode.
oracle: >
  Independent model tracking map (U.Id, I.Id, customKey) -> fields plus current key list.
  - On DB-backed read: must match earliest current key present, else first existing retired row,
    else default with key = GetUserDataKeys()[0].
  - After SaveUserData: ALL existing rows in SQLite for (U.Id, I.Id) (including retired keys) must
    still exist (count non-decreasing) and match the saved semantic fields; other users unchanged.
  - After metadata reversion + fresh read: must return the latest saved semantic fields (proving
    retired rows were updated, not deleted or left stale).
  - On warm-cache read immediately after SaveUserData: semantic fields must match; log if cached
    Key == GetUserDataKeys()[^1] != GetUserDataKeys()[0] as a cache-key coherence anomaly.
smallest_plausible_counterexample: >
  (Hypothetical) AudioBook saved under key K1 with Position=111. Metadata changes to keys [K2, K3].
  SaveUserData writes Played=true, Position=0. If retired key K1 is either left at 111 OR deleted
  and metadata later reverts to K1, GetUserData returns Position=111 (stale) or default Position=0
  with Played=false (lost watched state).
positive_control: >
  (a) Implementation picking first DB row ignoring key order fails retired-before-current partition;
  (b) Implementation deleting retired rows on SaveUserData fails the metadata-reversion partition.
negative_control: >
  Item with no persisted rows returns default UserItemData keyed by GetUserDataKeys()[0]; oracle accepts.
disconfirming_test: >
  Save UserItemData on an AudioBook with 2 current keys [K_primary, K_fallback], immediately call
  GetUserDataBatch([item], user) without clearing cache, and inspect returned Key vs K_primary;
  also revert metadata after save and confirm retired row survives with updated fields.
exclusion_criteria: >
  Exclude items whose GetUserDataKeys() is empty; exclude trials where item.Id changes or
  SaveUserData is cancelled before commit.
reproduction: >
  Extend UserDataManagerTests SQLite harness to execute generated save/churn/revert/read sequences
  with and without cache clearing.
stateful_sequence:
  initial_model: "rows[(u, i, k)] = {}, currentKeys[i] = [k0, k1]."
  guarded_transitions:
    - "Save(u, i, val): upsert val for all k in currentKeys[i]; update all existing (u, i, k_old) to val (no deletions)."
    - "ChurnMetadata(i, newKeys) [len(newKeys) >= 1]: currentKeys[i] = newKeys; rows unchanged."
    - "Read(u, i, cacheMode): returns earliest matching k in currentKeys[i], else retired row, else default."
  reset: "Fresh SQLite DB and fresh UserDataManager instance per trial."
  first_observation_point: "After each Save, ChurnMetadata, RevertMetadata, and cache-warm/cold Read."
results: []
review: pending
```
