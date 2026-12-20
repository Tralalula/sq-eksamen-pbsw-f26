# Independent Phase 3.4 Audit Verdict — `gemini-reviewer`

- **Reviewer**: `gemini-reviewer` (Google Gemini, isolated Phase 3.4 auditor; authored zero Round 3 proposals or harnesses)
- **Target**: Jellyfin `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`) under `/tmp/discovery-packets/researcher-01/target`
- **Evidence Audited**: `rounds/03/comms/MESSAGE_BOARD.md` (Messages `#1`–`#23`), Round 3 harnesses (`slot3_r2_disconfirming_controls.py`, `slot4_followup_and_verification.py`, `slot5_repro_and_f01_f05_controls.py`, and Bombadil browser specs `prop24_playlist_spec.ts`, `prop03_admin_delete_spec.ts`, `prop07_continue_watching_spec.ts`), cross-checked line-by-line against target source files.

---

## 1. Executive Verdict Summary

| Item | Subject | Verdict | Key Audit Finding |
|---|---|---|---|
| **`FAULT-R3-01`** | `PROP-24` shared playlist visibility-filtered reorder (`0->1` & `0->2` move-to-end) | **`UPHOLD_DEFECT`** | Both predecessor-before-removal and visible-vs-full length bugs verified in `PlaylistManager.cs:314-361`; independently reproduced across Slots 4–5 + Browser B1. Close minor gap: post browser all-visible control result. |
| **`FAULT-R3-02`** | `PROP-07` multi-version Continue Watching stale tile vs DTO parity | **`UPHOLD_DEFECT`** *(Continue Watching)* + **`UPHOLD_DISPROOF`** *(DTO mismatch)* | `BaseItemRepository.TranslateQuery.cs:560-606` excludes completed siblings (`PlaybackPositionTicks == 0`) from `inProgressIds`, while `UserDataManager.cs:339-349` + `VersionResumeData.ApplyTo` properly clears DTOs. |
| **`FAULT-R3-03`** | `PROP-11` BoxSet `DisplayOrder` silent overwrite vs single-request duplicate-row disproof | **`UPHOLD_DEFECT`** *(DisplayOrder, with root-cause correction)* + **`UPHOLD_DISPROOF`** *(SQLite duplicate rows)* | **Mandatory root-cause correction**: `BaseXmlSaver.cs:271-274` *does* write `<DisplayOrder>`. The actual bug is `BoxSet()` defaulting `DisplayOrder = "PremiereDate"` colliding with `MetadataService.RefreshWithProviders` + `MergeDisplayOrder`. SQLite duplicates are prevented by `ItemPersistenceService.cs:604-613`, *not* `CollectionManager.cs`. |
| **`PROP-06`** | Trickplay dual-location orphan pruning | **`UPHOLD_DISPROOF`** *(with scope note)* | `TrickplayManager.cs:141-176` checks both local and media paths per stored width/grid; Slot 4 confirmed 5 arms (`SaveTrickplayWithMedia=false`). Do not claim arm `c` (`SaveTrickplayWithMedia=true`) was executed. |
| **`PROP-10`** | Backup active-scan fail-fast | **`UPHOLD_DISPROOF`** | `BackupService.cs:270-276` throws `InvalidOperationException` before DB optimization or zip creation; Slot 2 confirmed HTTP 500 with `partial_zip_left=false` vs HTTP 200 clean control. |
| **`PROP-13`** | Branding `SplashscreenLocation` preservation | **`UPHOLD_DISPROOF`** | Literal `[HttpPost("Configuration/Branding")]` (`ConfigurationController.cs:128-144`) wins case-insensitively over `Configuration/{key}` and preserves `SplashscreenLocation` in `branding.xml` (Slot 4). |
| **`CTRL-F01`** | Direct `dm-flakey error_writes` buffered 204 silent loss vs Vector A `ENOSPC` truncation | **`NARROW`** | Isolating `error_writes` without prior `POST /Users/New` proves Round 2 Vector B's `500`+truncation was confounded by EROFS; direct `error_writes` causes silent acknowledged HTTP 204 write loss due to buffered `FileStream` with no `fsync` (`MyXmlSerializer.cs:66-72`). |
| **`CTRL-F02`** | Missing manifest negative control, omitted `BaseItems.json` wipe, valid-restore recovery | **`NARROW`** *(+ **`UPHOLD_DISPROOF`** of zero-validation & irreversibility)* | `BackupService.cs:101-125` validates manifest/versions pre-wipe (`missing_manifest` untouched); `PurgeDatabase` (`:201`) runs outside `SaveChangesAsync()` (`:246`), causing wipe on omitted/truncated `BaseItems.json`; subsequent valid restore recovers 100% of state. |
| **`CTRL-F03`** | Cold B-first clean batch read vs warm A-first re-contamination | **`NARROW`** *(+ **`UPHOLD_DISPROOF`** of permanent cross-user leak)* | SQLite `UserData` and single-item `GetUserData` (`UserDataManager.cs:367-375`) are GUID-scoped; only process-local batch `_cache` (`UserDataManager.cs:197-260`) is `InternalId`-scoped. Duplicate `InternalId` is durable; cross-user leak is warm-only. |
| **`CTRL-F05`** | `DELETE /Videos/ActiveEncodings` recovery vs `70s` passive wait vs `36 KiB` truncation | **`NARROW`** *(+ **`UPHOLD_DISPROOF`** of unrecoverable poisoning under explicit cleanup)* | Explicit `DELETE /Videos/ActiveEncodings` recovers immediately (valid 157,544B TS). Passive 70s wait fails because `OnFfMpegProcessExited` sets `HasExited=true` and `PingTimer` (`TranscodeManager.cs:147-150`) short-circuits without starting the 60s kill timer. Non-zero `36,864B` truncation also served as 200. |
| **`CTRL-F07`** | Isolated `500` vs `400` + Web UI Delete reachability | **`NARROW`** + **`UPHOLD_DEFECT`** *(with minor `FLAG_GAP`)* | Cleanly isolates `userCount==1` (`500`) vs `adminCount==1,userCount==2` (`400`) vs `adminCount==2` (`204`) and confirms Web UI reachability (`B2`). **Minor gap**: report observed `shared_owner_transferred_to_user2` value from Slot 3 JSON before finalizing. |

---

## 2. Detailed Item-by-Item Audits

### 2.1 `FAULT-R3-01` — `PROP-24` Shared Playlist Visibility-Filtered Reordering
- **Verdict**: **`UPHOLD_DEFECT`**
- **Source Verification (`Emby.Server.Implementations/Playlists/PlaylistManager.cs:303-361`)**:
  - `MoveItemAsync` filters visible items via `children.Where(c => c.Item2.IsVisible(user)).ToArray()` (line 323).
  - For forward move `0 -> 1` on `[V1, H1, V2, V3]` (editor sees `[V1, V2, V3]`): `newPriorItemIndex = Math.Max(newIndex - 1, 0)` selects `accessibleChildren[0]` = `V1` itself **before** removing `V1` from `newList` (lines 332–335). `newPriorItemIndexOnAllChildren = 0`, `DetermineAdjustedIndex(0, 1) = 1`, `newList.Remove(V1)` shifts `H1` to index `0`, and `newList.Insert(1, V1)` writes `[H1, V1, V2, V3]` — HTTP 204 while editor projection remains `[V1, V2, V3]`.
  - For move-to-end `0 -> 2` on `[V1, V2, H1, V3]` (editor sees `[V1, V2, V3]`): line 349 checks `if (newIndex >= newList.Count)` comparing **visible** `newIndex` (`2`) against **full** `newList.Count` (`3` after removing `V1`), so `2 >= 3` is `false`. Execution takes `newList.Insert(adjustedNewIndex, item)` with `newPriorItemIndex = 1` (`V2`, full index `1`) -> `adjustedNewIndex = 2` -> stores `[V2, H1, V1, V3]`, leaving the editor with `[V2, V1, V3]` instead of `[V2, V3, V1]`.
- **Evidence Assessment**: Confirmed across three independent runs — Slot 4 (5-arm matrix including all-visible control `A` and reverse control `C3`, verified before and after cold restart), Slot 5 (fresh-state reproduction of `0->1`, `0->2`, and all-visible control), and Local Browser Session 1 (`B1`, real Bombadil 0.9.0 Chrome `MouseDrag`, `POST .../Move/1 -> 204`, optimistic DOM `[V2, V1, V3]`, post-reload snapback to `[V1, V2, V3]` on 1280×720 MP4).
- **Precision / Boundary Notes**:
  1. `BaseItem.IsVisible(user)` enforces `IsParentalAllowed(user)` (`BlockedTags` / `MaxParentalRatingScore`), **not** `EnabledFolders` (enforced by `IsVisibleStandalone`). State this exact visibility precondition explicitly.
  2. Msg `#17` noted that the paired all-visible browser control (`session1-b1-prop24-control`) was queued next, and `.private/r3-browser/session1-b1-prop24-control` exists, but its result was never posted to the board. Verify and cite its exact pass/fail outcome before claiming a paired browser control (API all-visible controls in Slots 1, 4, and 5 all passed).
  3. Keep the duplicate-occurrence limitation (`entryId` matched against `Item1.ItemId?.ToString("N")` at lines 325/338, not a unique occurrence ID) distinct from the visibility-filtered index defect.

---

### 2.2 `FAULT-R3-02` — `PROP-07` Multi-Version Continue Watching Stale Tile vs DTO Parity
- **Verdict**: **`UPHOLD_DEFECT`** *(Continue Watching stale tile)* + **`UPHOLD_DISPROOF`** *(original single-vs-batch DTO parity hypothesis)*
- **Source Verification**:
  - **DTO parity (disproved hypothesis)**: `Emby.Server.Implementations/Library/UserDataManager.cs:339-349` (`GetResumeUserDataBatch`) explicitly selects across *"both in-progress and completed versions"* (`data => data.PlaybackPositionTicks > 0 || data.Played`), and `MediaBrowser.Controller/Library/VersionResumeData.cs:23-38` (`ApplyTo`) sets `Played = true`, `PlaybackPositionTicks = 0`, and `PlayedPercentage = null` when a newer alternate is finished. Both `GET /UserItems/{P}/UserData` and batch `GET /Items` route through this logic (confirmed in Slot 1 before and after cold restart).
  - **Continue Watching SQL defect (upheld)**: `Jellyfin.Server.Implementations/Item/BaseItemRepository.TranslateQuery.cs:554-608` defines `inProgress = context.UserData.Where(ud => ud.UserId == userId && ud.PlaybackPositionTicks > 0)` (lines 560–561) and restricts the version-group sibling elimination scan to `inProgressIds.Contains(s.Id)` (lines 597–606), relying on the incorrect comment at lines 591–592:
    > *"Only in-progress siblings can eliminate a candidate: a version without progress has a NULL max LastPlayedDate, which is never greater and never ties."*
    A completed alternate (`Played = true, PlaybackPositionTicks = 0`) has a **non-null** `LastPlayedDate = t2 > t1`, yet is excluded from `inProgressIds` and therefore cannot eliminate the older in-progress primary `P`.
- **Evidence Assessment**: Independently reproduced in Slot 1, Slot 5 (including both a single-version control AND a direct primary-completion control proving that marking `P` directly clears `/Users/{uid}/Items/Resume` to `[]`), and Local Browser Session 3 (`prop07-continue-watching-completed-tile.mp4`: `Solaris_1080p` stuck in Home Screen *Continue Watching* across reload WITH a green Played checkmark and NO progress bar, while `ControlMovie_Single` cleanly vanished).
- **Precision / Boundary Notes**:
  1. Do **not** describe the stale tile as permanent/unrecoverable: Slot 5 proved marking the previously partial primary `P` directly as watched clears `/Items/Resume`. It persists across reloads and cold server restarts specifically until `P`'s own `PlaybackPositionTicks` is zeroed.
  2. By symmetry in `TranslateQuery.cs:596-606`, leaving alternate `Q` in progress (`t1`) and completing primary `P` (`t2 > t1`) hits the exact same `inProgressIds` exclusion; frame that reverse direction as source-inferred symmetry (empirically tested direction: primary-partial + alternate-completed).

---

### 2.3 `FAULT-R3-03` — `PROP-11` BoxSet `DisplayOrder` Silent Overwrite vs Single-Request Duplicate-Row Disproof
- **Verdict**: **`UPHOLD_DEFECT`** *(BoxSet `DisplayOrder` silent overwrite, **with mandatory root-cause correction**)* + **`UPHOLD_DISPROOF`** *(single-request SQLite duplicate-row persistence)*
- **Source Verification — Part A (Mandatory Root-Cause Correction for `DisplayOrder` Overwrite)**:
  - **Error in Msg `#22`**: Msg `#22` attributed the overwrite to *"BaseXmlSaver/BoxSetXmlSaver omits `<DisplayOrder>` from collection.xml"*. **This is factually incorrect.**
  - `MediaBrowser.LocalMetadata/Savers/BaseXmlSaver.cs:271-274` **does** write `<DisplayOrder>` for any `IHasDisplayOrder` (`BoxSet` implements `IHasDisplayOrder`), `BoxSetXmlSaver.cs:38` is enabled for `ItemUpdateType.MetadataEdit` (`MetadataEdit = 16 >= MetadataDownload = 8` per `ItemUpdateType.cs:12-13`), and `MediaBrowser.LocalMetadata/Parsers/BaseItemXmlParser.cs:301-307` **does** parse `<DisplayOrder>` back!
  - **Actual Root Cause (`MediaBrowser.Controller/Entities/Movies/BoxSet.cs:24-27` + `MediaBrowser.Providers/Manager/MetadataService.cs:793-796, 847, 904, 912-917, 1472-1484`)**:
    1. `BoxSet()` constructor initializes `DisplayOrder = "PremiereDate"` (a non-empty string).
    2. During any `MetadataRefreshMode.Default` refresh (triggered by `CollectionManager.AddToCollectionAsync` at `CollectionManager.cs:275-276`, and equally by `RemoveFromCollectionAsync` at `:314-322`), `MetadataService.RefreshWithProviders` creates `temp.Item = CreateNew()` (`new BoxSet()`, so `temp.Item.DisplayOrder == "PremiereDate"`).
    3. Both `MergeData(localItem, temp, [], replaceData: false, true)` (line 847) and `MergeData(metadata, temp, [], replaceData: false, false)` (line 904) call `MergeDisplayOrder(..., replaceData: false)`, which checks `if (replaceData || string.IsNullOrEmpty(targetHasDisplayOrder.DisplayOrder))` (line 1477). Because `temp.Item.DisplayOrder` is already `"PremiereDate"`, **both** the XML `<DisplayOrder>` and the DB item's `DisplayOrder` are silently ignored!
    4. Lines 914–917 then compute `shouldReplace = true` (since `MetadataRefreshMode.Default && !ReplaceAllMetadata`) and execute `MergeData(temp, metadata, item.LockedFields, shouldReplace: true, true)`. With `replaceData == true`, `MergeDisplayOrder` unconditionally overwrites `metadata.Item.DisplayOrder` with `"PremiereDate"`, which `SaveItemAsync` writes back to SQLite `BaseItems.Data` **and** overwrites into `collection.xml`!
  - Note also that `MergeDisplayOrder` (`MetadataService.cs:1354, 1472-1484`) does not honor `LockedFields` (only full `item.IsLocked == true` short-circuits `RefreshWithProviders` at line 789).
- **Source Verification — Part B (Exact Reason `AddToCollectionAsync` Did NOT Persist Duplicate `V2` in SQLite)**:
  - `Emby.Server.Implementations/Collections/CollectionManager.cs:240-273` **does** omit `currentLinkedChildrenIds.Add(id)` inside its `foreach (var id in ids)` loop: therefore, in-memory `itemList`, `linkedChildrenList`, `collection.LinkedChildren`, `UpdateRatingToItems(linkedChildrenList)`, and `ItemsAddedToCollection` event args **do** receive duplicate `V2` entries on `ids=V1,V2,V2,V3`.
  - However, when `collection.UpdateToRepositoryAsync(...)` persists links, `Jellyfin.Server.Implementations/Item/ItemPersistenceService.cs:604-613` explicitly deduplicates all non-`Playlist` containers before inserting into `LinkedChildren`:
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
  - LINQ `GroupBy` preserves first-seen key order, explaining why SQLite `LinkedChildren` stored exactly 3 distinct rows `[V1, V2, V3]` (`SortOrder` `0, 1, 2`) immediately and post-refresh in Slots 1 and 4.
- **Precision / Boundary Notes**:
  1. In `rejected-hypotheses.md`, **do not** claim `CollectionManager.AddToCollectionAsync` deduplicates intra-call duplicates! State accurately that `CollectionManager` builds duplicate in-memory `LinkedChild` entries (and emits duplicates in `ItemsAddedToCollection`), while `ItemPersistenceService.cs:604-613` acts as a repository-layer deduplication barrier preventing SQLite duplicate-row persistence.
  2. In `FAULT-R3-03`, use the corrected `BoxSet()` + `MetadataService.RefreshWithProviders` + `MergeDisplayOrder` root cause (never blame `BaseXmlSaver`), and note that the no-add clean controls in Slots 4 and 5 proved `DisplayOrder=SortName` survives cold restart cleanly when no refresh runs.

---

### 2.4 Neglected Property Disproofs (`PROP-06`, `PROP-10`, `PROP-13`)

#### `PROP-06` — Trickplay Dual-Location Orphan Pruning
- **Verdict**: **`UPHOLD_DISPROOF`** *(property holds under tested matrix)*
- **Source Verification (`Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs:141-176`)**: `DiscoverExistingTrickplayAsync` computes both `localDir = GetTrickplayDirectory(video, info.TileWidth, info.TileHeight, info.Width, false)` and `mediaDir = GetTrickplayDirectory(video, info.TileWidth, info.TileHeight, info.Width, true)` and prunes only when `!HasTrickplayTiles(localDir) && !HasTrickplayTiles(mediaDir)`.
- **Evidence & Boundary Notes**:
  - Slot 2's missed trigger (`EnableTrickplayImageExtraction` defaults to `false`) was cleanly diagnosed and fixed in Slot 4 (`EXP-P06-ENABLED`).
  - **Scope precision**: `slot4_followup_and_verification.py:424-430` executed **5 arms** (`a`, `b`, `d`, `e`, `f`) all under `SaveTrickplayWithMedia=false` (arm `c` — `SaveTrickplayWithMedia=true` with local-only files — was omitted from Slot 4's matrix). Report the exact 5 tested arms while citing `TrickplayManager.cs:151-153` for the symmetric code path. Also note `HasTrickplayTiles` checks `*.jpg` filename existence (`TrickplayManager.cs:864-871`), not JPEG integrity, and re-extraction can immediately regenerate width `320` after orphan deletion (properly distinguished in Slot 4 via prune log lines).

#### `PROP-10` — Backup Active-Scan Fail-Fast
- **Verdict**: **`UPHOLD_DISPROOF`** *(fail-fast guard holds)*
- **Source Verification (`Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs:270-276`)**: `CreateBackupAsync` checks `if (_libraryManager.IsScanRunning)` at entry before `RunScheduledOptimisation` or `File.OpenWrite(backupPath)`, logs a warning, and throws `InvalidOperationException`.
- **Evidence & Boundary Notes**: Slot 2 confirmed clean backup returns HTTP 200 with a valid zip, while backup during an active library scan returns HTTP 500 with `partial_zip_left=false`.
  - **Scope precision**: Note that `ExceptionMiddleware` maps `InvalidOperationException` to a generic HTTP `500` (not `409`/`503`), and that Slot 2 verified the scan-already-running entry check — not a TOCTOU race where a scan starts *after* line 273.

#### `PROP-13` — Branding `SplashscreenLocation` Preservation
- **Verdict**: **`UPHOLD_DISPROOF`** *(property holds on Branding endpoints)*
- **Source Verification**:
  - `Jellyfin.Api/Controllers/ConfigurationController.cs:128-144` (`[HttpPost("Configuration/Branding")]`) loads `currentBranding`, updates only `LoginDisclaimer`, `CustomCss`, and `SplashscreenEnabled`, and preserves `SplashscreenLocation`. Because ASP.NET Core ranks literal route templates above parameterized `[HttpPost("Configuration/{key}")]` (`:91-106`) and matches routes case-insensitively, both `/System/Configuration/Branding` and `/System/Configuration/branding` hit `UpdateBrandingConfiguration`.
  - `Jellyfin.Api/Controllers/BrandingController.cs:29-42` (`GET /Branding/Configuration`) returns `BrandingOptionsDto`, which intentionally omits `SplashscreenLocation` — explaining Slot 2's inconclusive DTO check.
- **Evidence & Boundary Notes**: Slot 4 (`EXP-P13-DISK`) confirmed `<SplashscreenLocation>/config/r3_splash.png</SplashscreenLocation>` remained verbatim on disk in `branding.xml` after both `/Branding` and `/branding` POSTs (HTTP 204).
  - **Scope precision**: In `slot4_followup_and_verification.py:372-416`, the cold restart occurred *before* the POSTs (to load the seeded `branding.xml`), not after; do not claim a post-POST restart was performed for `PROP-13`.

---

### 2.5 Round 2 Disconfirming Controls (`CTRL-F01`, `CTRL-F02`, `CTRL-F03`, `CTRL-F05`, `CTRL-F07`)

#### `CTRL-F01` — Direct `dm-flakey error_writes` vs Vector A `ENOSPC` Truncation
- **Verdict**: **`NARROW`**
- **Source Verification (`Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs:156-197`, `Emby.Server.Implementations/Serialization/MyXmlSerializer.cs:66-72`)**: `ReplaceConfiguration` overwrites `CommonConfiguration` in memory *before* calling `SaveConfiguration()` -> `XmlSerializer.SerializeToFile`, which opens `new FileStream(file, FileMode.Create, FileAccess.Write)` with in-place truncation, no temp-file+rename, and **no** `fsync` (`Flush(flushToDisk: true)`).
- **Evidence & Boundary Notes**: Slot 5 (`CTRL-F01-DIRECT-EIO`) applied `dm-flakey error_writes` *without* a preceding `POST /Users/New`. Ext4 remained `rw` (not `EROFS`), `POST /System/Configuration` returned **HTTP 204** (buffered in page cache), live memory returned updated `ServerName` and `Fanout=7`, and after unmount/linear remount/reboot `system.xml` reverted cleanly to the intact 6,931B baseline.
  - **Required Narrowing**: Round 2 Vector B's `500` + `0B` truncation was confounded by prior `POST /Users/New` triggering ext4 `errors=remount-ro` (`EROFS`). Separate the two distinct behaviors cleanly: (a) Vector A (`ENOSPC`) -> synchronous `500` + `0B` truncated `system.xml` + `EnsureStartupWizardIntegrity` recovery; (b) isolated `error_writes` without prior EROFS -> **silent acknowledged HTTP 204 write loss** and memory/disk divergence until reboot.

#### `CTRL-F02` — Backup Restore Validation, Omitted `BaseItems.json`, and Valid-Restore Recovery
- **Verdict**: **`NARROW`** *(+ **`UPHOLD_DISPROOF`** of "zero validation" and "permanent/irreversible wipe")*
- **Source Verification (`Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs:101-249`)**:
  - Lines 101–125 validate `manifest.json` presence, `ServerVersion`, and `BackupEngineVersion` *before* touching files or DB — explaining `CTRL-F02-a` (`missing_manifest` left 6 users, 14 items, and `system.xml` 100% untouched).
  - Line 201 runs `PurgeDatabase` **outside** the `SaveChangesAsync()` transaction (`:246`). Truncated `BaseItems.json` throws during JSON deserialization before `SaveChangesAsync()`, leaving 0 users / 0 items.
  - **Subtlety on omitted `BaseItems.json`**: Lines 207–211 log `"No backup of expected table BaseItems is present in backup, continuing anyway"` and skip the table. The reason *all* tables (including `Users`) remained at 0 in Slot 3 is that `dbContext.SaveChangesAsync()` at line 246 subsequently failed on FK constraints referencing missing `BaseItems` rows (rolling back `SaveChangesAsync()` after `PurgeDatabase` had already committed); on a fixture without FK rows referencing `BaseItems`, `Users` would restore while `BaseItems` silently stayed empty.
- **Evidence & Boundary Notes**: `CTRL-F02-c` proved a subsequent `--restore-archive` with a valid backup recovers 100% of users and items (`6 users, 14 items, login_ok=true`), convincingly disproving "permanent/irreversible" wipe.

#### `CTRL-F03` — Cold B-First Batch Read vs Warm A-First Re-Contamination
- **Verdict**: **`NARROW`** *(+ **`UPHOLD_DISPROOF`** of permanent cross-user persistence across restarts)*
- **Source Verification (`Emby.Server.Implementations/Library/UserDataManager.cs:96-98, 197-260, 367-375`)**:
  - SQLite `UserData` rows and single-item `GetUserData(user, item)` (`GET /UserItems/{id}/UserData`) filter strictly by `user.Id` (GUID) and bypass `_cache`.
  - Batch `GetUserDataBatch` (`GET /Items`) and `SaveUserData` cache-warming key `_cache` by `GetCacheKey(user.InternalId, item.Id)`.
- **Evidence & Boundary Notes**: Slot 3 proved SQLite holds only A's GUID row (`A_has_row=true, B_has_row=false`), single-item reads for B stay clean even while warm batch leaks, FIRST cold restart with B-first batch returns clean defaults (`cold_B_first_clean=true`), and SECOND cold restart with A-first followed by B immediately re-contaminates B (`recontamination=true`).
  - **Required Narrowing**: State precisely that the **duplicate `InternalId` row collision** in SQLite is durable across restarts, whereas the **cross-user `UserData` leak** is strictly a process-local warm batch-LRU collision that re-triggers whenever user A warms `_cache` before user B queries in batch. Also note transparently that `CTRL-F03` injected duplicate `InternalId` while stopped to isolate read/cache behavior (relying on Round 2's race evidence for how duplicate `InternalId` is created).

#### `CTRL-F05` — HLS `DELETE /Videos/ActiveEncodings`, `70s` Passive Persistence, and `36 KiB` Truncation
- **Verdict**: **`NARROW`** *(+ **`UPHOLD_DISPROOF`** of unrecoverable/indefinite poisoning under explicit cleanup)*
- **Source Verification (`MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs:145-153, 174-242, 611-661`)**:
  - **Why manual cleanup recovers**: `DELETE /Videos/ActiveEncodings` calls `KillTranscodingJobs` (`:195-217`) -> `KillTranscodingJob` -> `DeletePartialStreamFiles` (`:240`), removing the poisoned `0.ts` so the next same-session request re-transcodes cleanly (Slot 5: `200`, `157,544B`, `ffprobe rc=0`).
  - **Why `70s` passive wait does NOT auto-recover**: When FFmpeg hits `ENOSPC` and exits, `OnFfMpegProcessExited` (`:641-661`) sets `job.HasExited = true` and disposes `job` **without** removing it from `_activeTranscodingJobs` or deleting partial files. When the HTTP segment request finishes, `OnTranscodeEndRequest` (`:611-620`) calls `PingTimer(job, false)` (`:145-153`), which immediately short-circuits:
    ```csharp
    if (job.HasExited)
    {
        job.StopKillTimer();
        return;
    }
    ```
    Thus, the 60s `OnTranscodeKillTimerStopped` timer is **never scheduled** for an already-exited ENOSPC job, explaining why `auto_recovered_after_70s=false` (still `200 / 0B`).
- **Evidence & Boundary Notes**:
  - Arm 3 further proved that non-zero partial truncation (`36,864B` vs `129,720B` normal `1.ts`) is also served as HTTP `200`.
  - **Precision check before writing**: Inspect Slot 5's raw JSON for `arm3_partial_nonzero_truncation.ffprobe.valid`. Because MPEG-TS is stream-oriented, `ffprobe` may report `rc=0` / streams found even on a truncated `.ts` file; do **not** claim `ffprobe` failed to decode unless Slot 5 JSON actually recorded `valid=false` (the defect is serving a truncated `36,864B` segment as HTTP `200` without integrity/size validation). Also note that a new `PlaySessionId` or server restart (`DeleteEncodedMediaCache`) also clears the poisoned file.

#### `CTRL-F07` — Isolated `500` vs `400` + Web UI Delete Reachability
- **Verdict**: **`NARROW`** + **`UPHOLD_DEFECT`** *(with one minor **`FLAG_GAP`** to verify in Slot 3 JSON)*
- **Source Verification (`Jellyfin.Api/Controllers/UserController.cs:155-166`, `Jellyfin.Server.Implementations/Users/UserManager.cs:388-408`, `Emby.Server.Implementations/Playlists/PlaylistManager.cs:568-595`)**:
  - `UserController.DeleteUser` executes `RevokeUserTokens` and `RemovePlaylistsAsync` *before* `UserManager.DeleteUserAsync` enforces `userCount == 1` (`InvalidOperationException` -> HTTP 500) and `adminCount == 1` (`ArgumentException` -> HTTP 400).
  - Slot 3 cleanly separated all three strata: `userCount==1` (`500` + `401` + private playlist deleted in SQLite), `adminCount==1, userCount==2` (`400` + `401` + private playlist deleted in SQLite), and `adminCount==2` clean control (`204` + caller stays `200`).
  - Local Browser Session 2 (`B2`) confirmed Jellyfin Web exposes an active Delete menu action on the sole admin card (`deleteAffordanceSeen=true`, `DELETE -> 400`, forced ejection to `#/login`, private playlist permanently `404` after fresh re-login).
- **Precision / Gap Notes**:
  1. **`FLAG_GAP` (minor)**: Msg `#21` omitted the observed boolean value of `shared_owner_transferred_to_user2` from `CTRL-F07-2` even though `slot3_r2_disconfirming_controls.py:651-658` computed it. Read the exact field from Slot 3's output JSON before asserting empirically whether ownership transferred to `user2` (source code at `PlaylistManager.cs:573-580` clearly transfers ownership to the highest-ranked share).
  2. Scope `B2` accurately to the tested 2-user (`adminCount==1, userCount==2` -> HTTP 400) Web UI fixture; neither a 1-user browser run nor a 2-admin browser negative control was posted on the board.

---

## 3. Summary of Overclaims to Avoid in Final Round 3 Reports

1. **`rounds/03/faults/` (`FAULT-R3-03`)**: Do **not** repeat Msg `#22`'s claim that `BaseXmlSaver`/`BoxSetXmlSaver` omits `<DisplayOrder>`. Cite the true `BoxSet()` (`"PremiereDate"`) + `MetadataService.RefreshWithProviders` (`CreateNew()` + `MergeData(..., replaceData: false)` + `shouldReplace: true`) + `MergeDisplayOrder` mechanism, and note it affects any default refresh on an unlocked `BoxSet` (not exclusively `AddToCollectionAsync`).
2. **`rounds/03/rejected-hypotheses.md` (`PROP-11`)**: Do **not** claim `CollectionManager.AddToCollectionAsync` deduplicates intra-call repeats. Document that `CollectionManager.cs:240-273` still creates duplicate in-memory entries (and duplicate event payloads), and that **SQLite** duplicate-row persistence is specifically blocked by `ItemPersistenceService.cs:604-613`.
3. **`rounds/03/faults/` (`FAULT-R3-02`)**: Do **not** claim Continue Watching stays stuck permanently regardless of action — Slot 5 proved direct primary completion clears it.
4. **`rounds/03/rejected-hypotheses.md` (`PROP-06`, `PROP-10`, `PROP-13`)**: State exact tested boundaries — 5 `SaveTrickplayWithMedia=false` arms for `PROP-06`; entry-time `IsScanRunning` check (generic 500, no TOCTOU test) for `PROP-10`; disk `branding.xml` verified after POSTs (no post-POST restart) for `PROP-13`.
5. **Round 2 Controls (`CTRL-F01`, `CTRL-F02`, `CTRL-F03`, `CTRL-F05`, `CTRL-F07`)**:
   - `CTRL-F01`: Distinguish buffered `204` silent write loss (`error_writes` without EROFS) from Vector A `ENOSPC` synchronous `500`+truncation.
   - `CTRL-F02`: Explain omitted `BaseItems.json` 0-row wipe via non-transactional `PurgeDatabase` + downstream FK failure in `SaveChangesAsync()`, not a missing-entry exception.
   - `CTRL-F03`: Keep durable `InternalId` collision separate from transient warm-cache leak.
   - `CTRL-F05`: Cite `PingTimer`'s `if (job.HasExited)` early return (`TranscodeManager.cs:147-150`) for why 70s passive wait fails while `DELETE /Videos/ActiveEncodings` succeeds; verify `ffprobe.valid` in Slot 5 JSON before characterizing the `36,864B` truncation's decode status.
   - `CTRL-F07`: Verify and cite `shared_owner_transferred_to_user2` from Slot 3 JSON; also verify and cite `session1-b1-prop24-control` for `FAULT-R3-01`.

---

## 4. Concise Message Board Verdict Summary (Ready to Post)

> **Phase 3.4 Independent Review (`gemini-reviewer` — Google Gemini)**: Audited Messages `#1`–`#23`, Round 3 harnesses, and pinned Jellyfin 12.4.0 source (`83d0d0e7`).
> - **Upheld R3 Defects**: `FAULT-R3-01` (`UPHOLD_DEFECT` — `PlaylistManager.cs:314-361`; verify/record paired `session1-b1-prop24-control` browser result), `FAULT-R3-02` (`UPHOLD_DEFECT` on Continue Watching SQL `TranslateQuery.cs:560-606` + `UPHOLD_DISPROOF` on DTO mismatch), `FAULT-R3-03` (`UPHOLD_DEFECT` on BoxSet `DisplayOrder` overwrite + `UPHOLD_DISPROOF` on SQLite duplicate rows).
> - **Mandatory Root-Cause Corrections**: (1) `FAULT-R3-03` is **NOT** caused by `BaseXmlSaver` omitting `<DisplayOrder>` (`BaseXmlSaver.cs:271-274` DOES write it); the true bug is `BoxSet()` initializing `DisplayOrder="PremiereDate"` colliding with `MetadataService.RefreshWithProviders` (`CreateNew()` + `replaceData: false` skips XML/DB merge, then `shouldReplace: true` clobbers `metadata` via `MergeDisplayOrder`). (2) `PROP-11` SQLite deduplication occurs in `ItemPersistenceService.cs:604-613` (`if (!isPlaylist) GroupBy(ChildId).Select(Last)`), while `CollectionManager.cs:240-273` still creates in-memory/event duplicates.
> - **Upheld Disproofs**: `PROP-06` (`UPHOLD_DISPROOF`, 5 arms under `SaveTrickplayWithMedia=false`), `PROP-10` (`UPHOLD_DISPROOF`, `BackupService.cs:270-276`), `PROP-13` (`UPHOLD_DISPROOF`, literal route `Configuration/Branding` precedence).
> - **Round 2 Controls**: `CTRL-F01` (`NARROW` — isolates buffered 204 silent loss from Vector B EROFS confound), `CTRL-F02` (`NARROW` + disproves zero-validation & irreversibility), `CTRL-F03` (`NARROW` + disproves permanent cross-user leak across restarts), `CTRL-F05` (`NARROW` + disproves unrecoverable poisoning under `DELETE /Videos/ActiveEncodings`; 70s passive failure explained by `PingTimer` short-circuiting on `job.HasExited` at `TranscodeManager.cs:147-150`), `CTRL-F07` (`NARROW` + `UPHOLD_DEFECT`; check Slot 3 JSON for `shared_owner_transferred_to_user2` and Slot 5 JSON for `36 KiB` `ffprobe.valid` before finalizing).
> - Full verdict archived at `rounds/03/reviews/gemini-reviewer-r3-verdict.md`.
