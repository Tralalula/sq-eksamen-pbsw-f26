[← Property Catalogue Index](../property-catalog.md) · [← PROP-16](PROP-16-failed-migration-rollback-sqlite-wal.md) · [PROP-18 →](PROP-18-syncplay-waiting-state-retention-broadcast.md)

# `PROP-17` — Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` LRU Cache Isolation

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `2`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$rewindvm`, `$hegel`
- **Independent origin(s)**: [RESEARCHER-06-P04 (Google Gemini research subagent #2)](../discovery/submissions/researcher-06.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-17
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Concurrency race & cross-user privacy/state leakage via cache-key collision
provenance:
  independent_origins:
    - RESEARCHER-06-P04 (Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 adopted critic-openai-b's two-phase design: (1) deterministic cache-isolation probe
    confirming GET /Users/{u2}/Items exercises GetUserDataBatch and `_cache`, and (2) concurrent
    POST /Users/New schedule exploration asserting strict InternalId uniqueness in SQLite.
source_evidence:
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: CreateUserInternalAsync (L317-330), CreateUserAsync (L343-363) — computes `max(InternalId) + 1` with no lock or serializable transaction
  - src/Jellyfin.Database/Jellyfin.Database.Implementations/ModelConfiguration/UserConfiguration.cs :: Configure (L13-57) — unique indexes on Username/NormalizedUsername, NO unique index on InternalId
  - Emby.Server.Implementations/Library/UserDataManager.cs :: GetCacheKey (L363-366), SaveUserData (L96-99), GetUserDataBatch (L204-217, L255-256) — keys FastConcurrentLru `_cache` solely by `internalUserId + "-" + itemId`
  - Jellyfin.Server.Implementations/Extensions/ServiceCollectionExtensions.cs (L100) — default `DatabaseLockingBehaviorTypes.NoLock`
expectation: >
  Given a running Jellyfin server with seeded item I and admin caller:
  (1) Concurrent Creation Uniqueness: When k >= 2 concurrent POST /Users/New requests create users
  with distinct valid usernames, every committed user row MUST have a strictly unique `InternalId`
  in SQLite (partial failure with clean contention error is permitted; duplicate `InternalId` is NEVER permitted).
  (2) Cross-User UserData Isolation: Writing UserData (Played, IsFavorite, PlaybackPositionTicks)
  for created user U_a on item I MUST NEVER leak into any other user U_b's read of item I via
  `UserDataManager.GetUserDataBatch` / `GET /Users/{U_b}/Items` (warm cache).
basis: documented
alternative: >
  Transient contention errors on one of two concurrent user-creation requests are acceptable if no
  duplicate InternalId is committed; there is NO legitimate explanation for two users sharing an
  InternalId or leaking each other's watch history/favorites via `_cache`.
priority_and_reason: >
  High (5/6). Permanent silent DB corruption that causes persistent cross-user watch-history and
  favorite leakage across server restarts until manual SQLite repair.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [rewindvm, hegel]
preconditions: >
  Running Jellyfin server (default NoLock SQLite) with 1 admin and 1 seeded Movie item I.
generator: >
  Release k in {2, 4, 8} barrier-synchronized concurrent POST /Users/New requests with distinct
  usernames (including after a prior user deletion); then have U_0 mark item I favorite + played
  + PositionTicks=600_000_000 and query GET /Users/{U_j}/Items for every other created user U_j.
input_partitions:
  - "k = 2 concurrent POST /Users/New on fresh 1-user DB"
  - "k = 4..8 concurrent POST /Users/New bursts (repeated across schedule forks)"
  - "Concurrent creation after deleting a prior user (max+1 with gap)"
  - "Sequential baseline control: k = 2 sequential creations (must yield distinct InternalIds & zero leak)"
trigger_evidence: >
  Client intervals of >= 2 successful (HTTP 200) POST /Users/New calls overlap (max(start) < min(end)),
  SaveUserData for U_0 returned 200, and GET /Users/{U_j}/Items returned item I via GetUserDataBatch
  while server cache remained warm.
oracle: >
  (1) SQLite query `SELECT InternalId, COUNT(*) FROM Users GROUP BY InternalId HAVING COUNT(*) > 1;`
      MUST return 0 rows.
  (2) Every U_j (j != 0) reading item I via GET /Users/{U_j}/Items MUST observe Played == false,
      IsFavorite == false, PlaybackPositionTicks == 0.
smallest_plausible_counterexample: >
  (Hypothetical) Concurrent POST /Users/New for "alice" and "bob" both read max(InternalId)=1 and
  commit InternalId=2. Alice marks Movie M Favorite=true, Position=600_000_000 -> cached under
  "2-<M.Id>". Bob calls GET /Users/{bobId}/Items -> GetUserDataBatch returns Alice's cache entry.
positive_control: >
  Directly seeding two users with identical InternalId=2 in a probe confirms GetUserDataBatch leaks
  Alice's state to Bob (validating the cache-leak observation point).
negative_control: >
  Sequential creation yields InternalId=2 and 3; Bob observes default unplayed UserData; oracle accepts.
disconfirming_test: >
  Run 200 barrier bursts (or RewindVM single-vCPU schedule forks interleaving MaxAsync before
  SaveChangesAsync) and verify 0 duplicate InternalIds in SQLite.
exclusion_criteria: >
  Exclude trials with < 2 successful distinct creations or non-overlapping request intervals.
reproduction: >
  Disposable Jellyfin fixture + RewindVM schedule forking (or multi-client barrier burst) +
  direct sqlite3 InternalId check and Alice-write / Bob-read probe.
schedule_variation:
  permitted_outcomes: "All k succeed with distinct InternalIds, or subset succeeds with distinct InternalIds and others fail cleanly with contention error."
  overlap_witness: "Overlapping wall-clock intervals [start_i, end_i]; in RewindVM, two threads passing CreateUserInternalAsync MaxAsync before either commits."
  replay_conditions: "Fresh DB fixture per run; deterministic single-vCPU replay via RewindVM."
results: []
review: pending
```
