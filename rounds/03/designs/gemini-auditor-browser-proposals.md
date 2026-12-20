# Round 3 Independent Review & Local Browser-Property Proposals (`gemini-auditor`)

- **Reviewer**: `gemini-auditor` (Google Gemini)
- **Target**: Jellyfin Server `12.4.0` (`83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Scope**: Strictly functional correctness, data integrity, reliability, and recovery (security vulnerability testing excluded). Read-only source audit against `/tmp/discovery-packets/researcher-01/target/` and Round 2 reports in `faults/`.

---

## Part 2: Local Bombadil Browser Experiment Proposals

All three proposals target the **real Jellyfin 12.4.0 Web UI** running inside a local disposable Jellyfin container, driven by Bombadil (`v0.9.0`) + real Chrome under Xvfb with unobstructed FFmpeg screen capture (zero simulated HTML UIs, zero credentials on screen, strict backend + browser-profile reset between trials).

---

### Proposal B1 — Shared Playlist Visibility-Filtered Reordering & Duplicate-Entry Move Integrity (`PROP-24`)
- **Hypothesis (Expected FAIL — High-Signal Data-Integrity UI Bug)**: In `PlaylistManager.MoveItemAsync` (`PlaylistManager.cs:314-361`), moving a visible item in a shared playlist containing hidden items (`[V1, H1, V2, V3]` or `[V1, V2, H1, V3]`) computes `newPriorItemIndex` against `accessibleChildren` (picking the moved item itself when `newIndex == 1` and `oldIndexAccessible == 0`) and compares `newIndex >= newList.Count` against the *full* list length, causing a visible Web UI move to silently snap back to the wrong position on reload. Likewise, moving/removing a duplicate entry in `[V1, V2, V1]` mutates the first occurrence (`FirstOrDefault` on `ItemId`) instead of the targeted row.
- **Disposable Fixture & Real Web UI Workflow**:
  - Disposable Jellyfin `12.4.0` container with 4 indexed short dummy MP4 videos: `V1`, `V2`, `V3` (rating `G`, visible to editor `U_edit`) and `H1` (rating `NC-17` or in a library excluded from `U_edit`).
  - **Arm A (Visibility-filtered move)**: Admin creates playlist `"SharedOrderMix"` = `[V1, H1, V2, V3]` (and variant `[V1, V2, H1, V3]`), shares with `U_edit` (`CanEdit: true`). Bombadil logs in as `U_edit` (pre-seeded auth in profile before recording, or via clean pre-clip login) and opens `#!/details?id=<playlistId>`.
  - **Arm B (Duplicate entries)**: Playlist `"DupMix"` = `[V1, V2, V1]` owned by `U_edit`.
  - User interacts with the real Web UI playlist list rows (drag-reorder handle / row `...` context menu reorder action), waits for settle, and triggers a full browser reload (`location.reload()`).
- **Bombadil `extract` Snapshot**:
  ```ts
  // Intent (lastMove) is written ONLY by registerCustomAction into window.__sqIntent,
  // never inferred from the DOM under test.
  const view = extract(({ document, window }) => ({
    hash: window.location.hash,
    loading: Boolean(document.querySelector(".docspinner, .loading-indicator:not(.hide)")),
    rows: Array.from(document.querySelectorAll(".itemsContainer .listItem")).map((el, idx) => ({
      idx,
      itemId: el.getAttribute("data-id") ?? "",
      playlistItemId: el.getAttribute("data-playlistitemid") ?? "",
      title: (el.querySelector(".listItemBodyText")?.textContent ?? "").trim(),
    })),
    intent: (window as any).__sqIntent ?? { seq: 0, phase: "idle", preOrder: [], fromIdx: -1, toIdx: -1 },
  }));
  ```
- **Eligibility Guard & Property**:
  - **Eligible state**: `hash.includes("details") && !loading && rows.length >= 2 && intent.seq > 0 && intent.phase === "reloaded"`.
  - **Named `always` rule (`playlistMovePersistsAcrossReload`)**: Whenever eligible, `rows.map(r => r.itemId)` MUST equal the independent pure-function result `expectedMove(intent.preOrder, intent.fromIdx, intent.toIdx)`, AND out-of-band trial post-check via admin API verifies `H1` survived with multiplicity `1` and unchanged relative order among hidden items.
  - **Bounded progress (`eventually(...).within(...)`)**: After a move action (`phase === "moving"`), loading must settle and enter `"reloaded"` within `10s` (cancelled by any superseding move).
  - **Actions (`weighted`)**: `moveRow(fromIdx, toIdx)` (only offered when `!loading && rows.length >= 3 && drag/move control is visible & enabled), `reloadPage` (high weight immediately after a move settles), and `"Wait"` while `loading` or in-flight.
- **Controls & Disconfirming Check**:
  - **Negative Control**: All-visible distinct playlist `[V1, V2, V3]` (zero hidden items, zero duplicates); moving `0 -> 2` settles and reloads as `[V2, V3, V1]` -> oracle passes.
  - **Positive Control**: Arm A (`[V1, H1, V2, V3]`, move `0 -> 1`) or deliberately wrong move target in test fixture -> oracle flags visible snap-back (`[V1, V2, V3]` instead of `[V2, V1, V3]`).
  - **Disconfirming Check**: Capture the `POST /Playlists/{id}/Items/{entryId}/Move/{newIndex}` HTTP status (`204`) alongside pre-reload DOM vs post-reload DOM to separate optimistic frontend reordering bugs from server-side `MoveItemAsync` persistence bugs.
- **Real Browser Video Criteria (Xvfb + FFmpeg)**: Unobstructed `1280x720` Chrome footage showing `"SharedOrderMix"` listing `[V1, V2, V3]`, visible user reorder of `V1` past `V2`, full browser refresh (`F5`), and the post-reload list snapping back to `[V1, V2, V3]` (or landing at index 1 instead of index 2 on `[V1, V2, H1, V3]`).

---

### Proposal B2 — Rejected Sole-Admin Deletion UI Reachability & Destructive Side-Effect Symptom (`PROP-03` / `FAULT-07`)
- **Hypothesis (Expected FAIL if UI exposes delete; otherwise UI-Guard Disproof)**: `FAULT-07` proved `DELETE /Users/{soleAdminId}` fails (`400`/`500`) yet revokes the admin's active token and deletes their private playlists. This browser experiment tests whether the **real Jellyfin 12.4.0 Admin Dashboard UI** (`#!/dashboard/users`) suppresses deletion of the sole/current admin (0 eligible delete controls -> UI-layer guard prevents accidental click) OR exposes the Delete action and visibly triggers session ejection to `#!/login` plus permanent loss of the admin's private playlist.
- **Disposable Fixture & Real Web UI Workflow**:
  - Fresh Jellyfin `12.4.0` container with sole administrator `admin` + 1 non-admin `viewer` (Partition A: `adminCount == 1, userCount == 2`) AND a separate isolated arm with only `admin` (Partition B: `userCount == 1`).
  - `admin` owns private playlist `"AdminWeekendMix"` (2 episodes) and shared playlist `"FamilyMix"` (shared with `viewer`).
  - Bombadil navigates `#!/list?type=Playlist` (confirming `"AdminWeekendMix"` is rendered), then opens `#!/dashboard/users`, opens the user card menu (`...`) for `admin`, clicks **Delete** (if present/enabled), confirms the real confirmation modal, observes the error toast/dialog, and navigates back to `#!/list?type=Playlist` (plus full reload).
- **Bombadil `extract` Snapshot**:
  ```ts
  const view = extract(({ document, window }) => ({
    hash: window.location.hash,
    onLoginScreen: window.location.hash.includes("login") || Boolean(document.querySelector("#loginPage, .manualLoginForm")),
    loading: Boolean(document.querySelector(".docspinner")),
    userCards: Array.from(document.querySelectorAll(".localUsers .card")).map(c => ({
      id: c.getAttribute("data-userid") ?? c.getAttribute("data-id") ?? "",
      name: (c.querySelector(".cardText")?.textContent ?? "").trim(),
    })),
    deleteMenuVisible: Boolean(document.querySelector(".actionSheetMenuItem[data-id='delete'], button[data-action='delete']")),
    confirmDialogOpen: Boolean(document.querySelector(".dialogContainer .btnConfirm, .confirmDialog")),
    playlistTitles: Array.from(document.querySelectorAll(".itemsContainer .cardText-first")).map(e => (e.textContent ?? "").trim()),
    intent: (window as any).__sqIntent ?? { deleteAttempted: false, expectedAdminId: "", prePlaylists: [] },
  }));
  ```
- **Eligibility Guard & Property**:
  - **Eligible state**: `intent.deleteAttempted === true && !loading && !confirmDialogOpen` (explicitly count eligible states: if `deleteMenuVisible` is never true for `admin`, Bombadil logs `0` eligible triggers—cleanly proving a UI guard rather than claiming a false pass!).
  - **Named `always` rule (`rejectedAdminDeletePreservesSessionAndPlaylists`)**: Once eligible (after rejected delete of sole admin):
    1. `!onLoginScreen` (active admin session MUST NOT be revoked/ejected), AND
    2. When on `#!/list?type=Playlist` after reload, every title in `intent.prePlaylists` (`"AdminWeekendMix"`) MUST still be present in `playlistTitles`.
- **Controls & Disconfirming Check**:
  - **Negative Control**: Two-admin fixture (`admin1`, `admin2`): deleting `admin2` from Dashboard succeeds (`204`), removes `admin2`'s card, keeps `admin1` logged in, and preserves `admin1`'s playlists -> oracle passes.
  - **Positive Control**: Triggering `DELETE /Users/{adminId}` on sole admin (either via UI click if exposed, or via a dedicated diagnostic control arm verifying the oracle catches login redirect + missing `"AdminWeekendMix"`).
  - **Disconfirming Check**: Inspect whether `jellyfin-web` hides the Delete button ONLY for `currentUser.Id` (self-delete) vs all sole admins. Test both `admin` viewing `#!/dashboard/users` AND inspect network tab for whether `DELETE /Users/{adminId}` was ever sent.
- **Real Browser Video Criteria (Xvfb + FFmpeg)**: Continuous Chrome capture showing (1) `"AdminWeekendMix"` visible in Playlists, (2) Dashboard -> Users -> Delete attempt on `admin` -> error alert, (3) immediate forced redirect to Login screen (or explicit menu screenshot proving Delete is absent), and (4) post-relogin Playlists view showing `"AdminWeekendMix"` permanently gone.

---

### Proposal B3 — Manual BoxSet Collection Ordered-Set Idempotency & Reload Durability (`PROP-11`) *(Plausible-to-PASS / Disproved Hypothesis)*
- **Hypothesis (Plausible PASS — Designed to Test Whether Real Web UI Preserves Ordered-Set Durability)**: Source inspection of `CollectionManager.AddToCollectionAsync` (`CollectionManager.cs:243-253`) shows deduplication fails for duplicate IDs inside a *single* API payload (`[A, A]`), **but** succeeds across sequential requests (`currentLinkedChildrenIds.Contains(id)` checks already-persisted links). This experiment tests whether real Web UI curation workflows—creating BoxSet `"SciFiBox"`, adding `M1`, opening "Add to collection" again to re-add `M1` (idempotency), adding `M2` and `M3`, removing `M1`, re-adding `M1` (appends at end), plus rapid double-click on the modal's Add submit button, interleaved with full browser reloads—ever produce duplicate cards, dropped items, or order corruption on `#!/details?id=<collectionId>`. Under normal sequential UI interactions this hypothesis is **plausibly expected to PASS** (disproving UI-level BoxSet corruption), while rapid double-click probes the concurrent-add edge!
- **Disposable Fixture & Real Web UI Workflow**:
  - Fresh Jellyfin `12.4.0` container with 4 distinct dummy MP4 movies (`M1: Alpha`, `M2: Beta`, `M3: Gamma`, `M4: Delta`) in a Movies library, logged in as `admin` (pre-authenticated browser profile).
  - Bombadil drives real Jellyfin Web UI actions:
    1. Open `M1` menu -> **Add to collection** -> **New** `"SciFiBox"` -> submit.
    2. Repeat **Add to collection** -> select `"SciFiBox"` on already-present `M1` (duplicate-add partition) and on new items `M2`, `M3`.
    3. Navigate to `"SciFiBox"` detail page (`#!/details?id=<collectionId>`), trigger **Remove from collection** on a present item, re-add it via Movies view, and trigger full `location.reload()` after each mutation.
    4. Optional swarm/burst arm: rapid double-click on the modal submit button when adding an unlinked item `M4`.
- **Bombadil `extract` Snapshot**:
  ```ts
  const view = extract(({ document, window }) => ({
    hash: window.location.hash,
    loading: Boolean(document.querySelector(".docspinner")),
    modalOpen: Boolean(document.querySelector(".dialogContainer .formDialogContent")),
    submitEnabled: Boolean(document.querySelector(".dialogContainer button[type='submit']:not([disabled])")),
    collectionCards: Array.from(document.querySelectorAll(".childrenItemsContainer .card, .itemsContainer .card")).map(c => ({
      id: c.getAttribute("data-id") ?? "",
      title: (c.querySelector(".cardText-first")?.textContent ?? "").trim(),
    })),
    model: (window as any).__sqBoxSetModel ?? { seq: 0, collectionId: "", expectedOrderedIds: [], phase: "idle" },
  }));
  ```
- **Eligibility Guard & Property**:
  - **Eligible state**: `hash.includes(model.collectionId) && !loading && !modalOpen && model.seq > 0 && model.phase === "reloaded"`.
  - **Named `always` rule (`boxSetOrderedSetSurvivesReload`)**: Whenever eligible:
    1. **Uniqueness (no duplicates)**: `new Set(ids).size === ids.length`, AND
    2. **Exact membership & persistence**: `ids` (sorted/ordered per the collection's explicit display order setting—pinned to `Default` / `SortOrder` in fixture) matches `model.expectedOrderedIds` with zero missing or extra items.
  - **Actions (`weighted`)**: `addItemToCollection(movieId)` (including already-present items), `removeItemFromCollection(movieId)`, `navigateAndReloadCollection`, and `"Wait"` while `loading || modalOpen`.
- **Controls & Disconfirming Check**:
  - **Positive Control**: Seed `"SciFiBox"` via a single duplicate API payload `POST /Collections/{id}/Items?ids=M1,M1` (or mutant fixture duplicating a card) and open `#!/details?id=<collectionId>` -> verify Bombadil immediately fires `boxSetOrderedSetSurvivesReload` on `Set(ids).size !== ids.length`!
  - **Negative Control**: Create `"SciFiBox"` with `[M1]`, add `M2`, reload -> `[M1, M2]` with zero duplicates -> oracle passes.
  - **Disconfirming Check**: Pin collection sort order in UI (`SortBy=Default`) before assertions so alphabetical/release-date default sorting on `BoxSet` does not create false order failures! Also log eligible state counts across >= 30 reload checkpoints and separate sequential-click trials from rapid-double-click trials so any pass or race failure is cleanly attributed.
- **Real Browser Video Criteria (Xvfb + FFmpeg)**: Clean `1280x720` Chrome capture showing the real "Add to collection" modal creating `"SciFiBox"`, re-adding `M1` to `"SciFiBox"`, navigating to `"SciFiBox"`, full browser reload (`F5`), and visual inspection of the rendered movie cards (proving exact count, zero duplicates, and persistence across reload—or immediately exposing duplicate cards if the double-click burst triggers a race).
