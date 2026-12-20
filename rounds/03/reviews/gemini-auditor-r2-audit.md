# Round 3 Independent Review & Local Browser-Property Proposals (`gemini-auditor`)

- **Reviewer**: `gemini-auditor` (Google Gemini)
- **Target**: Jellyfin Server `12.4.0` (`83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Scope**: Strictly functional correctness, data integrity, reliability, and recovery (security vulnerability testing excluded). Read-only source audit against `/tmp/discovery-packets/researcher-01/target/` and Round 2 reports in `faults/`.

---

## Part 1: Round 2 Functional Audit & Challenges

All seven non-security Round 2 reports (`FAULT-01`, `FAULT-02`, `FAULT-03`, `FAULT-04`, `FAULT-05`, `FAULT-07`, `FAULT-08`) correspond to **real code paths verified in `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`**. However, source cross-checking exposes concrete **confounded experimental setups, shared-boot state contamination, missing controls, overstated persistence claims, and untested boundary conditions** that developers could reasonably challenge during triage.

### 1. `FAULT-01` (`PROP-30`) — Config Truncation & Silent Reset Under `ENOSPC` / `EIO`
- **Source verification**: Confirmed. `BaseConfigurationManager.ReplaceConfiguration` (`Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs:181-182`) sets `CommonConfiguration = newConfiguration` *before* `SaveConfiguration()` calls `MyXmlSerializer.SerializeToFile` (`MyXmlSerializer.cs:73`, `FileMode.Create` in-place truncation). On restart, `ConfigurationHelper.GetXmlConfiguration` (`ConfigurationHelper.cs:27-57`) catches XML parse failures and overwrites `system.xml` with defaults.
- **Challenges & gaps**:
  1. **Confounded Vector B (`dm-flakey` `error_writes`)**: Vector B first executed `POST /Users/New`, flipping `ext4` into `emergency_ro` (`EROFS`) *before* `POST /System/Configuration`. Thus `FileStream(..., FileMode.Create)` failed at `open()` with `EROFS` rather than mid-write `EIO`. Vector B therefore tested **only** in-memory mutation after a failed write—not on-disk truncation under `EIO`—and never inspected `system.xml` on disk or tested remount+restart.
  2. **Hidden self-healing confound (`IsStartupWizardCompleted`)**: `ApplicationHost.EnsureStartupWizardIntegrity()` (`Emby.Server.Implementations/ApplicationHost.cs:443-459`) silently flips `IsStartupWizardCompleted` from `false` back to `true` on restart if a passworded admin exists in SQLite. This explains why Vector A booted `"Healthy"` with `ServerName=""` instead of entering the wizard, masking the wizard-flag wipe while still destroying all other `system.xml` settings (`ServerName`, `PluginRepositories`, etc.).
  3. **Missing Partition B & `drop_writes` conflation**: `PROP-30` Partition B (named configs such as `encoding.xml` via `SaveConfiguration(string, object)` L347-357, where `LoadConfiguration` L304-320 does *not* overwrite disk) was never tested. Also, bundling the `dm-flakey` `drop_writes` + `SIGKILL` note (silent storage drops below the filesystem violate POSIX guarantees for any process) risks triage discounting the valid `ENOSPC` truncation bug as an impossible-hardware fault.
- **Disconfirming / refining tests**:
  - Run Vector B without prior `POST /Users/New` so `POST /System/Configuration` hits the first block-layer `EIO` directly, then inspect raw `system.xml` and remount+restart.
  - Test `POST /System/Configuration/encoding` (`encoding.xml`) under `ENOSPC` (Partition B) and check whether `OnConfigurationUpdated()` failed to run (leaving live `CommonConfiguration` out of sync with `CachePath`/listeners even before restart).

### 2. `FAULT-02` (`PROP-15`) — Backup Restore Non-Atomic Config Overwrite & DB Wipe
- **Source verification**: Confirmed. `BackupService.RestoreBackupAsync` (`Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs:152-156`) extracts `Config`/`Data` with `overwrite: true` before checking `Database/HistoryRow.json` (L164) and invokes `SqliteDatabaseProvider.PurgeDatabase` (`SqliteDatabaseProvider.cs:394-412`, raw `DELETE FROM ...;` with `PRAGMA foreign_keys = OFF;` outside any transaction) before deserializing table JSONs (L224) and calling `SaveChangesAsync()` (L245). `Program.cs:205-212` takes no pre-restore snapshot. Because `UserManager.InitializeAsync()` is only called by `StartupController.cs:116`, restoring `IsStartupWizardCompleted=true` with `0` users genuinely strands the server.
- **Challenges & gaps**:
  1. **Adversarial-input objection ("garbage in, garbage out")**: Both violations relied on hand-mutated zip files (`A_no_history.zip`, `A_trunc_items.zip`). Developers can argue corrupt backup archives are operator error, whereas the same non-atomic purge destroys a healthy server on a **valid** backup if `ENOSPC` or `SIGKILL` hits between `PurgeDatabase` (L206) and `SaveChangesAsync` (L245).
  2. **Untested silent-success wipe path**: `BackupService.cs:214-218` logs `"No backup of expected table {Table} is present in backup, continuing anyway"` and **does not throw** if `Database/Users.json` (or `BaseItems.json`) is absent! That path commits a `0`-user wipe with a *successful* restore exit, which is even worse than the throwing truncated-JSON case and was missed.
- **Disconfirming / refining tests**:
  - Run `--restore-archive` with an **unmodified valid `A_good.zip`** and inject `SIGKILL` or tmpfs `ENOSPC` immediately after the `"Database Purged"` log line to prove valid archives suffer the identical catastrophic wipe.
  - Test an archive missing `Database/Users.json` (while keeping `HistoryRow.json`) to verify whether restore silently *succeeds* with 0 users.

### 3. `FAULT-03` (`PROP-17`) — Concurrent User Creation `InternalId` Collision & Cache Poisoning
- **Source verification**: Confirmed. `UserManager.CreateUserInternalAsync` (`Jellyfin.Server.Implementations/Users/UserManager.cs:314-332`) computes `MaxAsync(InternalId) + 1` unlocked; `UserConfiguration.cs:49-56` defines unique indexes only on `Username` and `NormalizedUsername`, not `InternalId`; `UserDataManager.GetCacheKey` (`Emby.Server.Implementations/Library/UserDataManager.cs:361-364`) keys its `FastConcurrentLru` solely by `internalUserId + "-" + itemId`.
- **Challenges & gaps**:
  1. **Missing clean baseline control**: Trial Records omit a sequential/unthrottled `POST /Users/New` control verifying unique `InternalId` assignment and clean `UserData` isolation under non-concurrent creation.
  2. **Overstated / unverified "across restarts" persistence claim**: `FAULT-03` asserts leakage persists `"across restarts until manual database surgery"`, yet **no restart trial was executed**. In source (`UserDataManager.cs:63-98, 204-255`), SQLite `UserData` rows are keyed by `(ItemId, UserId [Guid], CustomDataKey)`—not `InternalId`—while `_cache` is purely in-memory. After restart (cold cache), `U_b` reading *before* `U_a` observes clean DB data; leakage only re-triggers post-restart once `U_a` reads/writes `E1` first and populates the shared `(InternalId, E1)` cache slot.
  3. **Batch vs single-item endpoint blind spot**: `GetUserData(user, item)` (L369-377) bypasses `_cache` and filters `item.UserData` by `e.UserId.Equals(user.Id)`, whereas `GetUserDataBatch` (L197-260) uses `_cache`. `FAULT-03` checked only the batch `/Items` list endpoint and never contrasted single-item `GET /Users/{U_b}/Items/{E1}` or tested reverse-direction poisoning (`U_b` writing after `U_a`).
- **Disconfirming / refining tests**:
  - Add a sequential `k=12` `POST /Users/New` control confirming 12 distinct `InternalId`s.
  - After triggering collision, restart Jellyfin and verify: (a) cold-cache `U_b` read returns unplayed defaults; (b) `U_a` read/write followed by `U_b` batch `/Items` leaks `U_a`'s state again, while comparing single-item `GET /Users/{U_b}/Items/{E1}`.

### 4. `FAULT-04` (`PROP-21` Part 1) — Concurrent Last-Two-Admin Demotion Leaves Zero Admins
- **Source verification**: Confirmed. `UserController.UpdateUserPolicy` (`Jellyfin.Api/Controllers/UserController.cs:429-435`) checks `_userManager.GetUsers().Count(IsAdministrator) == 1` outside any global lock, while `UserManager.UpdatePolicyAsync` (L851) acquires only per-user `_userLock.LockAsync(userId)`.
- **Challenges & gaps**:
  1. **Single-recording synthetic scheduler dependence**: All 10 failing forks branch from **one RewindVM recording (`3d76a8413316b496`)** at step `195685`. Per `PROTOCOL.md`, 10 schedule forks of a single recording prove race-window reachability, not 10 independent reproductions—and unlike `FAULT-03`, `FAULT-04` was never reproduced under native multi-core Linux/KVM scheduling.
  2. **Oracle vs title mismatch & missing lockout proof**: The title claims `"Zero Administrators in jellyfin.db"`, yet the reproduction only read `GET /Users` via an API key—no direct SQLite `Permissions` query, no post-restart check, and no verification that both demoted admins' own tokens now receive `HTTP 403` when attempting to re-promote themselves.
  3. **Untested sibling race**: `UserManager.DeleteUserAsync` (L382) also uses only per-user `_userLock.LockAsync(userId)`, so concurrent `DELETE /Users/{admin1}` + `DELETE /Users/{admin2}` (or `DELETE` + `Policy` demotion) shares the same cross-user TOCTOU defect.
- **Disconfirming / refining tests**:
  - Reproduce outside RewindVM on an uninstrumented KVM guest under cgroup CPU throttling (`--cpus=0.12`) with barrier-synchronized requests authenticated as `admin1` and `admin2` respectively.
  - Assert direct `sqlite3` `Permissions` count (`Kind=0 AND Value=1`) is `0`, survives restart, and both admin tokens get `HTTP 403` attempting re-promotion.

### 5. `FAULT-05` (`PROP-31`) — HLS `ENOSPC` Returns `HTTP 200` / 0 Bytes & Poisons Session
- **Source verification**: Confirmed—and the true root cause is a **two-stage failure** deeper than the report's single-line explanation:
  1. Under `0 B` free on tmpfs, FFmpeg creates a 0-byte inode `0.ts` (`open(O_CREAT)` succeeds without data blocks). `TranscodeManager.StartFfMpeg` (`TranscodeManager.cs:508-534`) exits `while (!File.Exists(ffmpegTargetFile) && !transcodingJob.HasExited)` *before* FFmpeg crashes on `write()` (`ENOSPC`), bypassing `else if (transcodingJob.ExitCode != 0) throw new FfmpegException(...)` (L530).
  2. `DynamicHlsController.GetSegmentResult` (`DynamicHlsController.cs:1955-1996`) waits until `transcodingJob.HasExited` and **never checks `transcodingJob.ExitCode` or `file.Length == 0`**, falling directly into `GetStaticFileResult` (`HTTP 200`, `0` bytes).
  3. On retry, `DynamicHlsController.GetDynamicSegment` (L1463) short-circuits on `if (File.Exists(segmentPath))` without validating non-zero length or prior FFmpeg failure.
- **Challenges & gaps**:
  1. **Missing FFmpeg exit-code evidence & partial non-zero truncation arm**: The report never recorded FFmpeg's exit code/stderr on the `ENOSPC` arm, nor tested partial-write `ENOSPC` (e.g., `32 KiB` free, where a corrupt non-zero truncated `.ts` is served as `HTTP 200`).
  2. **Untested recovery/cleanup paths**: Real HLS clients call `DELETE /Videos/ActiveEncodings?deviceId=...&playSessionId=...` (`KillTranscodingJobs`) on playback error, and `TranscodeManager` has a 60s `OnTranscodeKillTimerStopped` (`TranscodeManager.cs:157-172`). `FAULT-05` did not test whether waiting >60s or calling `DELETE /Videos/ActiveEncodings` clears the 0-byte `0.ts`—overclaiming "indefinite" poisoning without testing cleanup timers.
  3. **Confounded secondary Toxiproxy bullet**: Observing `12` leftover `.m3u8`/`.ts` files immediately after Toxiproxy `limit_data: 2048` without waiting past the 60s `PingTimeout` kill timer is normal HLS segment caching, not proven orphan leakage.
- **Disconfirming / refining tests**:
  - Capture FFmpeg exit code + log under both `0 B` free and `32 KiB` free (partial truncation).
  - After freeing space, test: (a) retry after `65s` idle (does `OnTranscodeKillTimerStopped` delete `0.ts`?), and (b) retry after `DELETE /Videos/ActiveEncodings` with the same `PlaySessionId`.

### 6. `FAULT-07` (`PROP-03`) — Rejected `DELETE /Users/{soleAdminId}` Revokes Token & Deletes Playlists
- **Source verification**: Confirmed. `UserController.DeleteUser` (`Jellyfin.Api/Controllers/UserController.cs:163-165`) executes `_sessionManager.RevokeUserTokens` and `_playlistManager.RemovePlaylistsAsync` *before* `_userManager.DeleteUserAsync`.
- **Challenges & gaps**:
  1. **Shared-boot state contamination proved by HTTP status code**: In `UserManager.DeleteUserAsync` (`UserManager.cs:394-411`) + `ExceptionMiddleware.cs:127`, deleting the **sole user** (`userCount == 1`) throws `InvalidOperationException` -> **`HTTP 500`**, whereas deleting the **sole admin when `userCount >= 2`** throws `ArgumentException` -> **`HTTP 400`**. `FAULT-07` observed **`HTTP 400`**, proving that boot `af65ef73-f65c-4890-9626-bf84e9c59f7c` (`campaign2_hegel_api_v2.json`) carried leftover non-admin users from prior tests! Thus `FAULT-07` violated fresh-state isolation and never exercised the `userCount == 1` (`500`) guard.
  2. **Missing negative control**: `PROP-03` explicitly required an `adminCount == 2` control (deleting admin B returns `204`, cleans B's token/playlists, leaves admin A intact), which is absent from `FAULT-07`.
  3. **Untested shared-playlist ownership hijack**: `PlaylistManager.RemovePlaylistsAsync` (`PlaylistManager.cs:581-588`) silently transfers `OwnerUserId` of shared playlists to another user and removes the admin from `Shares`. `FAULT-07` only tested a private playlist and did not specify whether `DELETE` used `T_A` or an API key.
- **Disconfirming / refining tests**:
  - Run fresh isolated fixtures for: (a) `userCount == 1` (`HTTP 500` branch), (b) `userCount == 2, adminCount == 1` (`HTTP 400` branch) with both a private AND a shared playlist, and (c) `adminCount == 2` negative control (`HTTP 204`).

### 7. `FAULT-08` (`PROP-21` Part 2) — Sole-Admin Lockout & `InvalidLoginAttemptCount` Double-Increment
- **Source verification**: Confirmed. `UserManager.AuthenticateUser` (`UserManager.cs:676-698`) increments `user.InvalidLoginAttemptCount++`, persists `IsDisabled = true` and `InvalidLoginAttemptCount = 3` via `SaveChangesAsync()`, and unconditionally falls through to `ExecuteUpdateAsync(f => f.InvalidLoginAttemptCount + 1)` -> `4`.
- **Challenges & gaps**:
  1. **Conflation of disputed security policy vs unambiguous bug**: Locking out an admin after `N` wrong passwords has a legitimate security-hardening interpretation (brute-force defense), whereas recording 3 failures as `4` (`2 -> 4`) is an indisputable accounting bug. Bundling both in one report invites developers to reject the whole finding as "intentional lockout".
  2. **Missing default-install control & untested `0 -> 3` footgun**: By default (`User.cs:155`, `UserPolicy.cs:50`), `LoginAttemptsBeforeLockout` is `null` (`-1` in DTO = disabled). `FAULT-08` explicitly set `LoginAttemptsBeforeLockout = 3` and cited the `0 -> 3` mapping (`UserManager.cs:863-868`) without testing either a fresh untouched admin (control) or an actual `LoginAttemptsBeforeLockout = 0` policy update.
  3. **Missing active-session recoverability & post-lockout checks**: `FAULT-08` did not check whether existing active admin tokens are revoked or still allow re-enabling the account, nor whether a 4th attempt stops incrementing (`SecurityException` at L621 runs before L676), nor a non-admin control (same boot `af65ef73...` as `FAULT-07`).
- **Disconfirming / refining tests**:
  - Isolated fresh fixture: (a) untouched default admin survives 5 failed logins (`IsDisabled=false`, counter=`5`); (b) set `LoginAttemptsBeforeLockout = 0` -> locks out on attempt 3 with counter=`4`; (c) verify whether a pre-existing admin session token can still call `GET /Users/Me` / re-enable the admin, and verify attempt #4 returns `403` leaving counter at `4`.

---
