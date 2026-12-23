# `FAULT-R3-02` — Completing an Alternate Version Leaves a Multi-Version Movie Stuck in "Continue Watching" With a Played Checkmark Across Reload & Server Restart

- **Consolidated Package ID**: `FAULT-R3-02`
- **Original Report**: Round 3 [`FAULT-R3-02`](../../../03/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile.md) (upheld independently by `openai-luna`, `deepseek-pro`, and `gemini-reviewer`)
- **Linked Property**: [`PROP-07`](../../../../properties/PROP-07-multi-version-resume-watched-state-dto-parity.md) (`rev 2`) *(Note: original single-vs-batch DTO omission hypothesis was **disproved** and is re-verified as passing inside this package)*
- **Category**: Functional correctness / Cross-surface state inconsistency (Continue Watching SQL vs DTO aggregation)
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** — All 3 passing controls (single-version movie clears, direct primary completion clears, single-vs-batch DTO parity holds), stale `/Items/Resume` persistence across cold restart, and real Chrome Home Screen video/screenshots reproduced cleanly from fresh state.

---

## 1. What Is Wrong (Plain Language)

Suppose a user has a merged multi-version movie (e.g., `Solaris_UHD` and `Solaris_HD`, merged via **Group Versions** / `POST /Videos/MergeVersions`). If the user starts watching the primary version (`Solaris_UHD`, leaving a partial resume position at time `t1`) and later finishes watching the alternate version (`Solaris_HD`, `Played=true, PlaybackPositionTicks=0` at `t2 > t1`):

- Jellyfin's **DTO aggregation** (`UserDataManager.GetResumeUserDataBatch` + `VersionResumeData.ApplyTo`) correctly aggregates across both versions and marks `Solaris_UHD` as **`Played = true`, `PlaybackPositionTicks = 0`**.
- However, Jellyfin's **Continue Watching SQL query** (`GET /Users/{uid}/Items/Resume`, `BaseItemRepository.TranslateQuery.cs:554–615`) excludes completed siblings (`PlaybackPositionTicks == 0`) from its version-group elimination subquery (`inProgressIds`).

Consequently, `Solaris_UHD` remains **stuck in Home Screen "Continue Watching"** across browser reloads and full cold server restarts — displaying a **Played checkmark badge with zero progress bar** right inside Continue Watching, while a single-version completed movie (`ControlMovie_Single`) disappears cleanly.

---

## 2. Why a User or Developer Might Care

Multi-version libraries (4K + 1080p, theatrical + director's cut) are a first-class Jellyfin feature specifically built so users watching 4K on a living-room TV and finishing 1080p on a phone/tablet share unified resume state. Seeing a movie you just finished stuck in **Continue Watching** with a "Played" checkmark and no progress bar is a glaring UI contradiction that persists across restarts until the user manually marks the primary version watched again.

---

## 3. Proposed Property & Justification

- **Property (`PROP-07`, rev 2)**: *Multi-Version Media Aggregate Resume & Watched-State Consistency*
- **Rule**: When a merged multi-version movie's newer alternate version is completed (`Played=true, PlaybackPositionTicks=0` at `t2 > t1`) and its aggregated DTO reports `Played=true, PlaybackPositionTicks=0`, the movie must not remain in `GET /Users/{uid}/Items/Resume` (Continue Watching) as a contradictory "Played" tile.
- **Justification**: `UserDataManager.GetResumeUserDataBatch` (`:339–349`) explicitly considers completed versions (`PlaybackPositionTicks > 0 || data.Played`), whereas `BaseItemRepository.TranslateQuery.cs:591–592` relies on a demonstrably false comment (*"a version without progress has a NULL max LastPlayedDate"* — completed versions have a non-null `LastPlayedDate`).

---

## 4. Expected vs. Observed Behaviour

| Arm / Surface | Expected Behaviour | Observed Behaviour (Jellyfin `12.4.0`, Verified Fresh) |
|---|---|---|
| **Control A — Single-version movie (`ControlMovie_Single`)** | Marked completed at `t2` → disappears from `/Items/Resume` and Home Continue Watching. | **PASS**: Disappeared cleanly from `/Items/Resume` and Home UI. |
| **Control B — Single vs Batch DTO parity (original `PROP-07` hypothesis)** | Single `GET /UserItems/{P}/UserData` and batch `GET /Users/{uid}/Items` agree. | **PASS (Disproves DTO-omission hypothesis)**: Both returned `Played=True, PlaybackPositionTicks=0`. |
| **Control C — Direct primary completion (`t3 > t2`)** | Marking primary `Solaris_UHD` itself watched clears `/Items/Resume`. | **PASS**: `/Items/Resume` cleared immediately to `[]` (isolating bug 100% to alternate-version completion). |
| **Violation — Merged alternate completion (`Solaris_HD` completed at `t2 > t1`)** | `Solaris_UHD` clears from `/Items/Resume` and Home Continue Watching. | **VIOLATION**: `Solaris_UHD` remained in `/Items/Resume=['Solaris_UHD']` immediately AND after cold restart (`['Solaris_UHD']`), and remained in Chrome Home Screen **Continue Watching** across two full reloads with **`hasPlayedCheckmark=True`** and **`hasProgressBar=False`**. |

---

## 5. Minimal Reproduction Steps

Run the single self-contained command from the repository root:

```bash
# Full API + cold-restart + 3 controls:
./rounds/04/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/reproduce

# With live Chrome Home Screen video & screenshots:
./rounds/04/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/reproduce \
  --media-dir /tmp/fault-r3-02-media
```

What the command does automatically:
1. Boots a disposable Jellyfin `12.4.0` container with `Solaris_UHD`, `Solaris_HD`, and `ControlMovie_Single`, merges the two Solaris versions via `POST /Videos/MergeVersions`, and sets partial progress on `ControlMovie_Single` and primary `Solaris_UHD` (`t1`).
2. Marks `ControlMovie_Single` and alternate `Solaris_HD` completed (`Played=true, PlaybackPositionTicks=0`, `t2 > t1`), capturing Chrome Home Screen before, after completion, and after a second reload (when `--media-dir` is given).
3. Verifies single-vs-batch DTO parity (`Played=True, Ticks=0`), restarts the container to verify `/Items/Resume` persistence across cold restart, runs the direct-primary-completion control (`[]`), prints Expected vs Actual, and cleans up.

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- **Prerequisites**: `docker`, `python3` (stdlib only), `ffmpeg`; optional `--media-dir` also uses `Xvfb` and `google-chrome` / `chromium`.

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Jellyfin.Server.Implementations/Item/BaseItemRepository.TranslateQuery.cs`:
  - `IsResumable` filter **L554–615**:
    - **L560–561**: `var inProgress = context.UserData.Where(ud => ud.UserId == userId && ud.PlaybackPositionTicks > 0);`
    - **L585**: `var inProgressIds = inProgress.Select(ud => ud.ItemId);`
    - **L590–594**: Comment incorrectly claiming *"Only in-progress siblings can eliminate a candidate: a version without progress has a NULL max LastPlayedDate, which is never greater and never ties."*
    - **L595–606**: Restricts sibling elimination to `inProgressIds.Contains(s.Id)` (**L599**), excluding completed alternates (`Played=true, PlaybackPositionTicks=0`) that have a non-null `LastPlayedDate = t2 > t1`.
- `Emby.Server.Implementations/Library/UserDataManager.cs`:
  - `GetResumeUserDataBatch` **L269–356** (**L339–349** selects `data.PlaybackPositionTicks > 0 || data.Played`), `GetUserDataDto` **L406–425** (**L422** calls `ApplyTo`).
- `MediaBrowser.Controller/Library/VersionResumeData.cs`: `ApplyTo` **L23–39** (**L33–38** sets `PlaybackPositionTicks = 0`, `PlayedPercentage = null`).
- `Emby.Server.Implementations/Dto/DtoService.cs`: `GetBaseItemDtos` **L171–180**, `AttachUserSpecificInfo` **L671–688**.

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: `ControlMovie_Single` clears, direct primary completion clears, single and batch DTOs both report `Played=True, Ticks=0`, yet `Solaris_UHD` remains in `/Items/Resume` and Home Continue Watching across reloads and cold restart with a Played checkmark and zero progress bar.
- **Recoverability boundary**: The stale tile is **not** permanent — manually marking the primary version watched clears `/Items/Resume` immediately (Control C).
- **Fix-policy note**: The contradictory state (Continue Watching listing a tile whose DTO badge says Played with 0 ticks) is an unambiguous inconsistency; whether the fix should include completed siblings in `TranslateQuery.cs:595–606` (aligning SQL with `UserDataManager.cs:339–349`) or alter DTO aggregation is a developer design decision.
- **Reverse direction symmetry**: Source at `TranslateQuery.cs:595–606` is symmetric if an alternate is partial (`t1`) and the primary is completed (`t2 > t1`), though only primary-partial + alternate-completed was empirically executed.

---

## 9. Visual Evidence & Links to Original Reports

- **Actual Jellyfin Web Video & Screenshots (`media/`)**:
  - Video: [media/fault-r3-02-continue-watching-completed-tile.mp4](media/fault-r3-02-continue-watching-completed-tile.mp4) (`1280×720`, real Chrome Home Screen before completion, after completion, and after second reload)
  - Screenshots:
    1. [01-continue-watching-both-in-progress.png](media/01-continue-watching-both-in-progress.png) — Both `ControlMovie_Single` and `Solaris_UHD` in Continue Watching with blue progress bars
    2. [02-stale-played-checkmark-in-continue-watching.png](media/02-stale-played-checkmark-in-continue-watching.png) — `ControlMovie_Single` cleared; `Solaris_UHD` stuck in Continue Watching with a Played checkmark and zero progress bar
    3. [03-persists-after-reload.png](media/03-persists-after-reload.png) — Identical stale Played tile persists after full browser reload
- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) & [evidence/stdout.txt](evidence/stdout.txt)
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-07`](../../../../properties/PROP-07-multi-version-resume-watched-state-dto-parity.md)
  - Round 3 Report & Bombadil Footage: [`FAULT-R3-02`](../../../03/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile.md), [prop07-continue-watching-completed-tile.mp4](../../../03/faults/media/prop07-continue-watching-completed-tile.mp4), [rejected-hypotheses.md](../../../03/rejected-hypotheses.md#1-prop-07--single-vs-batch-multi-version-resume-dto-omission--disproved)
