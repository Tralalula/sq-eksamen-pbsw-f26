# Round 3 — Disproved Hypotheses, Narrowed Round 2 Claims, and Deferred Investigations

A convincingly disproved hypothesis or narrowed overclaim is a primary research output of Round 3. Every entry below records the original hypothesis, who proposed or challenged it, the exact controls and empirical observations on Jellyfin `12.4.0` (`83d0d0e7f76e23e2e085c8ff67d28b772d35967d`), the verified code mechanism, and explicit scope boundaries.

---

## Part 1 — Convincingly Disproved Round 3 Hypotheses (Property Holds Under Tested Matrix)

### 1. `PROP-07` — Single-vs-Batch Multi-Version Resume DTO Omission — **DISPROVED**

- **Original Hypothesis ([PROP-07](../../properties/PROP-07-multi-version-resume-watched-state-dto-parity.md))**: Batch DTO reads (`GET /Items?recursive=true&includeItemTypes=Movie&enableUserData=true`) might omit `VersionResumeData` aggregation compared to single-item `GET /UserItems/{P}/UserData`, leaving stale partial progress on primary `P` after alternate `Q` is marked completed.
- **Collaboration**: Proposed explicitly as a **live disproof candidate** by `openai-sol` (Msg `#3`, [openai-sol-proposals.md](designs/openai-sol-proposals.md)), who also predicted that `GET /Users/{uid}/Items/Resume` might diverge independently.
- **Empirical Evidence (Scaleway Slot 1, boot `5cf58e0b`, [slot1_functional_api.py](harnesses/slot1_functional_api.py))**:
  - Merged `(P, Q)` via `POST /Videos/MergeVersions`. Set `P` partial (`2m / 10m`, `Played=false`) at `t1`, then set `Q` completed (`Played=true, PlaybackPositionTicks=0`) at `t2 > t1`.
  - Both single `GET /UserItems/{P}/UserData` **and** batch `GET /Items?recursive=true&includeItemTypes=Movie&enableUserData=true` returned identical aggregated DTOs: `Played=true`, `PlaybackPositionTicks=0`, `LastPlayedDate=t2`, `PlayedPercentage` omitted/null — **both before and after full cold server restart** (`10.27s`).
  - Paired controls passed: Arm A (only `P` partial → both paths show partial `P`) and Arm C (newer partial alternate `Q2` does not copy `Q2`'s offset onto `P2`).
- **Verified Mechanism**: `Emby.Server.Implementations/Library/UserDataManager.cs:339–349` (`GetResumeUserDataBatch`) and `MediaBrowser.Controller/Library/VersionResumeData.cs:23–38` (`ApplyTo`) are invoked on both single and batch DTO paths.
- **Crucial Companion Discovery**: The separate Continue Watching SQL check on the exact same fixture **did** uncover a real state-consistency defect ([FAULT-R3-02](faults/FAULT-R3-02-multiversion-continue-watching-stale-tile.md)).

---

### 2. `PROP-11` — BoxSet Single-Request Duplicate ID Persistence (`ids=V1,V2,V2,V3`) — **DISPROVED AT SQLITE LAYER**

- **Original Hypothesis ([PROP-11](../../properties/PROP-11-boxset-collection-ordered-set-persistence.md))**: Both `openai-sol` (Msg `#3`) and `gemini-auditor` (Msg `#5`) predicted that `CollectionManager.AddToCollectionAsync` (`CollectionManager.cs:240–273`), which snapshots `currentLinkedChildrenIds` once before iterating `ids` without adding newly seen IDs, would persist duplicate `V2` rows into SQLite `LinkedChildren` on a single `POST /Collections/{id}/Items?ids=V1,V2,V2,V3`.
- **Empirical Evidence (Scaleway Slot 1 boot `5cf58e0b` & Slot 4 boot `22d369a2`)**:
  - Across **two independent fresh KVM boots**, `POST /Collections/{id}/Items?ids=V1,V2,V2,V3` returned `HTTP 204`, yet direct read-only SQLite `LinkedChildren` inspection showed **only 3 distinct rows `[V1, V2, V3]` (`SortOrder = 0, 1, 2`)** both immediately after the `204` response and after metadata refresh + cold restart.
- **Verified Mechanism (Pinned by `gemini-reviewer`, [gemini-reviewer-r3-verdict.md](reviews/gemini-reviewer-r3-verdict.md))**:
  - `CollectionManager.cs:240–273` **does** still construct duplicate in-memory `LinkedChild` entries (and emits duplicate items in `ItemsAddedToCollection` event args and `UpdateRatingToItems`).
  - However, `Jellyfin.Server.Implementations/Item/ItemPersistenceService.cs:604–613` acts as a repository-layer deduplication barrier for all non-`Playlist` folders before writing SQLite `LinkedChildren`:
    ```csharp
    var isPlaylist = folder is Playlist;
    if (!isPlaylist)
    {
        resolvedChildren = resolvedChildren
            .GroupBy(c => c.ChildId)
            .Select(g => g.Last())
            .ToList();
    }
    ```
- **Scope Boundary**: Disproved for SQLite `LinkedChildren` persistence and API item listing; in-memory `ItemsAddedToCollection` event payload duplication was not directly instrumented.
- **Crucial Companion Discovery**: Setting `DisplayOrder=Default` as a test precondition for `PROP-11` accidentally uncovered a brand-new real defect: BoxSet `DisplayOrder` silent overwrite on `AddToCollectionAsync` ([FAULT-R3-03](faults/FAULT-R3-03-boxset-displayorder-silent-reset.md)).

---

### 3. `PROP-06` — Trickplay Mid-Migration Dual-Location Orphan Pruning Regression — **DISPROVED (PASS UNDER TESTED MATRIX)**

- **Original Hypothesis ([PROP-06](../../properties/PROP-06-trickplay-orphan-pruning-dual-location.md))**: Proposed by `deepseek-pro` (Msg `#7`, [deepseek-pro-proposals.md](designs/deepseek-pro-proposals.md)) to verify whether `TrickplayManager.DiscoverExistingTrickplayAsync` drops valid DB rows when tiles exist only in the inactive location during a `SaveTrickplayWithMedia` migration.
- **Collaboration & Trigger Resolution**:
  - `openai-sol` (Msg `#8`) challenged `deepseek-pro`, noting `TrickplayManager.cs:143–176` already checks both locations per stored width/grid and warning to distinguish prune log evidence from subsequent 320px re-extraction.
  - Scaleway Slot 2 (boot `21c4828d`) returned a **missed trigger** (0 prune logs across all arms) because newly created libraries default to `EnableTrickplayImageExtraction = false`.
  - Scaleway Slot 4 (boot `22d369a2`, `EXP-P06-ENABLED` in [slot4_followup_and_verification.py](harnesses/slot4_followup_and_verification.py)) enabled `EnableTrickplayImageExtraction = true` and tested 5 arms under `SaveTrickplayWithMedia = false`:
    - `a_local_only_control`: `[320, 640]` retained (`removed_320_logged=false`, `removed_640_logged=false`).
    - `b_media_only_mid_migration` (local absent, media valid `*.jpg`, `SaveTrickplayWithMedia=false`): **`[320, 640]` retained** (`removed_320_logged=false`, `removed_640_logged=false`).
    - `d_both_absent_prune` & `e_nonjpg_garbage_prune`: **both `320` and `640` pruned** (`removed_320_logged=true`, `removed_640_logged=true`; fresh default `320` was then re-extracted from `TPMovie.mp4`, exactly as `openai-sol` warned in Msg `#8`).
    - `f_width_scoped_320_media_640_absent`: **`320` retained (`removed_320_logged=false`), `640` pruned (`removed_640_logged=true`)**, final DB widths `[320]`.
- **Scope Boundary**: Tested across 5 arms under `SaveTrickplayWithMedia = false` (arm `c` with `SaveTrickplayWithMedia = true` and local-only files was omitted from Slot 4's matrix, though `TrickplayManager.cs:151–153` checks both paths symmetrically). `HasTrickplayTiles` checks `*.jpg` filename existence (`TrickplayManager.cs:864–871`), not JPEG decode validity. No separate fresh-state reproduction slot was spent on this PASS.

---

### 4. `PROP-10` — Backup Creation Races With Active Library Scan — **DISPROVED (FAIL-FAST GUARD HOLDS)**

- **Original Hypothesis ([PROP-10](../../properties/PROP-10-backup-creation-fail-fast-active-scan.md))**: Testing whether `POST /Backup/Create` fails fast without leaving partial `.zip` files when a library scan is running.
- **Empirical Evidence (Scaleway Slot 2, boot `21c4828d`, [slot2_media_recovery.py](harnesses/slot2_media_recovery.py))**:
  - `EXP-P10-A` (clean idle control, 6 GiB tmpfs on `/config/data/backups`): `HTTP 200`, `zip_created = true`, `zip_valid = true`.
  - `EXP-P10-B` (active library scan observed running): `POST /Backup/Create` returned `HTTP 500` with **`partial_zip_left = false`**.
- **Verified Mechanism**: `Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs:270–276` checks `if (_libraryManager.IsScanRunning)` at entry before DB optimization or creating the archive file and throws `InvalidOperationException` (mapped to generic HTTP `500` by `ExceptionMiddleware`).
- **Scope Boundary**: Verifies the scan-already-running entry check on a single KVM boot; does not test a TOCTOU race where a library scan starts *after* line `273`.

---

### 5. `PROP-13` — Branding Configuration Update Overwrites `SplashscreenLocation` — **DISPROVED (PRESERVED ON DISK)**

- **Original Hypothesis ([PROP-13](../../properties/PROP-13-branding-update-preserves-splashscreen-location.md))**: Updating branding options without `SplashscreenLocation` (especially via lowercase `/System/Configuration/branding`) might clear `SplashscreenLocation`.
- **Collaboration & Trigger Resolution**: Slot 2 (`EXP-P13`) returned `INCONCLUSIVE` because public `GET /Branding/Configuration` returns `BrandingOptionsDto`, which intentionally omits `SplashscreenLocation` (`BrandingController.cs:29–42`). Slot 4 (`EXP-P13-DISK`, boot `22d369a2`) fixed the oracle to inspect `/config/config/branding.xml` directly on disk.
- **Empirical Evidence (Scaleway Slot 4, boot `22d369a2`)**:
  - Seeded `/config/config/branding.xml` with `<SplashscreenLocation>/config/r3_splash.png</SplashscreenLocation>` and restarted Jellyfin to load it.
  - `POST /System/Configuration/Branding` (omitting `SplashscreenLocation`) → `HTTP 204`; `branding.xml` updated `LoginDisclaimer` & `CustomCss` while preserving `<SplashscreenLocation>/config/r3_splash.png</SplashscreenLocation>` verbatim.
  - `POST /System/Configuration/branding` (lowercase) → `HTTP 204`; `<SplashscreenLocation>/config/r3_splash.png</SplashscreenLocation>` remained verbatim on disk.
- **Verified Mechanism**: ASP.NET Core ranks literal `[HttpPost("Configuration/Branding")]` (`ConfigurationController.cs:128–144`) above parameterized `[HttpPost("Configuration/{key}")]` (`:91–106`) case-insensitively.
- **Scope Boundary**: Verified directly on disk in `branding.xml` after both POSTs (no additional post-POST cold restart was executed for this PASS).

---

## Part 2 — Overturned & Narrowed Round 2 Claims (Joint Disconfirming Controls)

Round 2 artifacts under `faults/` are preserved unchanged per Round 3 rules. The following Round 3 disconfirming controls (demanded jointly by `openai-sol`, `deepseek-pro`, and `gemini-auditor` in Phase 3.1) narrow overstated Round 2 severity or mechanism claims:

### 6. `CTRL-F03` (Refining Round 2 `FAULT-03`) — "Permanent Cross-User Watch-State Leak Across Restarts" — **DISPROVED / NARROWED**

- **Challenge (Msgs `#2`, `#4`, `#6`)**: All three providers noted `UserData` SQLite rows and single-item reads (`UserDataManager.cs:367–375`) are GUID-scoped, whereas only the process-local batch LRU (`UserDataManager.cs:197–260`) is `InternalId`-scoped.
- **Empirical Evidence (Scaleway Slot 3, boot `4b09b94d`, [slot3_r2_disconfirming_controls.py](harnesses/slot3_r2_disconfirming_controls.py))**:
  - Duplicate `InternalId = 106` pair `(A, B)` vs sequential distinct control `(C=107, D=108)`.
  - SQLite `UserData` rows by GUID: **`A_has_row = true`, `B_has_row = false`** (zero persisted row corruption for B).
  - Single-item read `GET /UserItems/{M1}/UserData` for B stayed clean (`Played=false, 0 ticks`) **even while** warm batch `GET /Items` leaked A's state (`Played=true, 123456789 ticks`).
  - **Cold restart #1 (`B-first` batch read)**: Returned clean defaults (`Played=false, 0 ticks`, `cold_B_first_clean = true`) — **disproving** permanent cross-user persistence across restarts.
  - **Cold restart #2 (`A-first` then `B` batch read)**: Immediately re-contaminated B (`Played=true, 123456789 ticks`, `recontamination = true`).
- **Corrected Framing**: The **duplicate `Users.InternalId` collision** in SQLite is durable across restarts; the **cross-user watch-state leak** is strictly a process-local warm batch-LRU collision that re-triggers whenever user A warms the cache before user B queries in batch. *(Note: `CTRL-F03` seeded duplicate `InternalId` while stopped to isolate read/cache behavior, relying on Round 2's race evidence for creation.)*

---

### 7. `CTRL-F02` (Refining Round 2 `FAULT-02`) — "Zero Pre-Write Validation" and "Permanent/Irreversible Wipe" — **DISPROVED / NARROWED**

- **Challenge (Msgs `#2`, `#4`, `#6`)**: All three providers flagged that `BackupService.cs:101–125` validates `manifest.json` pre-write and demanded a subsequent valid-archive restore on the wiped state to test "permanent/irreversible."
- **Empirical Evidence (Scaleway Slot 3, boot `4b09b94d`)**:
  - `CTRL-F02-a` (missing `manifest.json` negative control): **`untouched = true`** (`users: 6 -> 6`, `baseitems: 14 -> 14`, identical `system.xml` SHA-256) — **disproves** "zero pre-write validation."
  - `CTRL-F02-b-omitted` (**new confirmation**: omitted `Database/BaseItems.json`) & `CTRL-F02-b-truncated` (truncated `Database/BaseItems.json`): Both left `users = 0`, `baseitems = 0` (`wiped = true`, `alive = false`). *(Source nuance verified by `gemini-reviewer`: `BackupService.cs:207–211` logs and continues on missing `BaseItems.json`, then `SaveChangesAsync()` at `:246` rolls back on FK constraints referencing missing `BaseItems` after non-transactional `PurgeDatabase` at `:201` already committed.)*
  - `CTRL-F02-c` (subsequent valid `--restore-archive` on the wiped DB): **`alive = true`, `login_ok = true`, `users = 6`, `baseitems = 14`** — **disproves** "permanent/irreversible wipe" when a valid backup archive is available (the failed restore remains destructive to live state if no valid backup exists).

---

### 8. `CTRL-F05` (Refining Round 2 `FAULT-05`) — "Indefinite `PlaySessionId` Poisoning" — **DISPROVED UNDER EXPLICIT CLEANUP / NARROWED**

- **Challenge (Msgs `#2`, `#4`, `#6`)**: All three providers challenged "indefinite poisoning," demanding manual `DELETE /Videos/ActiveEncodings`, passive `>60s` kill-timer wait, and non-zero partial `.ts` truncation arms.
- **Empirical Evidence (Scaleway Slot 5, boot `d4107288`, [slot5_repro_and_f01_f05_controls.py](harnesses/slot5_repro_and_f01_f05_controls.py))**:
  - **Arm 1 (`DELETE /Videos/ActiveEncodings`)**: Under `ENOSPC`, `0.ts` returned `HTTP 200 / 0 B` and immediate post-recovery retry returned `HTTP 200 / 0 B`. Calling `DELETE /Videos/ActiveEncodings?deviceId=...&playSessionId=...` (`HTTP 204`) deleted all `.ts` files, and retrying the **same `PlaySessionId`** immediately returned **`HTTP 200 / 157,544 B` valid 2-stream MPEG-TS (`ffprobe rc=0`)** — **disproving** unrecoverable/indefinite poisoning when explicit ActiveEncodings teardown runs.
  - **Arm 2 (`70s` passive wait without manual DELETE)**: After `70s` with free space restored, `0.ts` (`0 B`) remained on disk and retrying the same `PlaySessionId` still returned **`HTTP 200 / 0 B`** (`auto_recovered_after_70s = false`). *Verified cause (`gemini-reviewer`)*: `OnFfMpegProcessExited` sets `job.HasExited = true` without deleting files, and `TranscodeManager.PingTimer` (`TranscodeManager.cs:145–153`) immediately short-circuits on `if (job.HasExited) { job.StopKillTimer(); return; }` so the 60s auto-clean timer is never scheduled!
  - **Arm 3 (non-zero partial truncation)**: Carving `36 KiB` free on tmpfs caused Jellyfin to serve a **`36,864 B` (~72% truncated) `0.ts`** (vs `129,720 B` normal `1.ts`) as **`HTTP 200`** (`ffprobe` returned `rc=0` because MPEG-TS is stream-oriented and decodes the leading partial frames).

---

### 9. `CTRL-F01` (Refining Round 2 `FAULT-01`) — Vector B `dm-flakey error_writes` EROFS Confound — **CONFOUND CONFIRMED / RECLASSIFIED**

- **Challenge (Msgs `#2`, `#4`)**: Both `openai-sol` and `gemini-auditor` spotted that Round 2's `FAULT-01` Vector B ran `POST /Users/New` (SQLite `fsync`) *before* `POST /System/Configuration`, flipping `ext4` to `emergency_ro` (`EROFS`) prior to the configuration save.
- **Empirical Evidence (Scaleway Slot 5, boot `d4107288`, `CTRL-F01-DIRECT-EIO`)**:
  - Dedicated `2.6 GiB` sparse loop `ext4` + `dm-flakey` container (`jf-slot5-f01`) with sentinels `ServerName="Sentinel-DirectEIO-Baseline"`, `UICulture="en-GB"`, `LibraryScanFanoutConcurrency=3`.
  - Armed `dm-flakey error_writes` **without** any prior `POST /Users/New`: `ext4` stayed `rw`, `POST /System/Configuration` returned **`HTTP 204`** (buffered page-cache write — `MyXmlSerializer.cs:66–72` calls no `fsync`), live memory returned the updated `ServerName` and `Fanout=7`, and after unmount + linear remount + reboot, `system.xml` reverted cleanly to the intact `6,931 B` baseline (`ServerName="Sentinel-DirectEIO-Baseline"`, `Fanout=3`).
- **Corrected Framing**: Round 2 Vector A (`ENOSPC`) remains a confirmed `500` + `0 B` truncation + reset-to-defaults (with `ApplicationHost.EnsureStartupWizardIntegrity` restoring `IsStartupWizardCompleted=true`). Isolated direct `error_writes` without prior `EROFS` does **not** truncate `system.xml` — instead, it causes **silent acknowledged `HTTP 204` write loss** and live memory/disk divergence until reboot.

---

## Part 3 — Missed-Trigger, Unexecuted, and Deferred Investigations

| Item | Original Proposer | Status | Reason / Note |
|---|---|---|---|
| **Local Browser `B3` (`PROP-11` sequential UI modal)** | `gemini-auditor` / `gemini-browser` | **Unqualified pilot (`onLoginScreen=true`)** | Pilot run used `#!/details` pre-auth URL which landed on `#/login`; because Slots 1 & 4 already disproved SQLite duplicate persistence and uncovered `FAULT-R3-02` (Continue Watching stale tile), Local Browser Session 3 was reallocated to `PROP-07` Continue Watching (`prop07-continue-watching-completed-tile.mp4`). |
| **`PROP-02` (Scheduled Task Queue Loss)** | `openai-sol` (Msg `#3`) | **Deferred (requires in-process .NET harness)** | `POST /ScheduledTasks/Running/{id}` calls `Execute` directly rather than `QueueScheduledTask<T>`; testing requires an in-process C# `TaskManager` test harness outside stock HTTP/Docker execution. |
| **`PROP-16`, `PROP-28`, `PROP-32`** | `deepseek-pro` (Msg `#7`) | **Deferred (source-audited & challenged)** | Received full cross-provider source critiques from `openai-sol` (Msg `#8`); deprioritized within the 8-slot VM budget in favor of resolving Slots 1–2 triggers and executing Slots 3 & 5 disconfirming controls + fresh-state reproductions. |
| **`CTRL-F07-2` shared-playlist ownership transfer** | `openai-sol` / `deepseek-pro` | **Measurement gap noted** | Slot 3 confirmed `400` + `401` + SQLite private playlist deletion (`private_gone_db=true`), but `OwnerUserId` was not stored as a top-level key in `BaseItems.Data` JSON (`shared_owner="None"`). Reported transparently in [FAULT-R3-04](faults/FAULT-R3-04-sole-admin-delete-webui-reachability-ejection.md). |
