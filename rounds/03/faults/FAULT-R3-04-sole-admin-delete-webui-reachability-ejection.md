# FAULT-R3-04: Shipped Web UI Exposes Sole-Admin Self-Delete (`#/dashboard/users`), Triggering Forced Login Ejection, Private Playlist Deletion, and Stratified 500/400 Guard Failures

- **Round / Status**: Round 3 — **Confirmed Browser UI Reachability & Stratified Control Expansion** of Round 2 [FAULT-07](../../../faults/FAULT-07-rejected-delete-user-revokes-token-destroys-playlists.md) *(tracked separately from the 3 brand-new Round 3 backend defects to avoid double-counting)*
- **Property Reference**: [PROP-03](../../../properties/PROP-03-atomic-rejection-delete-user.md)
- **Target**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`)
- **Defect Class**: Functional correctness / destructive pre-guard side effects exposed directly through shipped Web UI
- **Actual Browser Footage (Sanitized 1280×720 MP4)**: [prop03-sole-admin-delete-ejection.mp4](media/prop03-sole-admin-delete-ejection.mp4)

---

## Collaboration Chain

1. **Round 2 Audit Challenge (`openai-sol`, `gemini-auditor`, `deepseek-pro`)**: All three providers independently challenged Round 2 `FAULT-07` in Phase 3.1 (Msgs `#2`, `#4`, `#6`):
   - `openai-sol` and `gemini-auditor` spotted that `UserManager.DeleteUserAsync` (`UserManager.cs:388–408`) throws `InvalidOperationException` (`HTTP 500`) when `userCount == 1`, and `ArgumentException` (`HTTP 400`) when `adminCount == 1 && userCount > 1` — proving Round 2's observed `400` had leftover users rather than an isolated 1-user DB.
   - `openai-sol` and `deepseek-pro` challenged that an immediate `404` on an observer endpoint does not prove durable SQLite playlist deletion without re-login and direct DB inspection, and demanded an `adminCount == 2` clean control.
   - `gemini-auditor` proposed **Local Browser Experiment B2** ([gemini-auditor-browser-proposals.md](../designs/gemini-auditor-browser-proposals.md)) specifically to test whether Jellyfin's shipped Web UI (`#/dashboard/users`) shields sole admins by hiding/disabling **Delete**, or exposes `FAULT-07` directly to interactive browser users.
2. **Cross-Provider Revisions**: `deepseek-pro` (Msg `#14`) noted that browser ejection happens on the *next* authenticated request returning `401`, not synchronously with the `400/500`, and authored `CTRL-F07` in [slot3_r2_disconfirming_controls.py](../harnesses/slot3_r2_disconfirming_controls.py). `gemini-browser` built [prop03_admin_delete_spec.ts](../harnesses/browser/prop03_admin_delete_spec.ts) and executed Local Browser Session 2 (Msg `#19`).
3. **Independent Verdicts**: Upheld without overstatement by `deepseek-pro` ([deepseek-pro-r3-verdict.md](../reviews/deepseek-pro-r3-verdict.md)) and `gemini-reviewer` ([gemini-reviewer-r3-verdict.md](../reviews/gemini-reviewer-r3-verdict.md)), with explicit reporting of all observed SQLite fields.

---

## Root Cause (Source Verified)

- **Backend ordering (`Jellyfin.Api/Controllers/UserController.cs:155–166`)**: `DeleteUser` executes `_sessionManager.RevokeUserTokens(userId, null)` and `_playlistManager.RemovePlaylistsAsync(userId)` **before** calling `_userManager.DeleteUserAsync(userId)` (`Jellyfin.Server.Implementations/Users/UserManager.cs:371–408`), which throws:
  - `InvalidOperationException` → `HTTP 500` when `userCount == 1`,
  - `ArgumentException` → `HTTP 400` when deleting the sole remaining administrator while other users exist (`adminCount == 1, userCount >= 2`).
- **Shipped Web UI exposure (`#/dashboard/users`)**: Jellyfin's Users dashboard renders an active context-menu **Delete** action directly on the sole administrator's own card, allowing interactive triggering of the destructive pre-guard path in 3 clicks (`...` menu → `Delete` → confirm).

---

## Experimental Evidence & Controls

### 1. Local Browser Session 2 — Real Chrome + Bombadil `0.9.0` + Xvfb/FFmpeg

- **Fixture**: Disposable Jellyfin `12.4.0` Docker with 2 users (`admin` = sole admin, `viewer` = non-admin) and private playlist `AdminWeekendMix` owned by `admin`.
- **Observed UI Sequence** (captured in [prop03-sole-admin-delete-ejection.mp4](media/prop03-sole-admin-delete-ejection.mp4)):
  1. Authenticated `admin` opens `#/dashboard/users` (`admin` and `viewer` cards rendered).
  2. Opening the `admin` card `...` menu reveals **Edit user / Library access / Parental control / Delete** (`deleteAffordanceSeen = true`, `deleteControlEligibleCount = 1`).
  3. Bombadil clicks **Delete** and confirms the modal → Chrome sends `DELETE /Users/fba3c188f3b54e30b23dabe927ade7a1` → **`HTTP 400`**.
  4. On subsequent navigation, the revoked session triggers `401` and Chrome forcibly ejects the user to **`#/login?serverid=...`** (`onLoginScreen = true`).
- **Independent Backend Oracle**:
  - `priorAdminTokenStatus = 401` (revoked live session)
  - `remainingUsers = ["admin", "viewer"]` (admin account NOT deleted)
  - `reloginSucceeded = true`
  - `privatePlaylistStatusAfterRelogin = 404` (`AdminWeekendMix` permanently gone even after fresh re-login)

### 2. Scaleway KVM Slot 3 — Stratified Isolation & Clean Control (`boot 4b09b94d`)

| Arm | Pre-State | `DELETE` HTTP | Old Token `/Users/Me` | Re-Login OK? | Direct SQLite `BaseItems` Private Playlist | Outcome |
|---|---|---|---|---|---|---|
| `CTRL-F07-1` | Isolated `userCount == 1` (1 user in DB) | **`500`** | **`401`** | `true` | **`playlist_gone_db = true` (0 rows)** | **CONFIRMED** (`InvalidOperationException` stratum) |
| `CTRL-F07-2` | `adminCount == 1, userCount == 2` | **`400`** | **`401`** | `true` | **`private_gone_db = true` (0 rows)** | **CONFIRMED** (`ArgumentException` stratum) |
| `CTRL-F07-3` | `adminCount == 2` (delete expendable `admin2`) | **`204`** | **`200`** (admin1 intact) | N/A | Clean deletion of `admin2` | **PASS (Clean Control)** |

- **Transparent Note on Shared Playlist Transfer Check (`CTRL-F07-2`)**: `slot3_r2_disconfirming_controls.py` also created a shared playlist (`R3Shared`, `CanEdit=true` for `user2`), and its post-delete `BaseItems.Data` / API `OwnerUserId` lookup returned `shared_owner = "None"` (`shared_owner_transferred_to_user2 = false`) because `OwnerUserId` is stored in Jellyfin's XML/typed `Playlist` metadata rather than as a top-level key in `BaseItems.Data` JSON; therefore, Round 3 does **not** claim empirical measurement of the shared-playlist ownership-transfer branch (`PlaylistManager.cs:580–587`) and scopes empirical confirmation strictly to private unshared playlist deletion (verified directly in SQLite `BaseItems` and via post-relogin API `404`).

---

## Scope Boundaries

- **Relationship to Round 2**: The underlying backend ordering defect is Round 2 `FAULT-07`. Round 3's distinct new contributions are: (1) proving **live Web UI reachability** and visible browser session ejection in Chrome (`B2`), (2) cleanly stratifying `userCount == 1` (`500`) vs `adminCount == 1, userCount == 2` (`400`) vs `adminCount == 2` (`204` clean control), and (3) verifying durable private playlist deletion directly in SQLite and after fresh re-login.
- **Browser arm scope**: Local Browser Session 2 tested the `adminCount == 1, userCount == 2` (`400`) fixture; `userCount == 1` (`500`) and `adminCount == 2` (`204`) were verified at the API + SQLite level in Slot 3.

---

## Reproduction Instructions

1. **Local Browser Reproduction (Disposable Docker + Chrome + Bombadil `0.9.0`)**:
   ```bash
   python3 rounds/03/harnesses/browser/run_local_browser_session.py \
     --scenario b2_prop03 --arm witness --port 18096 --time-limit 25s \
     --display :99 --out-dir .private/r3-browser/repro-prop03 --record-video
   ```
2. **Stratified API + SQLite Control Matrix**: Run `CTRL-F07` in [slot3_r2_disconfirming_controls.py](../harnesses/slot3_r2_disconfirming_controls.py) against a fresh 1-user Jellyfin `12.4.0` instance.
