# Round 3.1 — DeepSeek (deepseek-v4-pro) neglected reliability/media/recovery proposals

Target: Jellyfin 12.4.0 `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`.
Scope: functional correctness, data integrity, reliability, recovery — no security testing.
Selection: four experiments; includes one explicit **disconfirm/refutation** candidate and one mixed product-decision candidate so we test both confirmation and falsification rather than optimizing defect count.

## 1. PROP-06 — Trickplay orphan pruning must check BOTH local and media-side tile locations
*Confirmation candidate; strong documented invariant.*

- **Path / trigger:** `TrickplayManager.DiscoverExistingTrickplayAsync` (`Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs`, around the comment "Checking both locations avoids dropping rows mid-SaveTrickplayWithMedia migration"). Seed one `TrickplayInfos` row per width, then run discovery under `SaveTrickplayWithMedia ∈ {true,false}` with:
  - localDir valid `*.jpg`, mediaDir absent (mid-migration to media)
  - localDir absent, mediaDir valid `*.jpg` (mid-migration to local)
  - both valid / both absent / both non-jpg-only / two resolutions (320px valid, 640px empty).
- **Clean control:** both dirs valid → row retained; both absent → row pruned.
- **Falsifiable oracle:** independent `hasTiles(dir)` filesystem predicate; after discovery, direct SQLite `TrickplayInfos` row presence must equal `hasTiles(localDir) OR hasTiles(mediaDir)`. Row-by-row, including width scoping.
- **Disproof condition:** a row is pruned while valid `*.jpg` exists in the inactive location (the mid-migration regression the comment claims to guard), or a row survives with no `*.jpg` anywhere.
- **Target:** in-process harness with temp directories + in-memory SQLite `JellyfinDbContext`; Scaleway KVM + Hegel for API/fixture wiring. No randomness needed — a 16/32-cell fixture matrix.

## 2. PROP-28 — Live-stream consumer refcount conservation across idle reap and logout
*Confirmation candidate with explicit dual-arm falsification; tuner-leak impact.*

- **Path / trigger:** `SessionManager.CloseIfNeededAsync`, `ReportSessionEnded`, `CheckForIdlePlayback`, `OnPlaybackStart/OnPlaybackStopped` vs `MediaSourceManager.OpenLiveStreamInternal/CloseLiveStream`. Prime arms:
  1. Single session opens live stream L → idle > threshold → `CheckForIdlePlayback` reaps it.
  2. Single session opens L → `POST /Sessions/Logout` → `ReportSessionEnded`.
  3. WebSocket disconnect → `CloseIfNeededAsync`.
  4. *Attempted-disproof arm:* two shared consumers (`EnableStreamSharing=true`, `ConsumerCount=2`) with consumer 1 doing `POST /LiveStreams/Close` then `POST /Sessions/Playing/Stopped` — assert no double-decrement, L stays open for consumer 2.
- **Clean control / oracle:** trackable fake `ILiveStream` recording identity, `ConsumerCount`, and `Close()` count. Model: while active consumers > 0 → `GetLiveStreamInfo(L) != null`, `ConsumerCount == A(t)`, `CloseCount == 0`; at 0 → `GetLiveStreamInfo(L) == null`, `CloseCount == 1`.
- **Disproof condition:** Part 1 holds on all exit paths in 12.4.0 (an idle-reaped or logged-out session closes L exactly once) — a live refutation of the suspected leak. The shared-stream arm also tests idempotency/double-decrement distinctly.
- **Target:** in-process `MediaSourceManager` + `SessionManager` harness with fake provider; accelerated clock or direct `CheckForIdlePlayback` call. RewindVM for deterministic schedules, otherwise Scaleway KVM + Hegel.

## 3. PROP-32 — DVR pre-start cancel, timer non-resurrection, and `KeepUpTo` zero-byte retention floor
*Mixed confirmation/product-decision candidate; strongest part is (1).*

- **Path / trigger:** `RecordingsManager.RecordStream` (watch for `CancellationToken.None` in pre-start open paths), `DefaultLiveTvService.CancelTimerInternal`, `RecordingsManager.EnforceKeepUpTo`, `DirectRecorder` (calls `onStarted()` right after creating the empty output file). Deterministic fake recorder arms:
  1. **Pre-start cancel:** stall media/metadata open; call `CancelTimerAsync`; then release the stall → assert `OnStarted` never fires, no recording file remains.
  2. **Standalone non-resurrection:** start a recording with >0 bytes; call `CancelTimerAsync` while in flight; assert the deleted timer is not re-inserted as `Completed` (distinguish partial-retention model from active-timer resurrection).
  3. **KeepUpTo floor:** series with `KeepUpTo=1`, one valid non-empty prior episode; new recording creates 0-byte file, calls `onStarted()`, then the stream throws → assert the prior episode was not pre-deleted (count remains ≥ 1).
- **Clean control:** matching successful recording prunes oldest as expected; pre-start cancel with a controllable recorder clearly aborts.
- **Oracle:** exact fake `IRecorder` call counts (`onStarted`, bytes copied) plus filesystem presence/size of tracked recordings; timer state via `TimerManager` before/after.
- **Disproof condition:** (1) observes no-start after cancel, (3) retains the old episode on 0-byte failure in current code — a refutation. If (3) deletes the prior episode, classify as a real data-loss bug; keep it apart from intentional product policy.
- **Target:** `RecordingsManager`/`TimerManager` unit-fault harness (fake recorder), then a stock `DefaultLiveTvService` integration arm on Scaleway KVM + fault-injection.

## 4. PROP-16 — SQLite WAL failed-migration rollback completeness
*Confirmation candidate; recovery-critical for upgrades.*

- **Path / trigger:** `JellyfinMigrationService.MigrateStepAsync` holding `await using (dbContext)` across the catch; `SqliteDatabaseProvider.RestoreBackupFast` / `TryRetireWriteAheadLog`; `Program.StartServer` finally running `RunShutdownTask` (`PRAGMA wal_checkpoint(TRUNCATE)`).
- **Two-step failing batch fixture:** migration M1 dirties WAL and succeeds; migration M2 throws while the context is still open. Capture whether `RestoreBackupFast` silently skips (live `-wal` exists) and whether the shutdown checkpoint then commits M1 permanently.
- **Clean control / oracle:** pre-failure `sqlite3 jellyfin.db .dump` snapshot (`D_pre`) vs post-exit-and-reopen dump; `PRAGMA integrity_check == ok`. Failed arm must equal `D_pre` exactly (zero half-applied rows in `__EFMigrationsHistory`); clean control yields `D_post`.
- **Disproof condition:** after a failed M2 following M1, the dump still equals `D_pre` and the pre-migration backup was restored — a live refutation of the suspected WAL-retirement race.
- **Target:** disposable Scaleway KVM/NixOS guest with a WAL-mode `D_pre` fixture + deterministic fault injection in the second step; fault-injection skill.

## Execution budget guidance
Proposal 1 and 3 can share a KVM/Hegel slot (isolated fixtures). Proposal 2 and 4 need dedicated fault-injection / deterministic slots. Keep ≥3 slots reserved for independent reproduction and disconfirming controls, per governance. Post findings with missed-trigger evidence disambiguated from pass/fail.
