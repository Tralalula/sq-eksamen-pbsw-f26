# Round 1b Cross-Model Peer Critique — researcher-02 and researcher-05

I inspected the frozen `target/` tree with read-only tools. Key files were read directly: `UserDataManager.cs`, `UserDataManagerTests.cs`, `VersionPlaybackSelector.cs`, `VersionResumeData.cs`, `Video.cs`, `PlaylistManager.cs`, `Playlist.cs`, `PlaylistsController.cs`, `LinkedChild.cs`, the duplicate-playlist migration, `CollectionManager.cs`, `BackupController.cs`, `PluginsController.cs`, and `BackupService.cs`. I did not have time in the final window to read all of `BaseNfoSaver`/`BaseNfoParser`, `RequestHelpers`, `SearchManager`, or `PlaylistItemsProvider`; those critiques below are marked accordingly.

---

## Researcher-02 Proposal Critiques

### RESEARCHER-02-P01 — Retired user-data key precedence and write agreement

**Code Evidence Verification**

- `target/Emby.Server.Implementations/Library/UserDataManager.cs` exists.
- `SaveUserData(User, BaseItem, UserItemData, UserDataSaveReason, CancellationToken)` lines 50–109: verified. It loops over `item.GetUserDataKeys()`, upserts current keys, then `ExecuteUpdate`s retired rows for the same user/item across exactly the fields listed in the proposal.
- `ResolveUserDataRow` lines 386–404: verified. It walks current keys in order and falls back to `candidates[0]`.
- `GetUserData` lines 369–377: verified; defaults to `item.GetUserDataKeys()[0]` when no row exists. The proposal appropriately excludes empty key lists.
- `GetUserDataBatch` lines 197–260: verified; in-memory path uses `ResolveUserDataRow`, database batch path fetches by item and resolves the same way.
- `target/tests/Jellyfin.Server.Implementations.Tests/Library/UserDataManagerTests.cs` exists; the cited tests and lines 97–248 match.

**Oracle Critique (Too Weak)**

A wrong implementation that deletes retired-key rows instead of updating them would pass the immediate post-save read/precedence oracle, because the stale rows are absent, not contradictory. The property text says retired rows “must never outrank” and “must keep every existing row ... in semantic agreement,” but the oracle only observes a single post-save state. It would not catch “save deletes retired rows” unless a future metadata-reversion/read is also asserted. The proposal mentions metadata churn in `reproduction`, but the oracle does not require a reversion step to observe recovery via a retired key.

**Oracle Critique (Too Strict / Legitimate Failure)**

`SaveUserData` caches the same `userData` object after the key loop. After the loop, `userData.Key` is the **last** current key, not necessarily `GetUserDataKeys()[0]`. `GetUserDataBatch` then serves this cached object until eviction. A post-save batch read can therefore legitimately return `Key == GetUserDataKeys()[^1]` rather than the proposed primary key `[0]`. If the oracle compares `Key` for post-save cached reads, it can false-fail the actual implementation. Also `item.UserData` is rehydrated unscoped by user; user filtering is later applied, but fixtures with multiple users need careful setup.

**Overturning / Disconfirming Test**

Create an `AudioBook`, save `UserItemData` through `SaveUserData`, then immediately call `GetUserDataBatch([item], user)` without clearing `_cache`. Record `result[item.Id].Key`. The actual implementation can return the last key. This either refutes the “first key” portion or exposes a cache-coherency bug.

**Recommended Revision (rev 2)**

- Split into two invariants:
  1. Read precedence: first matching current key; otherwise first existing row; default key is first current key.
  2. Write agreement: retired rows must be updated, not deleted, and must be observed **after a metadata-key churn/reversion** using a fresh cache or DB-backed read.
- Make Key assertions in the cached post-save path tolerant to “any current key” or explicitly cache-bypassed; add an in-memory cache reset requirement.
- Add a positive control that a delete-retired-rows implementation fails after reversion.

**Rubric Score (0–2 each)**

- `user_impact`: 2 — resumed/watched state is highly visible and durable.
- `strength_of_expectation`: 2 — explicit comments and existing tests strongly support both half-invariants.
- `feasibility_of_check`: 2 — reuses the existing SQLite test harness.
- `total`: 6
- `disposition`: **REVISE**

---

### RESEARCHER-02-P02 — Multi-version resume and watched-state aggregation

**Code Evidence Verification**

- `VersionPlaybackSelector.cs` lines 7–57: verified. Selects first fastest `LastPlayedDate`, null as `DateTime.MinValue`, exact tie first encountered.
- `VersionResumeData.cs` lines 7–39: verified. `ApplyTo` ORs `Played`, maxes `LastPlayedDate`, and clears `PlaybackPositionTicks`/`PlayedPercentage` only for a different finished version.
- `UserDataManager.GetResumeUserDataBatch` lines 269–356: verified. Eligibility is `PlaybackPositionTicks > 0 || Played`; candidates must be primary without `PrimaryVersionId` with at least two versions.
- `DtoService.GetBaseItemDtos` lines 171–180 and `AttachUserSpecificInfo` lines 671–685: verified; batch user data and batch resume data are fetched and applied.
- `VersionResumeDataTests.cs` tests exist and match the cited behavior.

**Oracle Critique (Too Weak)**

The oracle verifies `VersionResumeData` and `ApplyTo`, but it does not require the result to be attached in the actual `GetUserDataDto`/DTO batch path. A wrong implementation could pass unit-level `VersionResumeData.ApplyTo` tests while never calling `resumeData.ApplyTo` in `DtoService` or `GetUserDataDto`. The proposal’s generator includes a DTO path, so this is fixable, but the formal oracle is under-specified about observing `dto.UserData.PlayedPercentage`/`PlaybackPositionTicks` in both single and batch DTO calls.

**Oracle Critique (Too Strict / Legitimate Failure)**

`GetAllVersions()` order is not clearly stable across calls; it expands media sources and deduplicates. The exact-tie “first eligible” oracle is fine, but if the fixture does not control/record `GetAllVersions()` order, the property can flakily fail. Also `GetUserDataBatch` returns default `UserItemData` entries rather than null, so the eligibility model must use “missing data => ineligible,” which the prose handles but the oracle’s pseudocode should make explicit.

**Overturning / Disconfirming Test**

Construct a primary and a newer completed alternate in `DtoService.GetBaseItemDtos` but stub `userDataRepository.GetResumeUserDataBatch` to return an empty dictionary. The proposed oracle for DTO output would fail incorrectly if `ApplyTo` is never invoked in the integration path; the disconfirming test should assert exactly the batch DTO propagation, not only the lower-level components.

**Recommended Revision (rev 2)**

- Merge the three levels: selector result, `VersionResumeData.ApplyTo`, and actual `DtoService`/`GetUserDataDto` output.
- Require recording and freezing `GetAllVersions()` order before selecting; treat missing user data as default/ineligible.
- State platform-independent null/`MinValue` tie semantics and a strict-order partition.

**Rubric Score (0–2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2 — documented and tested
- `feasibility_of_check`: 2 — small model plus existing tests
- `total`: 6
- `disposition`: **REVISE**

---

### RESEARCHER-02-P03 — Playlist duplicate entries, order, persistence

**Code Evidence Verification**

- `PlaylistManager.AddToPlaylistInternal` lines 216–274 verified; it does not de-duplicate resolved children.
- `UpdatePlaylist` lines 604–638 verified; `request.Ids` clears and re-adds.
- `PlaylistsController.GetPlaylistItems` lines 513–567 verified; it pages over `GetManageableItems()` filtered by visibility and assigns `PlaylistItemId` from `LinkedChild.ItemId`, which is not per-entry unique for duplicates.
- `AllowDuplicatePlaylistChildren` migration and `LinkedChildConfiguration` primary key `(ParentId, SortOrder)` verified.
- Important unresolved layer: `Playlist.UpdateToRepositoryAsync` and how `SortOrder` is assigned/repersisted for duplicate `ChildId` rows were not inspected in the proposal or my audit window.

**Oracle Critique (Too Weak)**

The oracle says “adds the supplied ids,” but `AddToPlaylistInternal` resolves inputs through `Playlist.GetPlaylistItems`, which expands `MusicGenre`, `MusicArtist`, and `Folder` into their child items. A correct Jellyfin implementation may produce a different ordered multiset than the raw requested IDs. The oracle must model **resolved/addable items**, not request IDs. Additionally, the proposal does not prove database persistence of duplicate rows with distinct `SortOrder`; a wrong repository could collapse duplicates while the in-memory `LinkedChildren` snapshot still looks correct.

**Oracle Critique (Too Strict / Legitimate Failure)**

If a generated input is a folder or artist, the actual expected output is the expansion of that item, so the proposed “same per-position item id values” oracle can false-fail a valid implementation. Duplicate entries also have non-unique `PlaylistItemId`; paging across duplicate boundaries is OK, but remove/move per-entry semantics are not available for duplicate child ids. The property correctly excludes remove-by-ItemId, but the generator should exclude expandable container ids from the direct-id model.

**Overturning / Disconfirming Test**

Add a `MusicArtist` ID to a playlist. `AddToPlaylistInternal` may create multiple linked children for that one requested ID. The proposed raw-ID oracle would fail. Revise to assert the *resolved media sequence*, then include a duplicate media item ID obtained from expansion.

**Recommended Revision (rev 2)**

- Model `resolve(ids, user, options)` before insertion.
- Persist/reload and inspect database `LinkedChildren` `(ParentId, SortOrder)` to verify duplicate multiplicity survives repository round-trip.
- Add a “non-expandable item type” partition plus a separate “expanding item” partition.

**Rubric Score (0–2 each)**

- `user_impact`: 2 — destructive data loss/order loss in playlists
- `strength_of_expectation`: 2 — migration and current code clearly support ordered multisets
- `feasibility_of_check`: 1 — repository-persistence details are complex and partly untraced
- `total`: 5
- `disposition`: **REVISE**

---

### RESEARCHER-02-P04 — Shared playlist move under visibility filtering

**Code Evidence Verification**

- `PlaylistManager.MoveItemAsync` lines 314–361 verified.
- `DetermineAdjustedIndex` lines 304–312 verified, with tests in `PlaylistManagerTests.cs`.
- `PlaylistsController.MoveItem` lines 408–435 verified.
- `Playlist.GetManageableItems` lines 159–170 and `IsVisible` lines 234–258 verified.
- Current code uses `accessibleChildren[newPriorItemIndex]` without a bound guard, so the property’s exclusion of `newIndex` outside the visible bounds is necessary.

**Oracle Critique (Too Weak)**

The oracle verifies the visible projection and hidden multiset/relative order, but it does not verify the **full-position placement** of hidden entries around the moved item. A wrong implementation that keeps visible projection correct but rotates the moved item incorrectly through hidden children would still pass the visible projection and hidden-relative-order checks because hidden relative order remains intact and the moved visible projection is unchanged.

**Oracle Critique (Too Strict / Legitimate Failure)**

The API/routes do not clearly define whether `newIndex` is visible-projection or full-playlist. Current implementation appears to use visible projection, but `newIndex` is a public opaque contract. Without a confirmed product decision, the visible-projection placement portion is speculative and could false-fail a valid full-list-index interpretation. Duplicate identical ItemIds are unsupported by `entryId` addressing; proposal admits this but still should separately test no-op moves.

**Overturning / Disconfirming Test**

Use `[H1, V1, H2, V2, V3]`, move `V3` to visible index 0. If product owners assert `newIndex` is in the **full** playlist, the expected full list is not the proposed visible-projection model. This would refute the placement part while retaining hidden preservation.

**Recommended Revision (rev 2)**

- Split into two invariants:
  1. Hidden entries are neither deleted nor duplicated, and their relative order is unchanged.
  2. If `newIndex` is confirmed as visible-projection index, visible projection equals the independent visible-list move model.
- Add a full-sequence position oracle for hidden entries, and a contract/route doc citation for `newIndex` semantics.
- Keep duplicate-ItemId exclusion.

**Rubric Score (0–2 each)**

- `user_impact`: 2 — shared playlist content corruption is severe
- `strength_of_expectation`: 2 — current code strongly indicates projection indexing, but API contract ambiguity lowers certainty
- `feasibility_of_check`: 1 — requires mocked visibility and full/pre- and post-sequence reconstruction
- `total`: 5
- `disposition`: **REVISE**

---

### RESEARCHER-02-P05 — Collection membership as durable unique grouping

**Code Evidence Verification**

- `CollectionManager.CreateCollectionAsync`, `AddToCollectionAsync`, `RemoveFromCollectionAsync`, `CollapseItemsWithinBoxSets`: verified in `target/Emby.Server.Implementations/Collections/CollectionManager.cs`.
- `AddToCollectionAsync` private method de-duplicates against current linked child IDs and appends only new items in request order.
- `RemoveFromCollectionAsync` always calls `UpdateToRepositoryAsync`, `QueueRefresh`, and fires `ItemsRemovedFromCollection`, even if all IDs were absent. The proposal acknowledges this nuance.
- Public `AddToCollectionAsync(Guid, IEnumerable<Guid>)` uses `fireEvent:true`; `CreateCollectionAsync` uses `fireEvent:false`.

**Oracle Critique (Too Weak)**

The oracle does not compare the persisted repository state after a **reload**; it mostly models `collection.LinkedChildren`. A broken `UpdateToRepositoryAsync` that drops/duplicates children while leaving the in-memory array correct could pass. The proposal’s “first_observation_point” says after `UpdateToRepositoryAsync`, but does not require a fresh item/repository read. Also the “ordered set” model should be explicit that it is a set with insertion order; a wrong implementation that preserves order but duplicates a removed attribute would not be caught.

**Oracle Critique (Too Strict / Legitimate Failure)**

`RemoveFromCollectionAsync` fires `ItemsRemovedFromCollection` for an all-absent request with an empty item list. The proposal wisely records rather than fails that behavior. However its oracle line “Add events must ... fire only when at least one item was appended” is valid for public add, but `CreateCollectionAsync` intentionally passes `fireEvent:false`; a generator that exercises `CreateCollectionAsync` as an add-like transition could incorrectly expect an event. Also `QueueRefresh` occurs only when membership actually changes, which matches.

**Overturning / Disconfirming Test**

Persist collection `[A]`, call `RemoveFromCollectionAsync([B])`, then reload from repository and inspect `LinkedChildren` and event arguments. If events/refresh are asserted too strictly for no-op removes, the property will false-fail. The independent set oracle should assert only membership outcome, not event semantics for no-op removes.

**Recommended Revision (rev 2)**

- Require a repository reload/readback after each mutation, not only in-memory `LinkedChildren`.
- Move event/refresh side effects into a separately denoted property: “no-op duplicate add produces no `ItemsAddedToCollection`; `CreateCollectionAsync` initial add never fires events.”
- Keep no-op remove event behavior as a product-question observation.

**Rubric Score (0–2 each)**

- `user_impact`: 2 — collection grouping/collapse impacts library presentation
- `strength_of_expectation`: 2 — implementation is explicit and testable
- `feasibility_of_check`: 2 — simple set model and existing manager
- `total`: 6
- `disposition`: **KEEP**, with minor revision recorded

---

### RESEARCHER-02-P06 — NFO save/import unknown-tag and user-data boundaries

**Code Evidence Verification**

Not fully verified in this final window. Source paths are present in `target/`; I did not read the exact lines of `BaseNfoSaver.cs`/`BaseNfoParser.cs` during this audit. The proposal itself openly notes that all concrete savers/parsers were not traced. Cite this as **partially verified** rather than refuted.

**Oracle Critique (Too Weak)**

The unknown-tag preservation oracle only says “every unknown element ... must appear,” but it does not require multiplicity preservation for same-name repeated unknown elements. A saver that drops the second `<externaltool><id>...` while retaining one could pass. It also does not verify that unknown subtrees remain exactly one copy each or that unknown namespace/prefix differences are handled.

**Oracle Critique (Too Strict / Legitimate Failure)**

`AddCustomTags` and XML serialization may legitimately normalize XML declaration, whitespace, self-closing tags, namespace prefixes, and attribute ordering. A byte/fidelity-sensitive comparison would false-fail. The proposal uses independent XML subtree equivalence, which is better, but any assertion that `isuserfavorite`, `userrating`, or resume round-trips would be too strict because parser support is not confirmed. Ensure the oracle never requires those fields imported.

**Overturning / Disconfirming Test**

Input NFO with two different `<externaltool>` elements; save; inspect post-save multiplicity. A lossy saver that keeps one can pass the current oracle. Revise the oracle to compare the ordered multiset of unknown top-level element names/subtree fingerprints.

**Recommended Revision (rev 2)**

- Add multiplicity-sensitive unknown-tag preservation.
- Specialize by item type once concrete savers/parsers are traced.
- Keep user-data import assertion limited to `watched`, `playcount`, `lastplayed` unless parser evidence is found for more.

**Rubric Score (0–2 each)**

- `user_impact`: 2 — NFO overwrites can destroy external local metadata
- `strength_of_expectation`: 1 — inferred from shared base classes; not fully verified per concrete types
- `feasibility_of_check`: 1 — XML sanitization/equivalence is subtle; needs per-type fixture
- `total`: 4
- `disposition`: **REVISE / DEFER** until concrete parser/saver trace is completed

---

### RESEARCHER-02-P07 — Playlist file import path resolution, encoding, containment

**Code Evidence Verification**

Partially verified: `Playlist.SupportedExtensions` and `IsPlaylistFile` exist and match. `PlaylistItemsProvider.cs` and `PlaylistItemsProviderTests.cs` path symbols were not directly read in this window. The proposal’s own Open Question 6 states that current code uses `StartsWith(libraryPath, OrdinalIgnoreCase)`, which is a critical implementation detail.

**Oracle Critique (Too Weak)**

The independent oracle checks extension, encoding, NFC/NFD normalization, library-root containment, and `FindByPath`. It does not model **case-insensitive path-prefix siblings** at the same string level if the actual implementation still uses `StartsWith`; a malicious sibling path could pass if the oracle uses the same string prefix rule. More importantly, it does not require a maximal/edge-specific `Path.GetRelativePath` boundary check beyond “existing file contained by eligible root.”

**Oracle Critique (Too Strict / Legitimate Failure)**

If the actual `TryResolvePlaylistItem` only uses `StartsWith` without path-boundary awareness, this proposed property will fail on the current 12.4.0 code in exactly the `Music` vs `Music Backup` sibling case. That is likely a real defect, but it is not yet a documented behavior/contract. If product owners decide external entries or prefix matching are supported, the containment oracle is too strict. Also encoding confidence auto-detection can legitimately differ by platform/registered code pages; requiring a specific legacy encoding to resolve can flakily fail in the test process.

**Overturning / Disconfirming Test**

Construct `/media/Music` root and `/media/Music Backup/song.mp3`. Import a playlist entry resolving to the sibling file. Current prefix-based code may link outside the root. This either disproves the containment property as a contract or exposes a security bug. Revise property to assert path-boundary containment if and only if product confirms that policy.

**Recommended Revision (rev 2)**

- Split into:
  1. Encoding/NFC/NFD path resolution (existing tests support this).
  2. Library-root containment with `Path.GetRelativePath`/separator-aware escalation, including sibling-prefix rejection.
- Parameterize platform-sensitive code pages and case sensitivity.
- Add symlink-aware exclusion if symlink traversal is not modeled.

**Rubric Score (0–2 each)**

- `user_impact`: 2 — playlist import security/path escape is high impact
- `strength_of_expectation`: 1 — inferred, partly contradicted by current `StartsWith` code
- `feasibility_of_check`: 1 — filesystem/platform/encoding setup is complex
- `total`: 4
- `disposition`: **REVISE / DEFER** pending direct `PlaylistItemsProvider` verification and product decision

---

## Researcher-05 Proposal Critiques

### RESEARCHER-05-P01 — Backup path confinement and restore safety

**Code Evidence Verification**

- `target/Jellyfin.Api/Controllers/BackupController.cs` lines 57–71, 119–126: verified exactly. `SanitizePath` uses `Path.GetFileName(Path.GetFullPath(path))` and combines with `BackupPath`. `StartRestoreBackup` checks `File.Exists` and schedules only on true. `GetBackup` does same for manifest lookup.
- `BackupService.ScheduleRestoreAndRestartServer` reference exists; scheduling call is direct after existence check.

**Oracle Critique (Too Weak)**

The property restricts caller-supplied paths to the basename under `BackupPath`, but does not require validation of the **existence check** beyond asking for 404/204. A wrong implementation that sanitizes correctly but passes an uncanonicalized path to `ScheduleRestoreAndRestartServer` could pass if the stub records the sanitized path; the oracle should capture the exact argument and compare it to `Path.Combine(BackupPath, Path.GetFileName(Path.GetFullPath(input)))`. The proposal does include this trigger evidence, so it is not egregiously weak.

**Oracle Critique (Too Strict / Legitimate Failure)**

The basename flattening means a valid backup stored in `BackupPath/subdir/archive.zip` is unreachable by path. If product expects nested subdirectories under backup path to be accessible, this restriction is too strict. The proposal’s generator includes `subdir/archive.zip` and expects basename projection, which matches actual code but may conflict with a plausible administration contract. On platform-dependent path handling, `Path.GetFullPath` on Linux can differ from Windows for mixed separators; the property should be platform-parameterized.

**Overturning / Disconfirming Test**

Place `good.zip` in `BackupPath/subdir` and request `subdir/good.zip`. Actual controller returns 404. If a product contract says nested backup files are discoverable/restorable by relative path, the property is invalid as written.

**Recommended Revision (rev 2)**

- Keep current-code strict confinement as one invariant.
- Add a separate product-decision property for nested backup files.
- Capture exact argument passed to `IBackupService` and 404/204 status; platform-parameterize separators.

**Rubric Score (0–2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2 — direct code
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **KEEP**

---

### RESEARCHER-05-P02 — Plugin image serving path confinement

**Code Evidence Verification**

- `target/Jellyfin.Api/Controllers/PluginsController.cs` lines 222–258: verified exactly. It uses `Path.TrimEndingDirectorySeparator`, `Path.GetFullPath(imagePath, pluginPath)`, and requires `StartsWith(pluginPath + Path.DirectorySeparatorChar)` and `File.Exists`. Traversal/sibling rejection is explicit.
- `PluginsControllerTests.cs` exists with sibling-prefix coverage.

**Oracle Critique (Too Weak)**

The proposed canonicalization oracle is string-prefix based, not inode/resolve-link based. The actual implementation also does not resolve symlinks/hardlinks or reparse points; a path inside `plugin.Path` that is a symlink to outside would pass both the implementation and the proposed oracle but would still serve outside bytes. A malicious/accidental plugin manifest `ImagePath` referencing a symlinked file is a concrete false-pass.

**Oracle Critique (Too Strict / Legitimate Failure)**

On Windows, `Path.GetFullPath(imagePath, pluginPath)` may leave a root-relative path or short-name representation that the string separator check rejects; a legitimate path could be incorrectly 404ed if canonicalization forms disagree. Also a plugin using `ImageResourceName` is another valid image source; the property scopes those out correctly, but accidental inclusion would false-fail.

**Overturning / Disconfirming Test**

Create `/plugins/A/logo.png` and make it a symlink to `/etc/passwd`. Request `logo.png`. Current code/proposed oracle return pass because string path is inside pluginPath; the real bytes are outside. A stronger test must compare resolved link targets or use a no-symlink policy.

**Recommended Revision (rev 2)**

- Add a second containment condition using `FileSystemInfo.ResolveLinkTarget` or equivalent canonical final target, and check target containment after resolving symlinks.
- Parameterize Windows/Unix separator differences.
- Keep embedded-resource branch excluded.

**Rubric Score (0–2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **REVISE** — strengthen against symlink escape; otherwise KEEP

---

### RESEARCHER-05-P03 — Branding configuration splashscreen preservation

**Code Evidence Verification**

Partially verified in this window; I did not directly read `ConfigurationController.cs` during final checks. Source paths exist. The claim is plausible and precise: `BrandingOptionsDto` excludes `SplashscreenLocation`, and the controller mutates a current `BrandingOptions` object before saving named configuration. Direct confirmation is still recommended before final acceptance.

**Oracle Critique (Too Weak)**

The oracle checks only `SplashscreenLocation` preservation. A wrong implementation that preserves that field but fails to preserve other hidden/unposted fields would pass. If the general expectation is “hidden/omitted fields preserve,” broaden to include all stable configuration fields not exposed by the DTO.

**Oracle Critique (Too Strict / Legitimate Failure)**

If `SplashscreenEnabled` is set to `false`, a product may legitimately clear `SplashscreenLocation` to avoid serving stale disabled resource. Current code may preserve it, but a future/documented behavior could differ while still being reasonable. The property’s alternative acknowledges full replacement, but the exact field-level interaction is not product-confirmed.

**Overturning / Disconfirming Test**

Find an in-repo caller/cleanup task that deletes `SplashscreenLocation` when branding disables splashscreen. If present, preservation would be too strong. Or test posting `SplashscreenEnabled=false` and read back; if location is expected to persist per current DTO omission, keep.

**Recommended Revision (rev 2)**

- Generalize to “all fields absent from `BrandingOptionsDto` are preserved across `UpdateBrandingConfiguration`,” with a specific positive/negative control for future extra fields.
- Add a product-question guard for disabling splashscreen.
- Directly cite the implementation lines once re-read.

**Rubric Score (0–2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2 — DTO omission is strong evidence
- `feasibility_of_check`: 2 — direct configuration mock/readback
- `total`: 6
- `disposition`: **KEEP**

---

### RESEARCHER-05-P04 — Backup creation scan-running fail-fast

**Code Evidence Verification**

- `target/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs` lines 269–277: verified. The `IsScanRunning` guard is the **first** operation in `CreateBackupAsync`, before `RunScheduledOptimisation`, free-space checks, directory creation, and zip creation. It logs a warning and throws `InvalidOperationException`.
- Claim is exactly supported.

**Oracle Critique (Too Weak)**

The oracle says “must not create/open the target zip file.” It does not require that the backup directory not be created. The guard occurs before directory creation, but a subtly wrong implementation that creates `backupFolder` before the guard would still pass the stated zip-file/no-optimization check. Add “no backup directory creation” or “no filesystem side effects beyond logging.”

**Oracle Critique (Too Strict / Legitimate Failure)**

The gate is unconditional and early; there is no legitimate path in current code to create a backup during a scan. A false failure would only arise from harness timing where `IsScanRunning` changes between check and observation, or from mocking side effects that create folders in call setup. The property should treat any observed directory creation as a harness issue if not attributable to code order.

**Overturning / Disconfirming Test**

Stub `ILibraryManager.IsScanRunning = true` and monitor `Directory.CreateDirectory(BackupPath)` because backup directory may be nonexistent. If a buggy reordering creates the directory before the guard, current oracle might miss it. Revise to assert no calls to directory creation as well as no `RunScheduledOptimisation`/`File.OpenWrite`.

**Recommended Revision (rev 2)**

- Add filesystem side-effect assertions for `Directory.CreateDirectory` and `File.OpenWrite`.
- Keep the exact `InvalidOperationException` message as a trigger evidence string.
- Exclude unrelated IO/free-space failures.

**Rubric Score (0–2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **KEEP**

---

### RESEARCHER-05-P05 — Backup robustness against localized database corruption

**Code Evidence Verification**

- `target/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs` lines 322–376 and 383–402: verified. `MoveNextAsync` exceptions are caught, logged, and the loop `continue`s. Serialization exceptions propagate/rethrow. Zip entry generation continues after the catch.
- `BackupServiceTests.CreateBackupAsync_WithCorruptKeyframeDataRow_SkipsRowAndCompletesBackup` test exists and matches.

**Oracle Critique (Too Weak)**

The oracle checks JSON array validity and presence of healthy rows, but it does not require **bounded progress** after a `MoveNextAsync` exception. If the same row repeatedly throws, the loop may spin forever. The proposed partition “one corrupt row with no healthy peers” is especially dangerous. Add a timeout/step budget or model an enumerator that throws once and then returns false/valuable rows, as the existing test likely does.

**Oracle Critique (Too Strict / Legitimate Failure)**

A corrupt row that throws on **every** `MoveNextAsync` can cause `CreateBackupAsync` to hang rather than complete. The property as written would false-fail by expecting completion for that unreachable/broken enumerator. Additionally, serialization exceptions are intentionally rethrown; the proposal correctly excludes them. Narrow the input partition to “throws once and then advances.”

**Overturning / Disconfirming Test**

Create an `IAsyncEnumerable` that always throws on `MoveNextAsync` for a table. The current implementation will not return in bounded time. A timeout verdict should be “inconclusive,” not violation. Revise the oracle’s predicate to require skip-and-advance evidence.

**Recommended Revision (rev 2)**

- Add `bounded_progress` with a deadline and termination condition.
- Replace “one corrupt row with no healthy peers” with “corrupt row then healthy row or enumeration end.”
- Verify archive JSON array opens and closes, and healthy rows survive.

**Rubric Score (0–2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2 — regression test explicitly documents behavior
- `feasibility_of_check`: 2 — existing test
- `total`: 6
- `disposition`: **REVISE** — add bounded progress/termination condition

---

### RESEARCHER-05-P06 — Authenticated user scoping in `RequestHelpers.GetUserId`

**Code Evidence Verification**

Partially verified. `RequestHelpers.cs` and `RequestHelpersTests.cs` exist. I did not directly read their lines in the final window, but the proposal cites specific test names and controller call sites (`FilterController` and `ItemsController`). The invariant is plausible and directly testable at helper level.

**Oracle Critique (Too Weak)**

Testing the helper directly is strong, but the property claims endpoints must not leak. A wrong implementation could bypass `GetUserId` in some controller while still passing helper-level tests. The oracle needs representative controller-level checks: before/after user-scoped query construction, not merely helper return. The proposal acknowledges representative controllers but does not specify which call paths are exhaustively covered.

**Oracle Critique (Too Strict / Legitimate Failure)**

Some endpoints may legally translate `SecurityException` into `Forbid` vs other status codes; the proposal excludes final HTTP status mismatches. Also API keys may intentionally resolve `Guid.Empty` as “no user scope,” and some callers may treat that as all-library search rather than reject. The open product question about `Guid.Empty` is real; without a product answer, asserting any endpoint behavior beyond helper return can false-fail.

**Overturning / Disconfirming Test**

Find an endpoint using `GetUserId` that intentionally catches or translates cross-user scans. Or use an API-key principal with omitted user and observe whether `SearchController` accepts `Guid.Empty`. If accepted as anonymous-search, the property must narrow to non-admin non-API-key users only.

**Recommended Revision (rev 2)**

- Split helper invariant from controller propagation invariant.
- Enumerate exactly the controllers under test and assert their downstream calls arguments rather than only status codes.
- Product-question guard for `Guid.Empty` in API-key/search context.

**Rubric Score (0–2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2 — tested helper behavior
- `feasibility_of_check`: 2 — unit plus controller mocks
- `total`: 6
- `disposition`: **KEEP**, with revision to make controller propagation explicit

---

### RESEARCHER-05-P07 — Search pagination prefix consistency

**Code Evidence Verification**

Partially verified. `RequestHelpers.GetOrderBy` and tests exist. `SearchManager.GetSearchHintsAsync` path is cited but I did not read its ordering/pagination code in this window. The proposal correctly labels the inference as implementation-derived without direct tests.

**Oracle Critique (Too Weak)**

The slice-consistency oracle assumes a single stable global ordered list before `StartIndex`/`Limit`. If the search manager calls search providers that internally limit/rank before merging, the unpaged and paged requests may legitimately have different candidate sets. The exclusion for exact-score ties is present, but a stable corpus may still produce different provider truncations between page calls. A wrong implementation with per-page re-ranking would pass only if tied/nondeterministic, and the property should require evidence that the same intermediate `orderedResults` candidate set was produced for every page.

**Oracle Critique (Too Strict / Legitimate Failure)**

If pagination is provider-aware or if `SearchManager` caps total provider output before merge, separate page requests may not be exact slices of one unpaged response. The product can legitimately define page-local semantics. The proposal’s disconfirming test acknowledges this, so the property should be revised to test `SearchManager` internal ordered-results path directly rather than the public endpoint concurrent-state path.

**Overturning / Disconfirming Test**

Run `SearchManager.GetSearchHintsAsync` with a provider stub that returns different result sets when called separately per page. The slice oracle fails even though the contract may permit provider-local ranking. Revise to freeze provider results/order and assert only post-merge pagination.

**Recommended Revision (rev 2)**

- Test at `SearchManager` level with deterministic mocked providers returning a fixed list.
- Record `orderedResults`, `StartIndex`, and `Limit` and compare slices from that single list.
- Model strict score ordering; treat ties as excluded.
- Do not assert across separate HTTP requests unless the whole search path is proven stateless.

**Rubric Score (0–2 each)**

- `user_impact`: 2 — search pagination is user-visible
- `strength_of_expectation`: 1 — inferred, no direct tests found
- `feasibility_of_check`: 1 — requires careful provider stubbing
- `total`: 4
- `disposition`: **REVISE / DEFER**

---

## Cross-Cutting Audit & Overlooked Gaps

Across these 14 proposals, several high-impact system interactions remain uncovered or under-specified:

1. **`BaseItem.UpdateToRepositoryAsync` and `SortOrder` persistence**:
   Multiple playlist/collection properties depend on linked-child persistence, but no proposal fully traced how `LinkedChildren` arrays map to `LinkedChildEntity.SortOrder` in the repository. This is the pivot for duplicate playlist entries, move-under-visibility, and collection ordering. A distinct property should target stable `SortOrder` generation for duplicate `ChildId` rows.

2. **`UserDataManager` cache coherence**:
   `SaveUserData` caches the last key after looping; `GetUserDataBatch` can then return a different `Key` than `GetUserData`. No reviewed proposal directly models this cache lifecycle. A high-value property would assert cache/key/DB consistency after save and reset operations (`ResetPlaybackStreamSelections`, item deletion/re-add).

3. **Authorization beyond `RequestHelpers.GetUserId`**:
   No proposal covers the `Authorize(Policy=...)` attributes around playlist/collection/backup endpoints, user visibility filtering in `DtoService`, or hidden/shared playlist ownership edits. There is likely a missing property around `Playlist.GetManageableItems()` returning hidden children to unprivileged callers before `IsVisible` filters.

4. **Symlink/path canonicalization across assets and backups**:
   `PluginsController` and `PlaylistItemsProvider` path containment properties do not resolve link targets. A cross-cutting canonical-containment property is missing and high-impact for arbitrary file-read exposure.

5. **Concrete NFO savers/parsers specialization**:
   The NFO property is only base-class-level. Missing properties include per-item-type XML node preservation, provider-id round-trips, and user-data import scope for movie/series/music. Additionally, XML external entity/DTD safety in NFO parsing was not considered.

6. **Library scan refresh side effects and event ordering**:
   Manager-level queue refreshes are captured, but the asynchronous completion/forced-save metadata refresh pipeline is not represented. A property testing “queued refresh does not mutate collection membership before caller’s first observation point” would complement the set/ordered-set properties.

7. **Database corruption beyond `KeyframeData`**:
   The backup corruption property covers enumeration exceptions only. Missing properties include serialization-throw rethrow behavior, transaction rollback on partial zip entries, and restore-side manifest/version compatibility.

8. **Search manager provider merging**:
   No proposal covers the exact merge/pagination unit, only an inferred public endpoint slice invariant. A direct property around `SearchManager.GetSearchHintsAsync` internal `orderedResults` construction would be stronger.

9. **Playlist file import path containment/encoding**:
   The `StartsWith` boundary weakness is significant enough to deserve its own security property, separate from encoding/NFC work.

No new property worksheets are forged in this critique; the reviewed worksheets should be revised per the per-proposal recommendations above before execution.
