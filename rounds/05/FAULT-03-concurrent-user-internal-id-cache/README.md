# Round 5 — `FAULT-03` (`PROP-17`) Regression Tests & Local Proposed Fix

- **Status**: **Local proposed fix** *(verified against the vendored Jellyfin `12.4.0` baseline at commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`; distinct from an upstream merged fix)*.
- **Consolidated Round 4 Finding**: [`FAULT-03`](../../04/faults/FAULT-03-concurrent-user-internal-id-cache/README.md)
- **Original Round 2 / Round 3 Reports**: [`FAULT-03`](../../../faults/FAULT-03-concurrent-user-creation-internal-id-cache-poisoning.md), [`CTRL-F03` narrowing](../../03/rejected-hypotheses.md#6-ctrl-f03-refining-round-2-fault-03--permanent-cross-user-watch-state-leak-across-restarts--disproved--narrowed)
- **Linked Property**: [`PROP-17` (`rev 2`)](../../../properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md) — *Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` LRU Cache Isolation*
- **Human Review Verdict**: [Round 4 Developer Review](../../04/faults/FAULT-03-concurrent-user-internal-id-cache/review.md) — **Accepted** by both developers independently:
  - **Developer 1**: Reproduced (`Not attempted`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`High`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).
  - **Developer 2**: Reproduced (`Yes — independently`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`High`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).

---

## 1. Root Cause & Summary of Local Proposed Fix

### Root Cause
Two defects interacted to produce durable `Users.InternalId` collisions and live cross-user watch-state leakage:
1. **Unserialized `MAX(InternalId) + 1` in `UserManager.CreateUserAsync`**:
   In [`jellyfin/Jellyfin.Server.Implementations/Users/UserManager.cs`](../../../jellyfin/Jellyfin.Server.Implementations/Users/UserManager.cs#L318-L377), `CreateUserAsync` (and `InitializeAsync`) invoked `CreateUserInternalAsync`, which read `dbContext.Users.Select(u => u.InternalId).MaxAsync()` and inserted `InternalId = max + 1` without a lock, serializable transaction, or unique index on `Users.InternalId`. Concurrent `POST /Users/New` requests therefore read the same `max` and committed duplicate `Users.InternalId` values into `jellyfin.db`.
2. **Batch-LRU cache keyed by `User.InternalId` instead of `User.Id`**:
   In [`jellyfin/Emby.Server.Implementations/Library/UserDataManager.cs`](../../../jellyfin/Emby.Server.Implementations/Library/UserDataManager.cs#L96-L365), `GetCacheKey` keyed the shared `FastConcurrentLru` cache by `user.InternalId + "-" + item.Id`, whereas SQLite `UserData` rows and single-item reads (`GetUserData`) are already keyed by `user.Id` (`Guid`). Whenever two users shared a `Users.InternalId`, warming the batch cache for User A caused User B's `GetUserDataBatch` (`GET /Users/{B}/Items`) to return User A's private `Played`, `IsFavorite`, and `PlaybackPositionTicks` values.

### Local Proposed Fix
Two minimal, targeted changes were applied in `jellyfin/`:
1. **[`jellyfin/Jellyfin.Server.Implementations/Users/UserManager.cs`](../../../jellyfin/Jellyfin.Server.Implementations/Users/UserManager.cs#L53-L377)** (`_createUserLock`, `CreateUserAsync`, `InitializeAsync`, `Dispose`):
   Added a dedicated `SemaphoreSlim _createUserLock = new(1, 1)` (disposed in `Dispose(bool)`) to serialize the username-existence check, `CreateUserInternalAsync` (`MaxAsync(u => u.InternalId) + 1`), and `SaveChangesAsync` in `CreateUserAsync` and `InitializeAsync` (releasing the lock before publishing `UserCreatedEventArgs`). This eliminates concurrent `InternalId` collisions and also ensures concurrent duplicate-username requests fail cleanly with `ArgumentException` (`HTTP 400`) rather than racing into SQLite `UNIQUE` constraint violations.
2. **[`jellyfin/Emby.Server.Implementations/Library/UserDataManager.cs`](../../../jellyfin/Emby.Server.Implementations/Library/UserDataManager.cs#L96-L561)** (`GetCacheKey`, `SaveUserData`, `GetUserDataBatch`, `ClearTrackSelections`):
   Updated `GetCacheKey` to key entries by `user.Id` (`Guid`) instead of `user.InternalId` (`long`), making cross-user batch-LRU cache contamination structurally impossible even on databases that already contain legacy duplicate `Users.InternalId` rows from prior versions.

---

## 2. Permanent Regression Tests Added

1. **[`jellyfin/tests/Jellyfin.Server.Implementations.Tests/Users/UserManagerCreateUserTests.cs`](../../../jellyfin/tests/Jellyfin.Server.Implementations.Tests/Users/UserManagerCreateUserTests.cs)**:
   - `CreateUserAsync_WhenInvokedConcurrently_AssignsUniqueInternalIds` — uses a real WAL-mode SQLite file and a deterministic `DbCommandInterceptor` barrier on `MAX(...)` queries to reliably trigger the concurrent `CreateUserAsync` race on unpatched code, asserting strictly distinct persisted `InternalId`s `[1, 2, 3]`.
   - `CreateUserAsync_ConcurrentBatch_AssignsStrictlyDistinctInternalIds` — invokes 8 concurrent `CreateUserAsync` calls and asserts all 8 succeed with 8 distinct `InternalId`s in SQLite.
2. **[`jellyfin/tests/Jellyfin.Server.Implementations.Tests/Library/UserDataManagerTests.cs`](../../../jellyfin/tests/Jellyfin.Server.Implementations.Tests/Library/UserDataManagerTests.cs#L257-L296)**:
   - `GetUserDataBatch_WhenUsersShareInternalId_IsolatesBatchCacheByUserId` — constructs two distinct `User` entities sharing `InternalId = 42`, saves `Played = true, IsFavorite = true, PlaybackPositionTicks = 123456789` for `userA`, and asserts `GetUserDataBatch([item], userB)` returns clean defaults (`Played = false, IsFavorite = false, PlaybackPositionTicks = 0`).

### Exact `dotnet test` Commands
*(Run in `Release` configuration with `-p:UseArtifactsOutput=true -p:ArtifactsPath=/tmp/jf-artifacts` to keep build outputs outside the workspace and avoid the vendored `Jellyfin.CodeAnalysis` Roslyn 5.9 analyzer mismatch with the local .NET 10.0.102 SDK.)*

```bash
# Red (unpatched) targeted regression tests:
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj \
  -c Release --no-restore -p:UseArtifactsOutput=true -p:ArtifactsPath=/tmp/jf-artifacts \
  --filter "FullyQualifiedName~UserManagerCreateUserTests|FullyQualifiedName~UserDataManagerTests.GetUserDataBatch_WhenUsersShareInternalId_" \
  --logger "console;verbosity=detailed"

# Green (patched) full test project:
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj \
  -c Release --no-restore -p:UseArtifactsOutput=true -p:ArtifactsPath=/tmp/jf-artifacts \
  --logger "console;verbosity=normal"
```

---

## 3. Before vs. After Verification Results

### A. `dotnet test` Regression Suite

| Suite / Test | Before Fix (Red) | After Fix (Green) | Raw Evidence |
|---|---|---|---|
| `UserManagerCreateUserTests.CreateUserAsync_WhenInvokedConcurrently_AssignsUniqueInternalIds` | **FAIL** (`Assert.NotEqual` failed: both users got `InternalId = 2`) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `UserManagerCreateUserTests.CreateUserAsync_ConcurrentBatch_AssignsStrictlyDistinctInternalIds` | **FAIL** (`Expected: 8` distinct IDs, `Actual: 2`) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `UserDataManagerTests.GetUserDataBatch_WhenUsersShareInternalId_IsolatesBatchCacheByUserId` | **FAIL** (`Assert.False` failed: `userB` got `Played = True` from `userA`) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| Full `Jellyfin.Server.Implementations.Tests` project | — | **PASS** (`1078` passed, `0` failed, `12` pre-existing skipped) | [dotnet-test-green.txt](evidence/dotnet-test-green.txt) |

### B. End-to-End Verification (Round 4 Reproduction + Control + Fresh Boundary Cases)

A disposable local Docker image (`jellyfin-sq-patched:FAULT-03`) was built by overlaying the Release-published `Jellyfin.Server` assemblies onto the pinned Jellyfin `12.4.0` container base (`jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`) and verified via [`verify.py`](verify.py) (invoking unmodified Round 4 helpers and exact trigger conditions plus two fresh boundary cases; all temporary build directories, containers, and the disposable image were cleaned up afterwards).

| Scenario | Before Fix (Round 4 Baseline) | After Fix (Round 5 Patched Image) | Verdict |
|---|---|---|---|
| **Control** (Sequential creation of 4 users) | `0` duplicate `InternalId`s; `seq_u_1` clean (`Played=False, IsFavorite=False, Ticks=0`) | `0` duplicate `InternalId`s; `seq_u_1` clean (`Played=False, IsFavorite=False, Ticks=0`) | **PASS** |
| **Trigger** (12 concurrent `POST /Users/New` under `--cpus=0.12`) | `12/12` users collided (`InternalId=2` ×9, `InternalId=3` ×3); warm B leaked `Played=True, IsFavorite=True, Ticks=123456789`; cold restart A-first → B re-contaminated | `12/12` HTTP `200`, **`0` collisions**, **`13/13` distinct `InternalId`s (`1..13`)**, warm B clean (`Played=False, IsFavorite=False, Ticks=0`), cold restart A-first → B clean | **FIXED** |
| **Fresh Boundary 1** (Forced legacy SQLite duplicate `InternalId=999` on two users) | *(Colliding `InternalId` always leaked via batch-LRU)* | `legacy_a` shows `Played=True, IsFavorite=True, Ticks=123456789`; `legacy_b` warm batch stays clean (`Played=False, IsFavorite=False, Ticks=0`) | **PASS** |
| **Fresh Boundary 2** (6 concurrent `POST /Users/New` with identical username under `--cpus=0.12`) | *(Unserialized duplicate check could race into SQLite unique constraint error)* | Exactly `1 × HTTP 200` and `5 × HTTP 400` (`0 × HTTP 500`); single `dup_race_user` row with unique `InternalId=2` | **PASS** |

Raw E2E verification artifacts:
- [evidence/e2e-verify-stdout.txt](evidence/e2e-verify-stdout.txt)
- [evidence/e2e-verify-summary.json](evidence/e2e-verify-summary.json)

---

## 4. Remaining Limitations & Edge Cases

- **No schema migration added**: To keep this local proposed fix minimal and non-disruptive for existing databases that may already contain duplicate `Users.InternalId` values, no EF Core unique-index migration was added on `Users.InternalId`. Process-local serialization via `_createUserLock` prevents duplicate `InternalId`s within a Jellyfin server instance (Jellyfin's SQLite server is single-instance), and keying `UserDataManager`'s batch-LRU cache by `User.Id` (`Guid`) protects even pre-corrupted databases from cross-user watch-state leakage.
- **Database repair**: Pre-existing duplicate `Users.InternalId` rows created before applying this patch remain unchanged in SQLite unless separately migrated, though `UserDataManager` no longer depends on `Users.InternalId` for isolation.
