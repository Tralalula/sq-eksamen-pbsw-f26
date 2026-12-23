# `FAULT-R3-01` — Shared Playlist Visibility-Filtered Forward Reordering Returns `HTTP 204` While Misplacing Item and Snapping Back on Reload

- **Consolidated Package ID**: `FAULT-R3-01`
- **Original Report**: Round 3 [`FAULT-R3-01`](../../../03/faults/FAULT-R3-01-shared-playlist-visibility-reorder-snapback.md) (upheld independently by `openai-luna`, `deepseek-pro`, and `gemini-reviewer`)
- **Linked Property**: [`PROP-24`](../../../../properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md) (`rev 2`)
- **Category**: Functional correctness / State-persistence consistency (order-only; zero item loss)
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** — Both passing controls (all-visible `0 → 1` and reverse `2 → 0` with hidden item), both forward hidden-item defects (`0 → 1` snapback and `0 → 2` move-to-end misplacement), cold-restart persistence, and real Chrome drag-and-drop video/screenshots reproduced cleanly from fresh state.

---

## 1. What Is Wrong (Plain Language)

When a shared playlist contains an item hidden from a collaborator via parental/tag controls (`BaseItem.IsVisible(user)` / `BlockedTags`) — for example, owner order `[V1_Alpha, H1_Hidden, V2_Beta, V3_Gamma]`, where the collaborator (`CanEdit=true`) sees `[V1_Alpha, V2_Beta, V3_Gamma]` — forward drag-and-drop reordering in Jellyfin returns **`HTTP 204 No Content`** while misplacing the moved item:

1. **Forward move `0 → 1` (`V1_Alpha` dragged below `V2_Beta`)**: Jellyfin Web optimistically updates the DOM to `[V2_Beta, V1_Alpha, V3_Gamma]` and sends `POST /Playlists/{id}/Items/{V1_Guid}/Move/1` → `HTTP 204`. On the server, `PlaylistManager.MoveItemAsync` selects the predecessor `accessibleChildren[newIndex - 1]` (`V1_Alpha` **itself**) *before* removing `V1_Alpha`, persisting owner order `[H1_Hidden, V1_Alpha, V2_Beta, V3_Gamma]`. Because the collaborator's visible projection is still `[V1_Alpha, V2_Beta, V3_Gamma]`, **the track visibly snaps back to position 0 on page reload**.
2. **Move-to-end `0 → 2` (`[V1_Alpha, V2_Beta, H1_Hidden, V3_Gamma]`, editor moves `V1_Alpha` to index `2`)**: `MoveItemAsync` compares visible `newIndex` (`2`) against full `newList.Count` (`3` after removing `V1_Alpha`), misses the append-to-end branch, and persists `[V2_Beta, H1_Hidden, V1_Alpha, V3_Gamma]` — leaving the collaborator with `[V2_Beta, V1_Alpha, V3_Gamma]` instead of `[V2_Beta, V3_Gamma, V1_Alpha]`.

No items are lost or duplicated; the owner's multiset and hidden subsequence are preserved.

---

## 2. Why a User or Developer Might Care

In family/shared-server setups where parents share playlists with kids or restricted accounts (using `BlockedTags` or `MaxParentalRatingScore`), collaborators dragging tracks forward see the UI accept the reorder cleanly (`204`), only for their changes to snap back or land in the wrong position upon refresh. Both bugs sit inside a single 48-line method (`PlaylistManager.MoveItemAsync`).

---

## 3. Proposed Property & Justification

- **Property (`PROP-24`, rev 2)**: *Playlist Multiplicity, Order Persistence & Hidden-Child Preservation Under Filtered Moves*
- **Rule**: When a shared editor seeing a visibility-filtered subset invokes `MoveItemAsync(entryId, newIndex)` (`0 <= newIndex < visibleCount`), every hidden entry must survive with multiplicity 1 and unchanged relative order, **and** the editor's post-move visible projection must match moving `entryId` to `newIndex` in the visible sequence (persisting across reload and server restart).
- **Justification**: `PlaylistManager.MoveItemAsync` explicitly implements visibility-filtered index translation (`accessibleChildren`, `DetermineAdjustedIndex`) — returning `HTTP 204` while failing to achieve the requested visible order contradicts the method's documented purpose.

---

## 4. Expected vs. Observed Behaviour

| Arm | Pre-State (Owner / Editor) | Move (`HTTP`) | Expected Editor Order | Observed Owner & Editor (Before & After Cold Restart) | Outcome |
|---|---|---|---|---|---|
| **Control A — All-visible `0 → 1`** | `[V1, V2, V3]` / `[V1, V2, V3]` | `V1 → 1` (`204`) | `[V2, V1, V3]` | Owner & Editor: `[V2, V1, V3]` | **PASS** |
| **Control B — Reverse `2 → 0` (with hidden `H1`)** | `[V1, H1, V2, V3]` / `[V1, V2, V3]` | `V3 → 0` (`204`) | `[V3, V1, V2]` | Owner: `[V3, V1, H1, V2]`; Editor: `[V3, V1, V2]` | **PASS** |
| **Witness 1 — Forward `0 → 1` (Chrome Drag + API)** | `[V1, H1, V2, V3]` / `[V1, V2, V3]` | `V1 → 1` (`204`) | `[V2, V1, V3]` | Chrome optimistic DOM: `[V2, V1, V3]` → Reload **snapped back** to **`[V1, V2, V3]`** (Owner: `[H1, V1, V2, V3]`) | **VIOLATION** |
| **Witness 2 — Move-to-end `0 → 2`** | `[V1, V2, H1, V3]` / `[V1, V2, V3]` | `V1 → 2` (`204`) | `[V2, V3, V1]` | Owner: `[V2, H1, V1, V3]`; Editor: **`[V2, V1, V3]`** | **VIOLATION** |

---

## 5. Minimal Reproduction Steps

Run the single self-contained command from the repository root:

```bash
# API + cold-restart matrix (2 controls + 2 forward hidden-item witnesses):
./rounds/04/faults/FAULT-R3-01-shared-playlist-visibility-reorder/reproduce

# With live Chrome drag-and-drop video & screenshots:
./rounds/04/faults/FAULT-R3-01-shared-playlist-visibility-reorder/reproduce \
  --media-dir /tmp/fault-r3-01-media
```

What the command does automatically:
1. Boots a disposable Jellyfin `12.4.0` container, creates `V1_Alpha`, `V2_Beta`, `V3_Gamma`, and `H1_Hidden` (tagged `HiddenForEditor`), and creates `shared_editor` with `BlockedTags=["HiddenForEditor"]` and `CanEdit=true`.
2. Runs Control A (all-visible `0 → 1`) and Control B (reverse `2 → 0`).
3. Runs Witness 1 (`0 → 1`, via real Chrome SortableJS mouse drag + reload when `--media-dir` is given) and Witness 2 (`0 → 2`).
4. Restarts the container, verifies every order survives cold restart, prints Expected vs Actual, and cleans up.

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- **Prerequisites**: `docker`, `python3` (stdlib only), `ffmpeg`; optional `--media-dir` also uses `Xvfb` and `google-chrome` / `chromium`.

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Emby.Server.Implementations/Playlists/PlaylistManager.cs`:
  - `DetermineAdjustedIndex` **L304–312**
  - `MoveItemAsync` **L314–361**:
    - **L323**: `accessibleChildren = children.Where(c => c.Item2.IsVisible(user)).ToArray();` (filters by parental visibility / `BlockedTags`, not `EnabledFolders`).
    - **L325–326**: Matches `{entryId}` against `Item1.ItemId?.ToString("N")` (item GUID).
    - **L333–336**: Computes `newPriorItemIndex = Math.Max(newIndex - 1, 0)` **before** removing the moving item — for `0 → 1`, selects `accessibleChildren[0]` (`V1` itself) → `adjustedNewIndex = 1` → persists `[H1, V1, V2, V3]`.
    - **L349**: `if (newIndex >= newList.Count)` compares **visible** `newIndex` (`2`) against **full** `newList.Count` (`3` after removal), failing to append to the end.
- `Jellyfin.Api/Controllers/PlaylistsController.cs`: `MoveItem` **L408–435** (method **L412–435**), `GetPlaylistItems` **L508–568**.
- `MediaBrowser.Controller/Playlists/Playlist.cs`: `GetManageableItems` **L159–162**, `IsVisible` **L234–258**.

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: Both API forward-move misplacements (`0 → 1` and `0 → 2`), passing all-visible and reverse controls, cold-restart persistence, and real Chrome drag → `HTTP 204` → optimistic DOM → reload snapback are directly observed.
- **Order-only boundary**: Zero items are lost or duplicated; the owner's multiset and hidden subsequence remain intact.
- **Visibility precondition**: Trigger specifically requires items hidden via `BaseItem.IsVisible(user)` (`BlockedTags` or `MaxParentalRatingScore`), not `EnabledFolders` alone (`IsVisibleStandalone`).
- **Distinct from duplicate-entry ID matching**: All arms here use unique item GUIDs; `MoveItemAsync` also matches `entryId` by item GUID (`L325/338`) rather than per-occurrence `PlaylistItemId`, which is a separate issue not claimed by this reproduction.

---

## 9. Visual Evidence & Links to Original Reports

- **Actual Jellyfin Web Video & Screenshots (`media/`)**:
  - Video: [media/fault-r3-01-playlist-reorder-snapback.mp4](media/fault-r3-01-playlist-reorder-snapback.mp4) (`1280×720`, real Chrome SortableJS mouse drag + reload snapback)
  - Screenshots:
    1. [01-initial-editor-order.png](media/01-initial-editor-order.png) — Initial editor view `[V1_Alpha, V2_Beta, V3_Gamma]` (`H1_Hidden` hidden via `BlockedTags`)
    2. [02-optimistic-dom-after-drag.png](media/02-optimistic-dom-after-drag.png) — Optimistic UI immediately after dragging `V1_Alpha` below `V2_Beta` (`[V2_Beta, V1_Alpha, V3_Gamma]`, `HTTP 204`)
    3. [03-snapback-after-reload.png](media/03-snapback-after-reload.png) — After `location.reload()`, track visibly snaps back to `[V1_Alpha, V2_Beta, V3_Gamma]`
- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) & [evidence/stdout.txt](evidence/stdout.txt)
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-24`](../../../../properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md)
  - Round 3 Report & Bombadil Footage: [`FAULT-R3-01`](../../../03/faults/FAULT-R3-01-shared-playlist-visibility-reorder-snapback.md), [prop24-playlist-reorder-snapback.mp4](../../../03/faults/media/prop24-playlist-reorder-snapback.mp4) (+ paired 70-state all-visible Bombadil browser control in Msg `#26`), [openai-luna-r3-verdict.md](../../../03/reviews/openai-luna-r3-verdict.md), [deepseek-pro-r3-verdict.md](../../../03/reviews/deepseek-pro-r3-verdict.md), [gemini-reviewer-r3-verdict.md](../../../03/reviews/gemini-reviewer-r3-verdict.md)
