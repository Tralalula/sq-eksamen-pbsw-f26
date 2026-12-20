# FAULT-R3-03: Adding Items to a BoxSet Collection Silently Overwrites Custom `DisplayOrder` Back to `PremiereDate`

- **Round / Status**: Round 3 — **Confirmed & Independently Reproduced** (3 independent Scaleway KVM boots: Slots 1, 4, and 5)
- **Property Reference**: Emergent functional discovery during [PROP-11](../../../properties/PROP-11-boxset-collection-ordered-set-persistence.md) testing *(Note: the original single-request duplicate-row hypothesis was **DISPROVED** at the SQLite persistence layer; see [rejected-hypotheses.md](../rejected-hypotheses.md))*
- **Target**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`)
- **Defect Class**: Functional correctness / metadata persistence clobber

---

## Collaboration Chain (Including Cross-Provider Root-Cause Correction!)

1. **Precondition Insight (`openai-sol`, `gpt-6.2-sol`)**: While challenging `gemini-auditor`'s `B3` proposal (Msg `#9`), `openai-sol` noticed `BoxSet.cs:117–148` falls back to `PremiereDate` sorting unless `DisplayOrder = "Default"` is persisted, and added explicit `DisplayOrder` before/after verification to [slot1_functional_api.py](../harnesses/slot1_functional_api.py).
2. **Accidental Discovery in Slot 1**: Scaleway KVM Slot 1 (boot `5cf58e0b`, Msg `#16`) set `DisplayOrder = "Default"` via `POST /Items/{collectionId}`, verified `display_order_db = "Default"` in SQLite `BaseItems.Data`, and then observed `DisplayOrder` silently flip to **`"PremiereDate"`** across **all three arms (A, B, and C)** immediately after `POST /Collections/{id}/Items`.
3. **Controlled Confirmation & Independent Reproduction (Slots 4 & 5)**:
   - Scaleway KVM Slot 4 (boot `22d369a2`, Msg `#22`) tested both `DisplayOrder = "SortName"` and `DisplayOrder = "Default"` with a paired **no-add control** (`C_control_no_add`): adding an item reset both to `"PremiereDate"` across cold restart, while the no-add control retained `"SortName"` across cold restart.
   - Scaleway KVM Slot 5 (boot `d4107288`, Msg `#23`) independently reproduced `SortName -> PremiereDate` on add versus `SortName -> SortName` on the no-add control on a fresh VM.
4. **Cross-Provider Root-Cause Correction (`deepseek-pro` & `gemini-reviewer`)**:
   - In Msg `#22`, the coordinator initially hypothesized that `BaseXmlSaver`/`BoxSetXmlSaver` omitted `<DisplayOrder>` from `collection.xml`.
   - Both **`deepseek-pro`** ([deepseek-pro-r3-verdict.md](../reviews/deepseek-pro-r3-verdict.md)) and **`gemini-reviewer`** ([gemini-reviewer-r3-verdict.md](../reviews/gemini-reviewer-r3-verdict.md)) independently audited the source and **refuted that initial explanation**: `BaseXmlSaver.cs:271–274` *does* write `<DisplayOrder>`. `gemini-reviewer` traced the exact true root cause in `BoxSet.cs:24–27` and `MetadataService.cs:793–917, 1472–1484`.
   - Upheld functionally by all three providers (`openai-luna`, `deepseek-pro`, `gemini-reviewer`).

---

## Root Cause (Source Verified & Cross-Provider Audited)

The clobber is caused by the interaction between `BoxSet`'s non-empty constructor default and `MetadataService.RefreshWithProviders` during default metadata refresh:

1. **`BoxSet()` constructor (`MediaBrowser.Controller/Entities/Movies/BoxSet.cs:24–27`)**:
   ```csharp
   public BoxSet()
   {
       DisplayOrder = "PremiereDate";
   }
   ```
   Every newly constructed `BoxSet` starts with a **non-empty** `DisplayOrder = "PremiereDate"`.
2. **Refresh triggered by collection edits (`Emby.Server.Implementations/Collections/CollectionManager.cs:275–276`)**:
   `AddToCollectionAsync` (and symmetrically `RemoveFromCollectionAsync` at `:314–322`) calls `_providerManager.QueueRefresh(collection.Id, refreshOptions, RefreshPriority.High)` with `MetadataRefreshMode.Default` and `ForceSave = true`.
3. **Temporary item swallows both XML and DB values (`MediaBrowser.Providers/Manager/MetadataService.cs:793–796, 847, 904, 912–917, 1472–1484`)**:
   - `RefreshWithProviders` instantiates `temp.Item = CreateNew()` (`new BoxSet()` → `temp.Item.DisplayOrder == "PremiereDate"`).
   - Both `MergeData(localItem, temp, [], replaceData: false, true)` (line `847`) and `MergeData(metadata, temp, [], replaceData: false, false)` (line `904`) call `MergeDisplayOrder(..., replaceData: false)`:
     ```csharp
     if (replaceData || string.IsNullOrEmpty(targetHasDisplayOrder.DisplayOrder))
     ```
     Because `temp.Item.DisplayOrder` is already `"PremiereDate"` (non-empty), **both** the saved `collection.xml` `<DisplayOrder>` and the persisted DB `DisplayOrder` are silently ignored!
   - Lines `914–917` then set `shouldReplace = true` (for `MetadataRefreshMode.Default && !ReplaceAllMetadata`) and execute `MergeData(temp, metadata, item.LockedFields, shouldReplace: true, true)`. With `replaceData == true`, `MergeDisplayOrder` unconditionally overwrites `metadata.Item.DisplayOrder` with `"PremiereDate"`, and `SaveItemAsync` persists `"PremiereDate"` back to SQLite `BaseItems.Data` and `collection.xml`.
   - Note: `MergeDisplayOrder` (`MetadataService.cs:1354, 1472–1484`) does not check `LockedFields`; only setting full `item.IsLocked = true` short-circuits `RefreshWithProviders` (line `789`).

---

## Experimental Evidence & Controls

| Run / VM Boot | Arm | Initial `DisplayOrder` Set via `POST /Items/{id}` | Mutation | SQLite `BaseItems.Data.DisplayOrder` After Mutation | After Cold Server Restart | Outcome |
|---|---|---|---|---|---|---|
| Slot 1 (`5cf58e0b`) | `EXP-P11` Arms A, B, C | `"Default"` (verified in DB) | `POST /Collections/{id}/Items` (`204`) | **`"PremiereDate"`** (all 3 arms) | **`"PremiereDate"`** | **DISCOVERED** |
| Slot 4 (`22d369a2`) | `A_sortname_reset_on_add` | `"SortName"` (verified in DB) | `POST /Collections/{id}/Items?ids=V2` (`204`) | **`"PremiereDate"`** | **`"PremiereDate"`** | **CONFIRMED DEFECT** |
| Slot 4 (`22d369a2`) | `B_default_reset_and_single_call_dup` | `"Default"` (verified in DB) | `POST /Collections/{id}/Items?ids=V1,V2,V2,V3` (`204`) | **`"PremiereDate"`** | **`"PremiereDate"`** | **CONFIRMED DEFECT** |
| Slot 4 (`22d369a2`) | `C_control_no_add` | `"SortName"` (verified in DB) | *None* (cold restart only) | `"SortName"` | **`"SortName"`** | **PASS (Clean Control)** |
| Slot 5 (`d4107288`) | `REPRO-R3-03` add arm | `"SortName"` | `POST /Collections/{id}/Items?ids=V2` (`204`) | `"PremiereDate"` | **`"PremiereDate"`** | **REPRODUCED** |
| Slot 5 (`d4107288`) | `REPRO-R3-03` no-add control | `"SortName"` | *None* (cold restart only) | `"SortName"` | **`"SortName"`** | **PASS (Repro Control)** |

---

## Scope Boundaries

- **Distinct from duplicate-membership testing**: This is a collection `DisplayOrder` metadata-persistence defect, completely independent of child-item deduplication (which passed at the SQLite layer; see [rejected-hypotheses.md](../rejected-hypotheses.md)).
- **Applies to unlocked BoxSets undergoing default refresh**: Empirically verified on `POST /Collections/{id}/Items` for `DisplayOrder ∈ {"SortName", "Default"}`. Source inspection indicates any unlocked `BoxSet` undergoing `MetadataRefreshMode.Default` (including `RemoveFromCollectionAsync` or manual metadata refresh) traverses the same `MetadataService.RefreshWithProviders` path.

---

## Reproduction Instructions

Run [slot4_followup_and_verification.py](../harnesses/slot4_followup_and_verification.py) (`EXP-P11-DISPLAYORDER`) or [slot5_repro_and_f01_f05_controls.py](../harnesses/slot5_repro_and_f01_f05_controls.py) (`REPRO-R3-03-BOXSET-DISPLAYORDER`) against a disposable Jellyfin `12.4.0` instance:
1. Create a collection: `POST /Collections?name=TestBox&ids={V1}`.
2. Fetch `GET /Users/{adminId}/Items/{collectionId}`, set `"DisplayOrder": "SortName"`, and save via `POST /Items/{collectionId}`.
3. Verify `DisplayOrder` is `"SortName"` in `BaseItems.Data` (and survives cold restart when untouched).
4. Add an item via `POST /Collections/{collectionId}/Items?ids={V2}` and wait ~2s for queued refresh.
5. Observe `DisplayOrder` in `BaseItems.Data` (and `GET /Users/{adminId}/Items/{collectionId}`) has silently reverted to `"PremiereDate"` and remains `"PremiereDate"` after server restart.
