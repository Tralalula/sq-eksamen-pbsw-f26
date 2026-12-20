# FAULT-R3-02: Completed Alternate Version Leaves Multi-Version Movie Stuck in "Continue Watching" With a Played Checkmark Across Reload and Server Restart

- **Round / Status**: Round 3 — **Confirmed & Independently Reproduced** (Scaleway KVM Slots 1 & 5 + Local Browser Session 3)
- **Property Reference**: [PROP-07](../../../properties/PROP-07-multi-version-resume-watched-state-dto-parity.md) *(Note: original single-vs-batch DTO omission hypothesis was **DISPROVED**; see [rejected-hypotheses.md](../rejected-hypotheses.md))*
- **Target**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`)
- **Defect Class**: Functional correctness / cross-surface state inconsistency (SQL Resume query vs DTO playback aggregation)
- **Actual Browser Footage (Sanitized 1280×720 MP4)**: [prop07-continue-watching-completed-tile.mp4](media/prop07-continue-watching-completed-tile.mp4)

---

## Collaboration Chain

1. **Proposal & Hypothesis Separation (`openai-sol`, `gpt-6.2-sol`)**: In Msg `#3` ([openai-sol-proposals.md](../designs/openai-sol-proposals.md)), `openai-sol` explicitly proposed `PROP-07` as a **live disproof candidate** for the single-vs-batch DTO mismatch hypothesis, while predicting that `GET /Users/{uid}/Items/Resume` (Continue Watching SQL at `BaseItemRepository.TranslateQuery.cs:554–604`) might diverge independently and wiring a separate `continue_watching_sql_check` into [slot1_functional_api.py](../harnesses/slot1_functional_api.py).
2. **Discovery in Slot 1 (`coordinator`)**: Scaleway KVM Slot 1 (boot `5cf58e0b`, Msg `#16`) simultaneously **disproved** the single-vs-batch DTO mismatch (both paths returned `Played=true, PlaybackPositionTicks=0` before and after cold restart) and **confirmed** that `GET /Users/{uid}/Items/Resume` continued returning primary `P` before and after cold restart.
3. **Browser Extension (`gemini-browser`, Google Gemini)**: Building directly on Msg `#16`, `gemini-browser` wrote [prop07_continue_watching_spec.ts](../harnesses/browser/prop07_continue_watching_spec.ts) and [run_prop07_browser_check.py](../harnesses/browser/run_prop07_browser_check.py) (Local Browser Session 3, Msg `#20`), pairing merged `Solaris_4K` + `Solaris_1080p` with a single-version completed control `ControlMovie_Single` on Jellyfin's real Home Screen (`#/home`).
4. **Independent Fresh-State Reproduction + Direct-Primary Control (Slot 5)**: Scaleway KVM Slot 5 (boot `d4107288`, Msg `#23`) reproduced the stale `/Items/Resume` entry across cold restart and added a decisive **direct-primary-completion control** proving that marking primary `P` itself watched clears `/Items/Resume` to `[]`, isolating the defect 100% to alternate-version completion.
5. **Independent Cross-Provider Verdicts**: Upheld by all three providers — `openai-luna` ([openai-luna-r3-verdict.md](../reviews/openai-luna-r3-verdict.md)), `deepseek-pro` ([deepseek-pro-r3-verdict.md](../reviews/deepseek-pro-r3-verdict.md)), and `gemini-reviewer` ([gemini-reviewer-r3-verdict.md](../reviews/gemini-reviewer-r3-verdict.md)).

---

## Root Cause (Source Verified)

- **DTO aggregation path (works consistently)**: `Emby.Server.Implementations/Library/UserDataManager.cs:339–349` (`GetResumeUserDataBatch`) queries across **both in-progress and completed** versions (`data => data.PlaybackPositionTicks > 0 || data.Played`), and `MediaBrowser.Controller/Library/VersionResumeData.cs:23–38` (`ApplyTo`) overwrites the primary DTO to `Played = true`, `PlaybackPositionTicks = 0`, `PlayedPercentage = null` whenever an alternate has a newer `LastPlayedDate = t2 > t1`.
- **Continue Watching SQL path (buggy sibling elimination)**: `Jellyfin.Server.Implementations/Item/BaseItemRepository.TranslateQuery.cs:554–608` defines:
  ```csharp
  var inProgress = context.UserData
      .Where(ud => ud.UserId == userId && ud.PlaybackPositionTicks > 0);
  ```
  and restricts version-group sibling elimination (`lines 597–606`) to `inProgressIds.Contains(s.Id)`, relying on the false assumption documented in lines `591–592`:
  > *"Only in-progress siblings can eliminate a candidate: a version without progress has a NULL max LastPlayedDate, which is never greater and never ties."*

  A completed alternate (`Played = true`, `PlaybackPositionTicks = 0`) has a **non-null** `LastPlayedDate = t2 > t1`, yet is excluded from `inProgressIds` and therefore never eliminates the older partial primary `P`.
- **User-visible contradiction**: Jellyfin's Home Screen fetches `/UserItems/Resume`, receives primary `P`, renders it under **Continue Watching**, and then renders its aggregated DTO badge (`Played = true`, `PlaybackPositionTicks = 0`) as a **Played checkmark with no progress bar**.

---

## Experimental Evidence & Controls

| Run / Environment | Fixture & Controls | Primary DTO After Alt Completion | `/Users/{uid}/Items/Resume` Before Completion | `/Users/{uid}/Items/Resume` After Alt Completion | After Cold Restart / Page Reload | Control Outcome |
|---|---|---|---|---|---|---|
| Scaleway Slot 1 (`5cf58e0b`) | Merged `(P, Q)`; P partial `t1`, Q `Played=true, 0 ticks` at `t2 > t1` | Single & Batch: `Played=true, Ticks=0, PlayedPercentage omitted` | `[P]` | **`[P]`** | **`[P]`** (after `docker restart`) | Arm A (only-P partial) & Arm C (newer partial Q2 does not copy ticks onto P2) **PASSED** |
| Local Browser Session 3 (Chrome + Bombadil `0.9.0`) | Merged `Solaris_4K` + `Solaris_1080p` (primary `Solaris_1080p`) + single-version control `ControlMovie_Single` | `Played=true, Ticks=0` | `[ControlMovie_Single, Solaris_1080p]` | **`[Solaris_1080p]`** | **`[Solaris_1080p]`** in Home Screen **Continue Watching** with `hasPlayedCheckmark=true`, `hasProgressBar=false` (`bombadilExitCode=2`) | `ControlMovie_Single` cleanly vanished (`controlClearedFromResumeApi=true`, `controlInContinueWatching=false`) |
| Scaleway Slot 5 (`d4107288`) | Merged `(P_4K, Q_1080p)` + `CtrlSingle` + **direct primary completion control** (`t3 > t2`) | `Played=true, Ticks=0` | `[CtrlSingle, P_4K]` | **`[P_4K]`** | **`[P_4K]`** (after cold restart) | `CtrlSingle` cleared; marking `P_4K` directly watched at `t3` cleared `/Items/Resume` to **`[]`** |

- **Browser Footage**: [prop07-continue-watching-completed-tile.mp4](media/prop07-continue-watching-completed-tile.mp4) shows `Solaris_1080p` rendered in Jellyfin's Home Screen **Continue Watching** section with a Played checkmark badge and zero progress bar both before and after full `location.reload()`, while `ControlMovie_Single` is absent.

---

## Scope Boundaries

- **Recoverable by direct primary action**: Marking the primary version `P` itself as watched (`PlaybackPositionTicks = 0`) clears `/Items/Resume` (proven by Slot 5's direct-primary-completion control). The tile persists across page reloads and cold server restarts specifically while `P`'s own `UserData` row retains `PlaybackPositionTicks > 0`.
- **Direction tested**: Empirically confirmed for primary-partial (`t1`) + alternate-completed (`t2 > t1`); source symmetry at `TranslateQuery.cs:596–606` indicates the same `inProgressIds` exclusion applies if an alternate is partial and the primary is completed, though only primary-partial + alternate-completed was executed.
- **DTO parity disproved**: This finding is strictly a SQL Resume membership vs DTO aggregation inconsistency; single-item and batch DTO paths agree with each other (see [rejected-hypotheses.md](../rejected-hypotheses.md)).

---

## Reproduction Instructions

1. **Local Browser Reproduction (Disposable Docker + Chrome + Bombadil `0.9.0`)**:
   ```bash
   python3 rounds/03/harnesses/browser/run_prop07_browser_check.py \
     --port 18096 --display :99 --time-limit 25s \
     --out-dir .private/r3-browser/repro-prop07 --record-video
   ```
2. **API + Cold-Restart Reproduction**: Run [slot1_functional_api.py](../harnesses/slot1_functional_api.py) (`EXP-P07`) or [slot5_repro_and_f01_f05_controls.py](../harnesses/slot5_repro_and_f01_f05_controls.py) (`REPRO-R3-02-PROP07-RESUME`).
