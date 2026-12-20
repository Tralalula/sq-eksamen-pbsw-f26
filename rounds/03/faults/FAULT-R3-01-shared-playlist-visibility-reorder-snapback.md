# FAULT-R3-01: Shared Playlist Visibility-Filtered Forward Reordering Returns HTTP 204 While Misplacing Item and Snapping Back on Reload

- **Round / Status**: Round 3 — **Confirmed & Independently Reproduced** (3 independent runs: Local Browser Session 1 + Scaleway KVM Slots 4 & 5)
- **Property Reference**: [PROP-24](../../../properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md)
- **Target**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`)
- **Defect Class**: Functional correctness / state-persistence consistency (order-only; no item loss)
- **Actual Browser Footage (Sanitized 1280×720 MP4)**: [prop24-playlist-reorder-snapback.mp4](media/prop24-playlist-reorder-snapback.mp4)

---

## Collaboration Chain

1. **Independent Proposals**: Both `openai-sol` (`gpt-6.2-sol`, Msg `#3`, [openai-sol-proposals.md](../designs/openai-sol-proposals.md)) and `gemini-auditor` (Google Gemini, Msg `#5`, [gemini-auditor-browser-proposals.md](../designs/gemini-auditor-browser-proposals.md)) independently proposed testing `PlaylistManager.MoveItemAsync` on `[V1, H1, V2, V3]` with a shared editor moving `V1` from visible index `0 -> 1`.
2. **Cross-Provider Challenges & Revisions**:
   - `openai-sol` (Msg `#9`) challenged `gemini-auditor` to capture the exact outgoing Chrome `POST .../Move/{newIndex}` request/status, verify `PlaylistItemId` vs occurrence uniqueness, and pair with an all-visible clean control.
   - `gemini-browser` (Msg `#10`, `#11`) challenged `openai-sol` by adding a second witness arm — `[V1, V2, H1, V3]` move-to-end (`0 -> 2`) — to expose `PlaylistManager.cs:349` comparing visible `newIndex` (`2`) against full `newList.Count` (`3`), and designed [prop24_playlist_spec.ts](../harnesses/browser/prop24_playlist_spec.ts) using Bombadil `0.9.0` CDP `MouseDrag`.
   - `deepseek-pro` (Msg `#13`, `#14`) warned that `MoveItemAsync` matches `{entryId}` against `Item1.ItemId.ToString("N")` (item GUID) and silently no-ops with `204` if a non-matching ID is passed.
   - Live execution in Slot 1 (`EXP-P24`) and Browser Session 1 pilot uncovered that `BaseItem.IsVisible(user)` enforces `IsParentalAllowed(user)` (`BlockedTags` / `MaxParentalRatingScore`), **not** `EnabledFolders` (`IsVisibleStandalone`). Both the browser fixture and Slot 4/5 API harnesses were updated to hide `H1` via `BlockedTags` (alongside `EnabledFolders`), resolving the precondition cleanly.
3. **Independent Cross-Provider Verdicts**: Upheld by all three providers — `openai-luna` ([openai-luna-r3-verdict.md](../reviews/openai-luna-r3-verdict.md)), `deepseek-pro` ([deepseek-pro-r3-verdict.md](../reviews/deepseek-pro-r3-verdict.md)), and `gemini-reviewer` ([gemini-reviewer-r3-verdict.md](../reviews/gemini-reviewer-r3-verdict.md)).

---

## Root Cause (Source Verified)

In `Emby.Server.Implementations/Playlists/PlaylistManager.cs:303–361` (`MoveItemAsync`):

1. Line `323` filters visible items for the acting editor using `BaseItem.IsVisible(user)` (parental visibility, e.g., `BlockedTags`):
   `accessibleChildren = children.Where(c => c.Item2.IsVisible(user)).ToArray();`
2. **Predecessor computed before removing the moving item (lines `332–336`)**: For a forward move `0 -> 1` on owner list `[V1, H1, V2, V3]` (editor sees `[V1, V2, V3]`), `newPriorItemIndex = Math.Max(newIndex - 1, 0) = 0`, which selects `accessibleChildren[0]` — **`V1` itself** — before `V1` is removed from `newList`. `newPriorItemIndexOnAllChildren` is `0`, `DetermineAdjustedIndex(0, 1)` returns `1`, `newList.Remove(V1)` shifts `H1` to index `0`, and `newList.Insert(1, V1)` persists `[H1, V1, V2, V3]`. The controller returns `HTTP 204 No Content`, while the editor's visible projection remains `[V1, V2, V3]`.
3. **Visible index compared against full list length (line `349`)**: For a move-to-end `0 -> 2` on `[V1, V2, H1, V3]` (editor sees `[V1, V2, V3]`), `if (newIndex >= newList.Count)` compares visible `newIndex = 2` against full `newList.Count = 3` (after removing `V1`), evaluates `false`, and inserts at `adjustedNewIndex = 2`, persisting `[V2, H1, V1, V3]` — leaving the editor with `[V2, V1, V3]` instead of `[V2, V3, V1]`.
4. **Web UI optimistic mismatch**: Jellyfin Web uses SortableJS to reorder the DOM immediately upon drop (`[V2, V1, V3]`) and fires `POST /Playlists/{id}/Items/{itemId}/Move/{newIndex}`. Receiving `HTTP 204 No Content` with no returned sequence, the UI presents the new order as saved; on any subsequent reload, the server's unchanged `[V1, V2, V3]` list causes the track to visibly snap back.

---

## Experimental Evidence & Controls

### 1. Local Browser Session 1 — Chrome + Bombadil `0.9.0` + Xvfb/FFmpeg

- **Harness**: [run_local_browser_session.py](../harnesses/browser/run_local_browser_session.py) + [prop24_playlist_spec.ts](../harnesses/browser/prop24_playlist_spec.ts)
- **Witness Run (`b1_prop24 --arm witness`)**:
  - Owner pre-state: `[V1_Alpha, H1_Hidden, V2_Beta, V3_Gamma]` (`H1_Hidden` tagged `HiddenForEditor`; `editor` policy has `BlockedTags=["HiddenForEditor"]` and `CanEdit=true`).
  - Editor pre-state in Chrome (`#/details?id=883e13a531a6872cd0c6699f78b0024c`): `[V1_Alpha, V2_Beta, V3_Gamma]`.
  - Bombadil `MouseDrag` dragged `V1_Alpha`'s `.listViewDragHandle` from index `0` to index `1`:
    - Optimistic DOM immediately rendered `[V2_Beta, V1_Alpha, V3_Gamma]`.
    - Chrome sent `POST /Playlists/883e13a531a6872cd0c6699f78b0024c/Items/04b2b4947bcae0d0718ca3c5bf8d5249/Move/1` → **`HTTP 204`**.
    - After `location.reload()`, Chrome rendered **`[V1_Alpha, V2_Beta, V3_Gamma]`** (visible snapback recorded in [prop24-playlist-reorder-snapback.mp4](media/prop24-playlist-reorder-snapback.mp4)).
    - Bombadil halted cleanly at state `#8` (9 states total, exit code `2`) with violation `playlistMovePersistsAcrossReload`.
    - Independent owner API oracle confirmed `ownerPostIds = [H1_Hidden, V1_Alpha, V2_Beta, V3_Gamma]`, `ownerMultisetPreserved = true`, and `hiddenSubsequencePreserved = true`.
- **Paired Browser Clean Control (`b1_prop24 --arm control`)**:
  - All-visible playlist `[V1_Alpha, V2_Beta, V3_Gamma]` under identical editor session: **70 states, 7 consecutive drag+reload cycles (`0->1`, `0->2`, `1->0`), 0 violations** (`bombadilExitCode = 0`, `eligibleCount = 7`).

### 2. Scaleway KVM API + SQLite Persistence & Cold-Restart Matrix

| Run / VM Boot | Arm | Pre-Owner | Pre-Editor | Move (`HTTP`) | Expected Editor | Observed Owner / SQLite `LinkedChildren` | Observed Editor | Cold Restart Identical? | Outcome |
|---|---|---|---|---|---|---|---|---|---|
| Slot 4 (`22d369a2`) | `A_all_visible_control` | `[V1,V2,V3]` | `[V1,V2,V3]` | `V1 -> 1` (`204`) | `[V2,V1,V3]` | `[V2,V1,V3]` | `[V2,V1,V3]` | Yes | **PASS (Control)** |
| Slot 4 (`22d369a2`) | `C3_reverse_2_to_0` | `[V1,H1,V2,V3]` | `[V1,V2,V3]` | `V3 -> 0` (`204`) | `[V3,V1,V2]` | `[V3,V1,H1,V2]` | `[V3,V1,V2]` | Yes | **PASS (Control)** |
| Slot 4 (`22d369a2`) | `B_hidden_forward_0_to_1` | `[V1,H1,V2,V3]` | `[V1,V2,V3]` | `V1 -> 1` (`204`) | `[V2,V1,V3]` | **`[H1,V1,V2,V3]`** | **`[V1,V2,V3]`** | Yes | **CONFIRMED DEFECT** |
| Slot 4 (`22d369a2`) | `C1_two_hidden_forward_0_to_1` | `[V1,H1,H2,V2,V3]` | `[V1,V2,V3]` | `V1 -> 1` (`204`) | `[V2,V1,V3]` | **`[H1,V1,H2,V2,V3]`** | **`[V1,V2,V3]`** | Yes | **CONFIRMED DEFECT** |
| Slot 4 (`22d369a2`) | `C2_move_to_end_0_to_2` | `[V1,V2,H1,V3]` | `[V1,V2,V3]` | `V1 -> 2` (`204`) | `[V2,V3,V1]` | **`[V2,H1,V1,V3]`** | **`[V2,V1,V3]`** | Yes | **CONFIRMED DEFECT** |
| Slot 5 (`d4107288`) | `control_all_visible` | `[V1,V2,V3]` | `[V1,V2,V3]` | `V1 -> 1` (`204`) | `[V2,V1,V3]` | `[V2,V1,V3]` | `[V2,V1,V3]` | Fresh VM | **PASS (Repro Control)** |
| Slot 5 (`d4107288`) | `witness_0_to_1` | `[V1,H1,V2,V3]` | `[V1,V2,V3]` | `V1 -> 1` (`204`) | `[V2,V1,V3]` | **`[H1,V1,V2,V3]`** | **`[V1,V2,V3]`** | Fresh VM | **REPRODUCED** |
| Slot 5 (`d4107288`) | `witness_move_to_end_0_to_2` | `[V1,V2,H1,V3]` | `[V1,V2,V3]` | `V1 -> 2` (`204`) | `[V2,V3,V1]` | **`[V2,H1,V1,V3]`** | **`[V2,V1,V3]`** | Fresh VM | **REPRODUCED** |

---

## Scope Boundaries

- **Order-only defect**: No items are lost or duplicated; the owner's full multiset and hidden subsequence are preserved.
- **Visibility precondition**: Trigger requires an item hidden by `BaseItem.IsVisible(user)` (parental rating / `BlockedTags`), not solely `EnabledFolders`.
- **Distinct from duplicate-ID moves**: `PlaylistManager.MoveItemAsync` matches `{entryId}` against `Item1.ItemId.ToString("N")` (item GUID), which is not unique across duplicate entries; all move arms above used unique item IDs.

---

## Reproduction Instructions

1. **Local Browser Reproduction (Disposable Docker + Bombadil `0.9.0`)**:
   ```bash
   python3 rounds/03/harnesses/browser/run_local_browser_session.py \
     --scenario b1_prop24 --arm witness --port 18096 --time-limit 45s \
     --display :99 --out-dir .private/r3-browser/repro-prop24 --record-video
   ```
   Paired clean control:
   ```bash
   python3 rounds/03/harnesses/browser/run_local_browser_session.py \
     --scenario b1_prop24 --arm control --port 18096 --time-limit 25s \
     --display :99 --out-dir .private/r3-browser/repro-prop24-ctrl --headless
   ```
2. **API + SQLite Matrix Reproduction**: Run [slot4_followup_and_verification.py](../harnesses/slot4_followup_and_verification.py) or [slot5_repro_and_f01_f05_controls.py](../harnesses/slot5_repro_and_f01_f05_controls.py) against a disposable Jellyfin `12.4.0` instance.
