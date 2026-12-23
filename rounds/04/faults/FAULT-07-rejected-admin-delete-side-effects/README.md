# `FAULT-07` (Merged with `FAULT-R3-04`) — Rejected Sole-Admin Delete Revokes Active Token, Ejects Shipped Web UI to `#/login`, and Permanently Deletes Private Playlists

- **Consolidated Package ID**: `FAULT-07` *(consolidates Round 2 [`FAULT-07`](../../../../faults/FAULT-07-rejected-delete-user-revokes-token-destroys-playlists.md) and Round 3 [`FAULT-R3-04`](../../../03/faults/FAULT-R3-04-sole-admin-delete-webui-reachability-ejection.md) + [`CTRL-F07`](../../../03/harnesses/slot3_r2_disconfirming_controls.py))*
- **Linked Property**: [`PROP-03`](../../../../properties/PROP-03-atomic-rejection-delete-user.md) (`rev 2`, Tier 1 Rank #3)
- **Category**: Functional correctness / Destructive pre-guard side effects (API + Shipped Web UI)
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** — All 3 strata (`userCount==1` HTTP `500`, `adminCount==1 & userCount==2` HTTP `400`, and `adminCount==2` HTTP `204` clean control) plus real Chrome Web UI capture (`#/dashboard/users` → Delete → `#/login` ejection + durable SQLite deletion) reproduced cleanly from fresh state.

---

## 1. What Is Wrong (Plain Language)

In `UserController.DeleteUser`, Jellyfin executes two destructive side effects **before** calling `UserManager.DeleteUserAsync`, which is where the last-user and last-administrator protection guards live:
1. `_sessionManager.RevokeUserTokens(user.Id, null)` — immediately revokes all active access tokens for the target user.
2. `_playlistManager.RemovePlaylistsAsync(userId)` — permanently deletes all of the user's private unshared playlists (and in source code, transfers ownership of shared playlists).

Only **after** those irreversible actions have already completed does `DeleteUserAsync` check whether deleting the user is allowed and throw `InvalidOperationException` (`HTTP 500` when `userCount == 1`) or `ArgumentException` (`HTTP 400` when `adminCount == 1 && userCount >= 2`).

Furthermore, Jellyfin's shipped Web UI (`#/dashboard/users`) renders an **active Delete button** inside the `...` context menu on the sole administrator's own user card. Clicking `...` → **Delete** → **Confirm** triggers the rejected `DELETE` (`HTTP 400`), forcibly ejects the administrator to `#/login` on the next request (`401`), and leaves their private playlists permanently deleted from SQLite (`0` rows; `HTTP 404` even after fresh re-login).

---

## 2. Why a User or Developer Might Care

A rejected `DELETE` request (`400`/`500`) that keeps the user account intact should never silently log out the sole administrator and permanently destroy their private playlists. Because the shipped Web UI exposes an active Delete menu option directly on the sole admin card, an administrator can trigger irreversible playlist loss in 3 clicks without crafting any raw API call.

---

## 3. Proposed Property & Justification

- **Property (`PROP-03`, rev 2)**: *Atomic Rejection on `DELETE /Users/{userId}` (Zero Pre-Validation Token or Playlist Destruction)*
- **Rule**: When `DELETE /Users/{A.Id}` is rejected because `A` is the sole user or sole administrator, `A` must remain intact with unchanged permissions, `A`'s active token must remain valid (`GET /Users/Me → 200`), and all playlists owned by `A` must remain intact in SQLite and via API.
- **Justification**: Explicitly documented rejection guards (`"The last remaining user cannot be deleted."` / `"There must be at least one user in the system with administrative access."`); executing irreversible teardown before validation is unambiguously an ordering defect.

---

## 4. Expected vs. Observed Behaviour

| Stratum / Control | Expected Behaviour | Observed Behaviour (Jellyfin `12.4.0`, Verified Fresh) |
|---|---|---|
| **Control (`adminCount == 2`)** | Deleting expendable `admin2` returns `204`; `admin1` token remains `200`; `admin2` returns `404`. | **PASS**: `DELETE=204`, `admin1 /Users/Me=200`, `admin2 GET=404`. |
| **Stratum 1 (`userCount == 1`)** | Rejected with error; sole admin token stays `200`; private playlist `SoleUserSecretMix` stays in SQLite & API (`200`). | **VIOLATION**: `DELETE=500` (`InvalidOperationException`); old token `/Users/Me` → **`401`**; private playlist deleted from SQLite (`pre_db=True → post_db=False`) and returns **`404`** after fresh re-login. |
| **Stratum 2 (`adminCount == 1, userCount == 2` + Chrome Web UI)** | Either Web UI disables Delete on sole admin OR rejected `400` causes zero side effects (session & `AdminWeekendMix` preserved). | **VIOLATION**: `#/dashboard/users` exposes active **Delete** on sole admin card → Chrome sends `DELETE` → **`HTTP 400`** → old token **`401`** → Chrome forcibly ejected to **`#/login`** → `AdminWeekendMix` permanently gone in SQLite (`post_db=False`) and **`404`** after re-login. |

---

## 5. Minimal Reproduction Steps

Run the single self-contained command from the repository root:

```bash
# Stratified API + SQLite control matrix (500 / 400 / 204):
./rounds/04/faults/FAULT-07-rejected-admin-delete-side-effects/reproduce

# With live Chrome Web UI capture (video + screenshots of #/dashboard/users -> Delete -> #/login):
./rounds/04/faults/FAULT-07-rejected-admin-delete-side-effects/reproduce \
  --media-dir /tmp/fault07-media
```

What the command does automatically:
1. Stratum 1: Boots a fresh 1-user container, creates private playlist `SoleUserSecretMix`, issues `DELETE /Users/{adminId}`, checks `500`, old token `401`, re-login, API `404`, and SQLite `BaseItems` count (`0`).
2. Control: Boots a fresh 2-admin container, deletes `admin2` (`204`), verifies `admin1` stays `200`.
3. Stratum 2: Boots a fresh 2-user (`admin` + `viewer`) container with private playlist `AdminWeekendMix`, triggers Delete (via Chrome `#/dashboard/users` when `--media-dir` is given, or API), verifies `400`, `401`, Web UI `#/login` ejection, and durable SQLite deletion (`post_db=False`, `404` after re-login), prints Expected vs Actual, and cleans up.

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- **Prerequisites**: `docker`, `python3` (stdlib only), `ffmpeg`, `sqlite3`; optional `--media-dir` also uses `Xvfb` and `google-chrome` / `chromium`.

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Jellyfin.Api/Controllers/UserController.cs`:
  - `DeleteUser` **L155–167**: Calls `_sessionManager.RevokeUserTokens(user.Id, null)` (**L163**) and `_playlistManager.RemovePlaylistsAsync(userId)` (**L164**) **before** `_userManager.DeleteUserAsync(userId)` (**L165**).
- `Jellyfin.Server.Implementations/Users/UserManager.cs`:
  - `DeleteUserAsync` **L371–416**: Throws `InvalidOperationException` (`HTTP 500`) at **L387–394** when `userCount == 1`, and `ArgumentException` (`HTTP 400`) at **L396–406** when `adminCount == 1 && userCount >= 2`.
- `Emby.Server.Implementations/Playlists/PlaylistManager.cs`:
  - `RemovePlaylistsAsync` **L567–596**: Reassigns shared playlists to top-ranked share (**L572–578**), and permanently deletes non-shared non-open playlists via `_libraryManager.DeleteItem` (**L579–593**; underlying media files are not deleted because `DeleteFileLocation = false`).

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: HTTP `500` (`userCount==1`), HTTP `400` (`adminCount==1, userCount==2`), HTTP `204` control (`adminCount==2`), active Web UI Delete affordance on sole admin card, forced `#/login` ejection, `401` on prior token, and permanent private-playlist removal in SQLite `BaseItems` (confirmed `404` after fresh re-login) are all directly observed.
- **No competing product rationale**: There is no legitimate design rationale for a rejected `DELETE` request to log out the surviving sole administrator and destroy their private playlists.
- **Transparent scope & measurement gap**:
  - Underlying media files on disk are **not** deleted (`DeleteFileLocation = false`); only playlist metadata/entries are destroyed.
  - Shared-playlist ownership transfer (`PlaylistManager.cs:572–578`) is verified in source code, but was **not** empirically proven in Round 3 `CTRL-F07-2` because `OwnerUserId` is stored in typed playlist XML rather than top-level `BaseItems.Data` JSON; empirical claims here are scoped strictly to private unshared playlists and active tokens.
  - Note also that in `userCount == 1`, a freshly created playlist must finish indexing (~2 s) before `GetUserPlaylists` returns it for deletion.

---

## 9. Visual Evidence & Links to Original Reports

- **Actual Jellyfin Web Video & Screenshots (`media/`)**:
  - Video: [media/fault07-sole-admin-delete-ejection.mp4](media/fault07-sole-admin-delete-ejection.mp4) (`1280×720`, pre-authenticated before recording)
  - Screenshots:
    1. [01-dashboard-users-initial.png](media/01-dashboard-users-initial.png) — `#/dashboard/users` with sole `admin` and `viewer`
    2. [02-sole-admin-delete-menu-open.png](media/02-sole-admin-delete-menu-open.png) — Active **Delete** menu item exposed on sole admin card
    3. [03-confirm-delete-dialog.png](media/03-confirm-delete-dialog.png) — Confirmation modal before triggering rejected `DELETE`
    4. [04-forced-login-ejection.png](media/04-forced-login-ejection.png) — Forced ejection to `#/login` after token revocation
- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) & [evidence/stdout.txt](evidence/stdout.txt)
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-03`](../../../../properties/PROP-03-atomic-rejection-delete-user.md)
  - Round 2 Report: [`FAULT-07`](../../../../faults/FAULT-07-rejected-delete-user-revokes-token-destroys-playlists.md)
  - Round 3 Expansion & Controls: [`FAULT-R3-04`](../../../03/faults/FAULT-R3-04-sole-admin-delete-webui-reachability-ejection.md), [prop03-sole-admin-delete-ejection.mp4](../../../03/faults/media/prop03-sole-admin-delete-ejection.mp4), [slot3_r2_disconfirming_controls.py](../../../03/harnesses/slot3_r2_disconfirming_controls.py)
