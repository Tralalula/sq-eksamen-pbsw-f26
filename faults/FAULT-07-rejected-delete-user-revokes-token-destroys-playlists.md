# `FAULT-07` — Rejected `DELETE /Users/{soleAdminId}` Revokes Admin Token and Permanently Deletes Private Playlists

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-07`
- **Linked property**: [`PROP-03`](../properties/PROP-03-atomic-rejection-delete-user.md) (`rev 2` — Top-6 Shortlist Rank #3)
- **Severity / User Impact**: **Critical** — 100% deterministic destructive side effects on a rejected API request. Attempting to delete the sole administrator fails with `HTTP 400`, yet immediately revokes the administrator's own active token (`401`) and permanently deletes all of their private playlists (`404`).
- **Expected behaviour**: When `DELETE /Users/{userId}` is rejected because deleting the target user would violate the last-user or last-administrator guard, zero destructive side effects may occur: the target user's active tokens and playlists must remain completely intact.
- **Basis**: Documented rejection guard in `Jellyfin.Server.Implementations/Users/UserManager.cs` (`DeleteUserAsync` L388-408) paired with inverted operation ordering in `Jellyfin.Api/Controllers/UserController.cs` (`DeleteUser` L150-166 calls `_sessionManager.RevokeUserTokens` and `_playlistManager.RemovePlaylistsAsync` *before* `_userManager.DeleteUserAsync`).
- **Competing interpretation**: None. There is no legitimate product rationale for a rejected `DELETE` request to log out the surviving sole administrator and permanently destroy their private playlists.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `af65ef73-f65c-4890-9626-bf84e9c59f7c`, Hegel `0.6.8`, `seed=125`)

## Minimal Reproduction

1. On a server with sole administrator `admin` (active session token `T_A`) and an API key for observation, create private playlist `"SoleAdminSecretMix"` (`POST /Playlists`, `IsPublic: false`, containing 2 episodes -> `HTTP 200`, `playlistId = 3075c0595ba6d2f88e2d5781dd99837d`).
2. Confirm `GET /Users/Me` with `T_A` returns `HTTP 200` and `GET /Playlists/{playlistId}/Items?userId={adminId}` returns `HTTP 200`.
3. Issue `DELETE /Users/{adminId}` (returns **`HTTP 400`** because `admin` is the sole administrator).
4. Immediately check `GET /Users/{adminId}` (via API key), `GET /Users/Me` (with `T_A`), and `GET /Playlists/{playlistId}/Items?userId={adminId}` (via API key).

## Trigger Evidence, Observations & Independent Oracle

- **Trigger verified**: `DELETE /Users/{adminId}` was rejected (`HTTP 400`, `"Error processing request."`), and `GET /Users/{adminId}` confirmed `admin` still exists in the database (`admin_still_exists: true`).
- **Observed violations**:
  - `GET /Users/Me` with `T_A` changed from `HTTP 200` -> **`HTTP 401`** (sole admin's active token was revoked!).
  - `GET /Playlists/3075c0595ba6d2f88e2d5781dd99837d/Items` changed from `HTTP 200` -> **`HTTP 404`** (private playlist was permanently deleted!).

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `af65ef73-f65c-4890-9626-bf84e9c59f7c` | Hegel `0.6.8` stateful check | `seed=125`, sole admin + private playlist `3075c059...` | Yes (`DELETE -> 400`, `admin_still_exists: true`) | `GET /Users/Me` -> **`401`**; `GET /Playlists/{id}/Items` -> **`404`** | **VIOLATION** | `campaign2_hegel_api_v2.json` (`PROP-03`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
