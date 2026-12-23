# Round 5 — `FAULT-07` (`PROP-03`) Regression Tests & Local Proposed Fix

- **Status**: **Local proposed fix** *(verified against the vendored Jellyfin `12.4.0` baseline at commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`; distinct from an upstream merged fix)*.
- **Consolidated Round 4 Finding**: [`FAULT-07` (merged with `FAULT-R3-04`)](../../04/faults/FAULT-07-rejected-admin-delete-side-effects/README.md)
- **Original Round 2 / Round 3 Reports**: [`FAULT-07`](../../../faults/FAULT-07-rejected-delete-user-revokes-token-destroys-playlists.md), [`FAULT-R3-04`](../../03/faults/FAULT-R3-04-sole-admin-delete-webui-reachability-ejection.md)
- **Linked Property**: [`PROP-03` (`rev 2`)](../../../properties/PROP-03-atomic-rejection-delete-user.md) — *Atomic Rejection on `DELETE /Users/{userId}` (Zero Pre-Validation Token or Playlist Destruction)*
- **Human Review Verdict**: [Round 4 Developer Review](../../04/faults/FAULT-07-rejected-admin-delete-side-effects/review.md) — **Accepted** by both developers independently:
  - **Developer 1**: Reproduced (`Yes — independently`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`High`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).
  - **Developer 2**: Reproduced (`Yes — independently`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`High`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).

---

## 1. Root Cause & Summary of Local Proposed Fix

### Root Cause
In [`jellyfin/Jellyfin.Api/Controllers/UserController.cs`](../../../jellyfin/Jellyfin.Api/Controllers/UserController.cs#L155-L167), `DeleteUser` executed two irreversible teardown operations **before** calling `_userManager.DeleteUserAsync(userId)`:
1. `_sessionManager.RevokeUserTokens(user.Id, null)` revoked all active tokens for the target user.
2. `_playlistManager.RemovePlaylistsAsync(userId)` permanently deleted private playlists and reassigned shared playlists.

Only afterwards did `UserManager.DeleteUserAsync` validate the last-user (`userCount == 1` → `InvalidOperationException`, HTTP `500`) and last-administrator (`adminCount == 1` → `ArgumentException`, HTTP `400`) guards. As a result, a rejected delete request kept the sole administrator account intact while revoking their live session token (forcing `#/login` ejection in the Web UI) and permanently deleting their private playlists from SQLite.

Additionally, [`PlaylistManager.GetUserPlaylists(Guid userId)`](../../../jellyfin/Emby.Server.Implementations/Playlists/PlaylistManager.cs#L172-L181) called `_userManager.GetUserById(userId)` followed by `playlistsFolder.GetChildren(user, true)`, which throws `ArgumentNullException` if called after `DeleteUserAsync(userId)` has already removed the `User` row from the database.

### Local Proposed Fix
Two minimal, targeted changes were applied in `jellyfin/`:
1. **[`jellyfin/Jellyfin.Api/Controllers/UserController.cs`](../../../jellyfin/Jellyfin.Api/Controllers/UserController.cs#L163-L165)** (`DeleteUser`):
   Reordered execution so `await _userManager.DeleteUserAsync(userId).ConfigureAwait(false)` runs **before** `_sessionManager.RevokeUserTokens(user.Id, null)` and `_playlistManager.RemovePlaylistsAsync(userId)`. If the last-user or last-administrator guard rejects deletion, neither token revocation nor playlist cleanup runs.
2. **[`jellyfin/Emby.Server.Implementations/Playlists/PlaylistManager.cs`](../../../jellyfin/Emby.Server.Implementations/Playlists/PlaylistManager.cs#L172-L183)** (`GetUserPlaylists`):
   Replaced `_userManager.GetUserById(userId)` + `playlistsFolder.GetChildren(user, true)` with `_libraryManager.GetItemList(...)` filtered by `p.OwnerUserId.Equals(userId)` (matching the query pattern already used in `PlaylistManager.GetPlaylists`), so post-deletion playlist cleanup works without requiring the deleted `User` record to still exist and operates strictly on playlists owned by the deleted user.

---

## 2. Permanent Regression Tests Added

1. **[`jellyfin/tests/Jellyfin.Api.Tests/Controllers/UserControllerTests.cs`](../../../jellyfin/tests/Jellyfin.Api.Tests/Controllers/UserControllerTests.cs#L112-L167)**:
   - `DeleteUser_WhenLastUserRejected_DoesNotRevokeTokensOrRemovePlaylists` — verifies `InvalidOperationException` propagates and neither `RevokeUserTokens` nor `RemovePlaylistsAsync` is called.
   - `DeleteUser_WhenLastAdminRejected_DoesNotRevokeTokensOrRemovePlaylists` — verifies `ArgumentException` propagates and neither `RevokeUserTokens` nor `RemovePlaylistsAsync` is called.
   - `DeleteUser_WhenAllowed_DeletesUserBeforeRevokingTokensAndRemovingPlaylists` — verifies exact call ordering `["DeleteUserAsync", "RevokeUserTokens", "RemovePlaylistsAsync"]` and `NoContentResult` for permitted deletions.
2. **[`jellyfin/tests/Jellyfin.Server.Implementations.Tests/Playlists/PlaylistManagerTests.cs`](../../../jellyfin/tests/Jellyfin.Server.Implementations.Tests/Playlists/PlaylistManagerTests.cs#L51-L107)**:
   - `RemovePlaylistsAsync_WhenOwnerAlreadyDeleted_RemovesOnlyOwnedPrivatePlaylists` — verifies `RemovePlaylistsAsync(deletedUserId)` succeeds when `_userManager.GetUserById(deletedUserId)` returns `null` (post-`DeleteUserAsync`), deletes only the deleted user's private playlist, and leaves another user's private playlist untouched.

### Exact `dotnet test` Commands
*(Release configuration avoids the vendored `Jellyfin.CodeAnalysis` Roslyn 5.9 analyzer mismatch with the local .NET 10.0.102 SDK's 5.0 compiler while running all unit tests.)*

```bash
# Red (unpatched) targeted regression tests:
dotnet test jellyfin/tests/Jellyfin.Api.Tests/Jellyfin.Api.Tests.csproj -c Release --no-restore \
  --filter "FullyQualifiedName~UserControllerTests.DeleteUser_" --logger "console;verbosity=detailed"
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj -c Release --no-restore \
  --filter "FullyQualifiedName~PlaylistManagerTests.RemovePlaylistsAsync_" --logger "console;verbosity=detailed"

# Green (patched) full test projects:
dotnet test jellyfin/tests/Jellyfin.Api.Tests/Jellyfin.Api.Tests.csproj -c Release --no-restore --logger "console;verbosity=normal"
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj -c Release --no-restore --logger "console;verbosity=normal"
```

---

## 3. Before vs. After Verification Results

### A. `dotnet test` Regression Suites

| Suite / Test | Before Fix (Red) | After Fix (Green) | Raw Evidence |
|---|---|---|---|
| `UserControllerTests.DeleteUser_WhenLastUserRejected_DoesNotRevokeTokensOrRemovePlaylists` | **FAIL** (`RevokeUserTokens` invoked 1 time) | **PASS** | [Red](evidence/dotnet-test-red-api.txt) · [Green](evidence/dotnet-test-green-api.txt) |
| `UserControllerTests.DeleteUser_WhenLastAdminRejected_DoesNotRevokeTokensOrRemovePlaylists` | **FAIL** (`RevokeUserTokens` invoked 1 time) | **PASS** | [Red](evidence/dotnet-test-red-api.txt) · [Green](evidence/dotnet-test-green-api.txt) |
| `UserControllerTests.DeleteUser_WhenAllowed_DeletesUserBeforeRevokingTokensAndRemovingPlaylists` | **FAIL** (Expected `"DeleteUserAsync"` at index 0, Actual `"RevokeUserTokens"`) | **PASS** | [Red](evidence/dotnet-test-red-api.txt) · [Green](evidence/dotnet-test-green-api.txt) |
| `PlaylistManagerTests.RemovePlaylistsAsync_WhenOwnerAlreadyDeleted_RemovesOnlyOwnedPrivatePlaylists` | **FAIL** (`ArgumentNullException: Value cannot be null. (Parameter 'user')` at `Folder.cs:1513`) | **PASS** | [Red](evidence/dotnet-test-red-playlist.txt) · [Green](evidence/dotnet-test-green-server-impl.txt) |
| Full `Jellyfin.Api.Tests` project | — | **PASS** (`159 / 159` passed, `0` failed) | [dotnet-test-green-api.txt](evidence/dotnet-test-green-api.txt) |
| Full `Jellyfin.Server.Implementations.Tests` project | — | **PASS** (`1075` passed, `0` failed, `12` pre-existing skipped) | [dotnet-test-green-server-impl.txt](evidence/dotnet-test-green-server-impl.txt) |

### B. End-to-End Verification (Round 4 Reproduction + Controls + Boundary Cases)

A disposable local Docker image (`jellyfin-sq-patched:FAULT-07`) was built by overlaying the Release-published `Jellyfin.Server` assemblies onto the pinned Jellyfin `12.4.0` container base (`jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`) and exercised via [`verify.py`](verify.py) (which invokes the unmodified Round 4 reproduction functions plus two fresh boundary cases; all temporary build directories, containers, and the disposable image were cleaned up afterwards).

| Scenario | Before Fix (Round 4 Baseline) | After Fix (Round 5 Patched Image) | Verdict |
|---|---|---|---|
| **Stratum 1** (`userCount == 1`, sole user `DELETE`) | `DELETE=500`, old token `/Users/Me=401`, `SoleUserSecretMix` DB `True -> False`, API `404` | `DELETE=500`, old token `/Users/Me=200`, `SoleUserSecretMix` DB `True -> True`, API `200` | **FIXED** |
| **Control** (`adminCount == 2`, delete `admin2`) | `DELETE=204`, `admin1 /Users/Me=200`, `admin2 GET=404` | `DELETE=204`, `admin1 /Users/Me=200`, `admin2 GET=404` | **PASS** |
| **Stratum 2** (`adminCount == 1, userCount == 2`, sole admin `DELETE`) | `DELETE=400`, old token `/Users/Me=401`, `AdminWeekendMix` DB `True -> False`, API `404` | `DELETE=400`, old token `/Users/Me=200`, `AdminWeekendMix` DB `True -> True`, API `200` | **FIXED** |
| **Fresh Boundary 1** (`adminCount == 2`, both admins own private playlists; delete `admin2`) | *(Not in Round 4; naive reorder without `PlaylistManager` fix crashes with `ArgumentNullException`)* | `DELETE=204`, `admin1 /Users/Me=200`, `admin2` token `401`, `Admin1PrivateMix` DB `True -> True` (API `200`), `Admin2PrivateMix` DB `True -> False` | **PASS** |
| **Fresh Boundary 2** (Two consecutive rejected sole-admin `DELETE` calls with both private & shared playlists) | *(New boundary check)* | `DELETE1=400` (`me=200`), `DELETE2=400` (`me=200`), both `SoleAdminPrivate` and `SoleAdminShared` intact in DB & API (`200`), `viewer` preserved in shares | **PASS** |

Raw E2E verification artifacts:
- [evidence/e2e-verify-stdout.txt](evidence/e2e-verify-stdout.txt)
- [evidence/e2e-verify-summary.json](evidence/e2e-verify-summary.json)

---

## 4. Remaining Limitations & Edge Cases

- **Web UI affordance**: The shipped `jellyfin-web` frontend (a separate upstream repository) still renders the **Delete** menu item on the sole administrator's card in `#/dashboard/users`; however, clicking it now receives `HTTP 400` with zero server-side side effects (no token revocation, no forced `#/login` ejection, and no playlist loss).
- **HTTP status code parity (`500` vs `400`)**: `UserManager.DeleteUserAsync` continues to throw `InvalidOperationException` (`HTTP 500`) when `userCount == 1` and `ArgumentException` (`HTTP 400`) when `adminCount == 1 && userCount >= 2`. Keeping existing exception types preserves minimal change scope as specified in `PROP-03` (`rev 2`).
- **Crash window after `DeleteUserAsync`**: Because `DeleteUserAsync`, `RevokeUserTokens`, and `RemovePlaylistsAsync` span separate subsystems (SQLite `Users`, in-memory/persisted `Devices`, and `LibraryManager` playlist files), a hard server crash between `DeleteUserAsync` and `RemovePlaylistsAsync` on an *allowed* deletion could leave orphaned playlists owned by the deleted user ID, though rejected deletions can never reach teardown.
