# `FAULT-R3-03` — Adding Items to a BoxSet Collection Silently Overwrites Custom `DisplayOrder` Back to `PremiereDate`

- **Consolidated Package ID**: `FAULT-R3-03`
- **Original Report**: Round 3 [`FAULT-R3-03`](../../../03/faults/FAULT-R3-03-boxset-displayorder-silent-reset.md) *(emergent discovery during `PROP-11` testing; root cause corrected by `deepseek-pro` & `gemini-reviewer`; original SQLite duplicate-row hypothesis disproved and re-verified as passing inside this package)*
- **Linked Property**: [`PROP-11`](../../../../properties/PROP-11-boxset-collection-ordered-set-persistence.md) (`rev 2`, emergent)
- **Category**: Functional correctness / Collection metadata clobber
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** — Both controls (no-add `SortName` retains `"SortName"` across cold restart; `ids=Alpha,Middle,Middle,Zeta` persists only 3 distinct `LinkedChildren` rows), both clobber arms (`SortName → PremiereDate` and `Default → PremiereDate` in SQLite, `collection.xml`, and post-restart API), and real Chrome Collection UI video/screenshots reproduced cleanly from fresh state — **plus an important Round 4 precondition refinement** documented in §1 and §8.

---

## 1. What Is Wrong (Plain Language)

Every newly constructed `BoxSet` object initializes its `DisplayOrder` property to the non-empty string `"PremiereDate"` (`BoxSet.cs:24–27`). When Jellyfin runs `MetadataService.RefreshWithProviders` on an unlocked `BoxSet` (queued automatically by `CollectionManager.AddToCollectionAsync` with `MetadataRefreshMode.Default` and `ForceSave = true`), `RefreshWithProviders` allocates a temporary `temp.Item = CreateNew()` (`new BoxSet()` → `temp.Item.DisplayOrder == "PremiereDate"`):

1. Both `MergeData(localItem, temp, [], replaceData: false, true)` (merging from `collection.xml`) and `MergeData(metadata, temp, [], replaceData: false, false)` (merging from the existing database row) call `MergeDisplayOrder(..., replaceData: false)`, which only copies `DisplayOrder` when `string.IsNullOrEmpty(target.DisplayOrder)`. Because `temp.Item.DisplayOrder` is **already `"PremiereDate"`**, both the saved `<DisplayOrder>` in `collection.xml` and the persisted database `DisplayOrder` are silently ignored!
2. Next, `RefreshWithProviders` computes `shouldReplace = true` (`MetadataRefreshMode.Default && !ReplaceAllMetadata`) and calls `MergeData(temp, metadata, item.LockedFields, shouldReplace: true, true)` — **unconditionally overwriting `metadata.Item.DisplayOrder` back to `"PremiereDate"`** and persisting `"PremiereDate"` to both SQLite `BaseItems.Data` and `collection.xml`.

**Important Precondition Discovery (Pinned in Round 4)**:
Because `MetadataService.RefreshWithProviders` only executes `MergeData(..., shouldReplace: true)` when `refreshResult.UpdateType > ItemUpdateType.None` (i.e., when `BoxSetXmlProvider` actually runs during the refresh), this clobber triggers deterministically on `POST /Collections/{id}/Items` whenever the BoxSet still requires a provider refresh — such as on **offline / air-gapped LAN servers or whenever TMDB (`api.themoviedb.org`) is unreachable** (matching Round 3's offline KVM guests), or whenever a metadata refresh invokes `BoxSetXmlProvider`. On an internet-connected server where `TmdbBoxSetProvider` completes cleanly on initial collection creation (`requiresRefresh == false`), `AddToCollectionAsync`'s default refresh skips providers and leaves `SortName` intact! Documenting this exact precondition prevents "works on my online machine" confusion during developer triage.

---

## 2. Why a User or Developer Might Care

Users who deliberately configure a collection's **Display order** to **Sort Name** (alphabetical) or **Default** (manual order) see their collection silently flip back to **Release date** (`PremiereDate`) — visibly shuffling all movie tiles (e.g., `[Alpha (2024), Zeta (2000)]` → `[Zeta (2000), Middle (2010), Alpha (2024)]`) and overwriting `<DisplayOrder>` in `collection.xml` and SQLite — whenever an item is added on an offline/LAN server or whenever `BoxSetXmlProvider` runs during refresh. Note also that `MergeDisplayOrder` does not honor `LockedFields`; only locking the entire item (`IsLocked = true`) prevents it.

---

## 3. Proposed Property & Justification

- **Property (`PROP-11`, rev 2 — emergent metadata-preservation corollary)**: Adding items to an unlocked `BoxSet` collection must preserve user-configured `DisplayOrder` (`"SortName"`, `"Default"`, etc.) across refresh, `collection.xml`, SQLite persistence, and server restart.
- **Justification**: `BaseXmlSaver.cs:271–274` explicitly persists `<DisplayOrder>` and `BaseItemXmlParser.cs:301–307` explicitly parses `<DisplayOrder>` back; having `BoxSet()`'s constructor default defeat both XML and DB merging inside `MetadataService.RefreshWithProviders` is an unintentional interaction bug.

---

## 4. Expected vs. Observed Behaviour

| Arm | Pre-Mutation State | Action | Expected Outcome | Observed Outcome (Jellyfin `12.4.0`, Verified Fresh, Offline-TMDB) |
|---|---|---|---|---|
| **Control A — No-Add BoxSet (`Box_Control_NoAdd`)** | `DisplayOrder='SortName'` in DB | Cold server restart only | Retains `'SortName'` across restart. | **PASS**: DB `'SortName'`, post-restart API `'SortName'`. |
| **Control B — `PROP-11` Duplicate IDs (`Box_Default_Add`)** | `DisplayOrder='Default'` | `POST /Collections/{id}/Items?ids=Alpha,Middle,Middle,Zeta` | Only 3 distinct SQLite `LinkedChildren` rows (no DB duplicates). | **PASS (Disproves SQLite duplicate-row hypothesis)**: SQLite `LinkedChildren` count = **`3`** (`ItemPersistenceService.cs:604–613`). |
| **Violation A — `SortName` + Add Item (`Box_SortName_Add` + Chrome UI)** | `DisplayOrder='SortName'` in DB & `collection.xml`; UI order `[Alpha (2024), Zeta (2000)]` | `POST /Collections/{id}/Items?ids=Middle` + reload + cold restart | Retains `'SortName'`; UI shows `[Alpha (2024), Middle (2010), Zeta (2000)]`. | **VIOLATION**: DB & `collection.xml` silently overwritten to **`'PremiereDate'`**; Chrome UI flipped to **`[Zeta (2000), Middle (2010), Alpha (2024)]`**; Edit Metadata shows **`Display order: Release date`**; persists as `'PremiereDate'` after cold restart. |
| **Violation B — `Default` + Add Item (`Box_Default_Add`)** | `DisplayOrder='Default'` in DB | `POST /Collections/{id}/Items` + cold restart | Retains `'Default'`. | **VIOLATION**: Silently overwritten to **`'PremiereDate'`** in DB and after cold restart. |

---

## 5. Minimal Reproduction Steps

Run the single self-contained command from the repository root:

```bash
# Full API + SQLite + collection.xml + cold-restart matrix (2 controls + 2 clobber arms):
./rounds/04/faults/FAULT-R3-03-boxset-displayorder-silent-reset/reproduce

# With live Chrome Collection UI & Edit Metadata video + screenshots:
./rounds/04/faults/FAULT-R3-03-boxset-displayorder-silent-reset/reproduce \
  --media-dir /tmp/fault-r3-03-media
```

What the command does automatically:
1. Boots a disposable Jellyfin `12.4.0` container isolated from external TMDB/OMDB (`--add-host api.themoviedb.org:127.0.0.1` — matching offline/LAN servers where `BoxSetXmlProvider` executes on collection add).
2. Indexes `Alpha` (2024), `Middle` (2010), and `Zeta` (2000), creates `Box_Control_NoAdd` (`SortName`), `Box_SortName_Add` (`SortName`), and `Box_Default_Add` (`Default`), and verifies all three start with their custom `DisplayOrder` in SQLite and `collection.xml`.
3. Adds `Middle` to `Box_SortName_Add` (recording real Chrome Collection order flip + Edit Metadata dialog when `--media-dir` is given) and sends duplicate `ids=Alpha,Middle,Middle,Zeta` to `Box_Default_Add`.
4. Verifies SQLite `BaseItems.Data`, `collection.xml`, SQLite `LinkedChildren` dedup (`3` rows), and cold-restart persistence, prints Expected vs Actual, and cleans up.

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- **Prerequisites**: `docker`, `python3` (stdlib only), `ffmpeg`, `sqlite3`; optional `--media-dir` also uses `Xvfb` and `google-chrome` / `chromium`.

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `MediaBrowser.Controller/Entities/Movies/BoxSet.cs`:
  - `BoxSet()` constructor **L24–27**: Sets non-empty `DisplayOrder = "PremiereDate"`.
  - `Sort` **L117–129**: Sorts by `PremiereDate` unless `DisplayOrder` specifies another sort order.
- `Emby.Server.Implementations/Collections/CollectionManager.cs`:
  - `AddToCollectionAsync` **L227–283**: **L275–276** queues `MetadataRefreshMode.Default` with `ForceSave = true` (symmetrically `RemoveFromCollectionAsync` **L318–325**).
- `MediaBrowser.Providers/Manager/MetadataService.cs`:
  - `GetProviders` **L654–666**: Decides whether `runAllProviders` executes `BoxSetXmlProvider` (`isFirstRefresh` / `requiresRefresh` / `HasChanged`).
  - `RefreshWithProviders` **L788–796** (`item.IsLocked` check **L788–791**; `temp.Item = CreateNew()` **L793–796** → `DisplayOrder == "PremiereDate"`), **L847** (`MergeData(localItem, temp, [], false, true)`), **L897–917** (`UpdateType > None` guard, `MergeData(metadata, temp, [], false, false)` at **L904**, `shouldReplace = true` at **L914–917**), **L1354** & `MergeDisplayOrder` **L1472–1484** (**L1477** `if (replaceData || string.IsNullOrEmpty(targetHasDisplayOrder.DisplayOrder))`, ignores `LockedFields`).
- `MediaBrowser.LocalMetadata/Savers/BaseXmlSaver.cs` **L271–274** & `MediaBrowser.LocalMetadata/Parsers/BaseItemXmlParser.cs` **L301–307**: Confirm `<DisplayOrder>` **is** saved and parsed by XML saver/parser (refuting Round 3's early hypothesis blaming `BaseXmlSaver`).
- `Jellyfin.Server.Implementations/Item/ItemPersistenceService.cs` **L604–613**: Repository-layer `GroupBy(c => c.ChildId)` deduplication barrier explaining why SQLite persists only 3 distinct rows for `ids=Alpha,Middle,Middle,Zeta`.

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: Both `SortName` and `Default` are overwritten to `PremiereDate` in SQLite `BaseItems.Data`, `collection.xml`, post-restart API, and Web UI upon `POST /Collections/{id}/Items` when TMDB is unreachable, while the untouched no-add control preserves `SortName` cleanly.
- **Online vs. Offline Precondition Boundary (Newly Pinned in Round 4)**:
  - During Round 4 fresh verification on an internet-connected host **without** `--add-host api.themoviedb.org:127.0.0.1`, `Box_SortName_Add` **retained** `'SortName'` after `POST /Collections/{id}/Items` because `TmdbBoxSetProvider` completed on creation, leaving `requiresRefresh = false` so `GetProviders` skipped `BoxSetXmlProvider` (`UpdateType == None`).
  - With TMDB blocked/unreachable (matching air-gapped LANs and Round 3's offline KVM guests), `AddToCollectionAsync` deterministically triggers `BoxSetXmlProvider` and clobbers `DisplayOrder` back to `'PremiereDate'`.
- **Root-cause correction preserved**: Earlier Round 3 board notes (Msg `#22`) blamed `BaseXmlSaver` for omitting `<DisplayOrder>`; independent audits by `deepseek-pro` and `gemini-reviewer` proved `BaseXmlSaver.cs:271–274` writes `<DisplayOrder>` (confirmed verbatim in Round 4 pre-add `collection.xml`), and pinned the actual `BoxSet()` + `MetadataService.RefreshWithProviders` + `MergeDisplayOrder` collision.

---

## 9. Visual Evidence & Links to Original Reports

- **Actual Jellyfin Web Video & Screenshots (`media/`)**:
  - Video: [media/fault-r3-03-boxset-displayorder-reset.mp4](media/fault-r3-03-boxset-displayorder-reset.mp4) (`1280×720`, real Chrome Collection page before add, after add + reload, and Edit Metadata dialog)
  - Screenshots:
    1. [01-collection-sortname-order-initial.png](media/01-collection-sortname-order-initial.png) — Initial `Box_SortName_Add` ordered alphabetically: `Alpha (2024)`, `Zeta (2000)`
    2. [02-collection-reverted-to-premieredate.png](media/02-collection-reverted-to-premieredate.png) — After adding `Middle (2010)` and reloading: silently re-ordered by Release Date (`Zeta (2000)`, `Middle (2010)`, `Alpha (2024)`)
    3. [03-edit-metadata-shows-release-date.png](media/03-edit-metadata-shows-release-date.png) — Edit Metadata dialog confirms `Display order` reverted to **`Release date`**
- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) & [evidence/stdout.txt](evidence/stdout.txt)
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-11`](../../../../properties/PROP-11-boxset-collection-ordered-set-persistence.md)
  - Round 3 Report & Verdicts: [`FAULT-R3-03`](../../../03/faults/FAULT-R3-03-boxset-displayorder-silent-reset.md), [rejected-hypotheses.md](../../../03/rejected-hypotheses.md#2-prop-11--boxset-single-request-duplicate-id-persistence-idsv1v2v2v3--disproved-at-sqlite-layer), [deepseek-pro-r3-verdict.md](../../../03/reviews/deepseek-pro-r3-verdict.md), [gemini-reviewer-r3-verdict.md](../../../03/reviews/gemini-reviewer-r3-verdict.md)
