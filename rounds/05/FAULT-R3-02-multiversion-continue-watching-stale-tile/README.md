# Round 5 — `FAULT-R3-02` (`PROP-07`) Regression Tests & Local Proposed Fix

- **Status**: **Local proposed fix** *(verified against the vendored Jellyfin `12.4.0` baseline at commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`; distinct from an upstream merged fix)*.
- **Consolidated Round 4 Finding**: [`FAULT-R3-02`](../../04/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/README.md)
- **Original Round 3 Report**: [`FAULT-R3-02`](../../03/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile.md)
- **Linked Property**: [`PROP-07` (`rev 2`)](../../../properties/PROP-07-multi-version-resume-watched-state-dto-parity.md) — *Multi-Version Media Aggregate Resume & Watched-State Consistency*
- **Human Review Verdict**: [Round 4 Developer Review](../../04/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/review.md) — **Accepted** by both developers independently:
  - **Developer 1**: Reproduced (`Yes — independently`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`Medium`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).
  - **Developer 2**: Reproduced (`Yes — independently`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`Medium`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).

---

## 1. Root Cause & Summary of Local Proposed Fix

### Root Cause
In [`jellyfin/Jellyfin.Server.Implementations/Item/BaseItemRepository.TranslateQuery.cs`](../../../jellyfin/Jellyfin.Server.Implementations/Item/BaseItemRepository.TranslateQuery.cs#L554-L615), the `IsResumable` SQL filter restricted its version-group sibling-elimination subquery to `inProgressIds` (`ud.PlaybackPositionTicks > 0`). Completed versions (`ud.Played == true && ud.PlaybackPositionTicks == 0`) were excluded from the sibling check — directly contradicting [`UserDataManager.GetResumeUserDataBatch`](../../../jellyfin/Emby.Server.Implementations/Library/UserDataManager.cs#L339-L349) (`data.PlaybackPositionTicks > 0 || data.Played`).

As a result, when a user had an older partial resume position on one version (`t1`) and finished watching a merged alternate version (`t2 > t1`), DTO aggregation reported `Played = true, PlaybackPositionTicks = 0` while `GET /Users/{uid}/Items/Resume` kept returning the stale in-progress version across reloads and cold restarts.

### Local Proposed Fix
One minimal, targeted change was applied in `jellyfin/`:
- **[`jellyfin/Jellyfin.Server.Implementations/Item/BaseItemRepository.TranslateQuery.cs`](../../../jellyfin/Jellyfin.Server.Implementations/Item/BaseItemRepository.TranslateQuery.cs#L579-L621)**:
  - Defined `playedOrInProgress` (`ud.UserId == userId && (ud.PlaybackPositionTicks > 0 || ud.Played)`) and a shared `isNotSupersededBySibling` predicate used by both `isResumable == true` and `isResumable == false`.
  - An in-progress version is retained in Continue Watching only if no sibling in the same version group has a greater `LastPlayedDate` (`?? DateTime.MinValue`, matching `VersionPlaybackSelector`) across `playedOrInProgress`, or ties as a completed sibling (`Played && PlaybackPositionTicks == 0`) or smaller `Id`.
  - Starting a newer rewatch on any version (`t3 > t2`) still re-enters Continue Watching cleanly because `t3 > t2`.

---

## 2. Permanent Regression Tests Added

- **[`jellyfin/tests/Jellyfin.Server.Implementations.Tests/Item/BaseItemRepositoryPlayedVersionTests.cs`](../../../jellyfin/tests/Jellyfin.Server.Implementations.Tests/Item/BaseItemRepositoryPlayedVersionTests.cs#L98-L191)**:
  - `IsResumable_DropsMultiVersionMovieWhenNewerAlternateCompleted` — primary partial at `t1`, alternate completed at `t2 > t1`: asserts neither appears in `IsResumable = true`, and primary appears in `IsResumable = false`.
  - `IsResumable_DropsMultiVersionMovieWhenNewerPrimaryCompletedWhileAlternateInProgress` — symmetric reverse direction (alternate partial at `t1`, primary completed at `t2 > t1`): asserts neither appears in `IsResumable = true`.
  - `IsResumable_KeepsMultiVersionMovieWhenRewatchingPrimaryAfterOlderAlternateCompletion` — alternate completed at `t1`, primary rewatched at `t2 > t1`: asserts primary remains in `IsResumable = true`.
  - `IsResumable_KeepsMostRecentInProgressVersionWhenBothVersionsInProgress` — positive control (primary partial at `t1`, alternate partial at `t2 > t1`): asserts only the newer alternate appears in `IsResumable = true`.

### Exact `dotnet test` Commands
```bash
# Red (unpatched) targeted regression tests:
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj \
  -c Release --no-restore -p:UseArtifactsOutput=true -p:ArtifactsPath=/tmp/jf-artifacts \
  --filter "FullyQualifiedName~BaseItemRepositoryPlayedVersionTests.IsResumable_" \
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
| `IsResumable_DropsMultiVersionMovieWhenNewerAlternateCompleted` | **FAIL** (primary ID remained in `resumable`) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `IsResumable_DropsMultiVersionMovieWhenNewerPrimaryCompletedWhileAlternateInProgress` | **FAIL** (alternate ID remained in `resumable`) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `IsResumable_KeepsMultiVersionMovieWhenRewatchingPrimaryAfterOlderAlternateCompletion` | **PASS** (positive control) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `IsResumable_KeepsMostRecentInProgressVersionWhenBothVersionsInProgress` | **PASS** (positive control) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| Full `Jellyfin.Server.Implementations.Tests` project | — | **PASS** (`1091` passed, `0` failed, `12` pre-existing skipped) | [dotnet-test-green.txt](evidence/dotnet-test-green.txt) |

### B. End-to-End Verification (Round 4 Reproduction + Controls + Fresh Boundary Cases)

A disposable local Docker image (`jellyfin-sq-patched:FAULT-R3-02`) was built by overlaying the Release-published `Jellyfin.Server` assemblies onto the pinned Jellyfin `12.4.0` container base (`jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`) and exercised via [`verify.py`](verify.py) (reusing unmodified Round 4 helpers; all temporary build directories, containers, and the disposable image were cleaned up afterwards).

| Scenario | Before Fix (Round 4 Baseline) | After Fix (Round 5 Patched Image) | Verdict |
|---|---|---|---|
| **Control A** (Single-version `ControlMovie_Single` completed at `t2`) | Cleared from `/Items/Resume` | Cleared from `/Items/Resume` | **PASS** |
| **Control B** (Single vs Batch DTO parity) | Both `Played=True, Ticks=0` | Both `Played=True, Ticks=0` | **PASS** |
| **Trigger** (Merged alternate `Solaris_HD` completed at `t2 > t1` + cold restart) | `/Items/Resume=['Solaris_UHD']` immediately AND `['Solaris_UHD']` after cold restart | `/Items/Resume=[]` immediately AND **`[]`** after cold restart | **FIXED** |
| **Fresh Boundary 1** (Rewatch primary `Solaris_UHD` at `t3 > t2`) | *(New boundary check)* | `/Items/Resume=['Solaris_UHD']` cleanly re-enters Continue Watching | **PASS** |
| **Fresh Boundary 2** (Reverse direction: alternate partial at `t4 > t3`, then primary completed at `t5 > t4`) | *(Symmetric bug existed in baseline SQL)* | `t4`: `['Solaris_HD']` (single entry); `t5`: **`[]`** | **PASS** |

Raw E2E verification artifacts:
- [evidence/e2e-verify-stdout.txt](evidence/e2e-verify-stdout.txt)
- [evidence/e2e-verify-summary.json](evidence/e2e-verify-summary.json)

---

## 4. Remaining Limitations & Edge Cases

- **Completed sibling with `NULL` `LastPlayedDate`**: If an alternate version is marked `Played = true` with `LastPlayedDate = null` (via a direct API payload omitting `LastPlayedDate`) while the primary has a non-null `LastPlayedDate = t1`, `t1 > DateTime.MinValue` keeps the newer timestamped partial progress active (matching `VersionPlaybackSelector.SelectMostRecentlyPlayed` semantics). Standard Jellyfin playback and `MarkPlayed` always set a current UTC `LastPlayedDate`.
- **Series/Season folder resumability**: `folderIsResumableFilter` (`TranslateQuery.cs:565–577`) handles TV series/season containers separately via `inProgressLeafItems`; this fix scopes strictly to leaf item Continue Watching (`IsResumable`) queries without altering container semantics (verified by existing `IsResumable_DropsASeriesWhoseLastEpisodeWasPlayedThroughAnAlternateVersion`).
