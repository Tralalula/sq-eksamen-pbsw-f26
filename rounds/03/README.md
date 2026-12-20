# Round 3 — Collaborative Multi-Provider Exploratory Testing

- **Target**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`, container `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`)
- **Scope**: Functional correctness, data integrity, reliability, and recovery ONLY (security vulnerability testing excluded; Anthropic excluded per user approval).
- **Providers**: **OpenAI** (Tier-6 `gpt-6.2-sol` and `gpt-6-luna`, counted as one provider), **DeepSeek** (`deepseek-v4-pro`), and **Google Gemini** (Coordinator + 3 isolated subagents: `gemini-auditor`, `gemini-browser`, `gemini-reviewer`). Every experiment was independently reviewed by at least one **different provider**.
- **Prior Rounds Integrity**: All 58 Round 1 and Round 2 artifacts (`campaign.md`, `property-catalog.md`, `discovery/`, `properties/`, `faults/`) remain **100% unchanged byte-for-byte**. No product code fixes were implemented.

---

## Executive Summary & Budget Accounting

| Metric | Budget | Used | Outcome |
|---|---:|---:|---|
| Scaleway KVM / RewindVM slots | `8` (≥3 reserved for repro/controls) | **`5`** (`2` reserved for Slots 3 & 5 repro/controls; `3` spare) | 5 clean boots (`5cf58e0b`, `21c4828d`, `4b09b94d`, `22d369a2`, `d4107288`) |
| Local Workstation Browser Sessions (Bombadil `0.9.0` + Chrome + Xvfb + FFmpeg) | `3` (≥1 reserved for control/footage) | **`3`** (`B1` witness + paired 70-state control, `B2`, `B3` `PROP-07`) | 3 visually verified, sanitized 1280×720 MP4 captures (`279 KB` total) |
| Shared Inter-Agent Board Messages | — | **`27`** | Full chronological debate in [MESSAGE_BOARD.md](comms/MESSAGE_BOARD.md) & [board.jsonl](comms/board.jsonl) |
| Newly Confirmed & Independently Reproduced Functional Defects | — | **`3`** (+ `1` Round 2 UI-reachability confirmation) | `FAULT-R3-01` (`PROP-24`), `FAULT-R3-02` (`PROP-07`), `FAULT-R3-03` (`BoxSet DisplayOrder`), plus `FAULT-R3-04` (`FAULT-07` Web UI reachability) |
| Convincingly Disproved Hypotheses / Narrowed Round 2 Overclaims | — | **`5` disproofs + `4` Round 2 narrowings** | Documented with exact controls & source lines in [rejected-hypotheses.md](rejected-hypotheses.md) |

---

## Experimentally Confirmed Functional Defects (`rounds/03/faults/`)

| ID | Property | Summary | Independent Reproductions | Sanitized Browser Footage |
|---|---|---|---|---|
| [FAULT-R3-01](faults/FAULT-R3-01-shared-playlist-visibility-reorder-snapback.md) | [PROP-24](../../properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md) | Shared playlist visibility-filtered forward reordering (`0->1` and `0->2` move-to-end) returns `HTTP 204` while misplacing item and snapping back in Web UI on reload (`PlaylistManager.cs:314–361`) | Browser Session 1 (+ 70-state all-visible control PASS), Scaleway Slot 4 (5 arms + cold restart), Scaleway Slot 5 (fresh repro) | [prop24-playlist-reorder-snapback.mp4](faults/media/prop24-playlist-reorder-snapback.mp4) |
| [FAULT-R3-02](faults/FAULT-R3-02-multiversion-continue-watching-stale-tile.md) | [PROP-07](../../properties/PROP-07-multi-version-resume-watched-state-dto-parity.md) | Completing a merged alternate version leaves primary movie stuck in Home Screen **Continue Watching** with a green Played checkmark and zero progress bar across reload and server restart (`TranslateQuery.cs:560–606`) | Scaleway Slot 1 (cold restart), Browser Session 3 (+ single-version control PASS), Scaleway Slot 5 (+ direct-primary-completion control PASS) | [prop07-continue-watching-completed-tile.mp4](faults/media/prop07-continue-watching-completed-tile.mp4) |
| [FAULT-R3-03](faults/FAULT-R3-03-boxset-displayorder-silent-reset.md) | [PROP-11](../../properties/PROP-11-boxset-collection-ordered-set-persistence.md) *(emergent)* | Adding items to a BoxSet (`POST /Collections/{id}/Items`) silently overwrites custom `DisplayOrder` (`SortName`, `Default`) back to `PremiereDate` (`BoxSet.cs:27` + `MetadataService.cs:793–917, 1472–1484`) | Scaleway Slot 1, Scaleway Slot 4 (+ no-add control PASS), Scaleway Slot 5 (+ fresh no-add control PASS) | N/A (API + SQLite metadata persistence) |
| [FAULT-R3-04](faults/FAULT-R3-04-sole-admin-delete-webui-reachability-ejection.md) | [PROP-03](../../properties/PROP-03-atomic-rejection-delete-user.md) *(R2 `FAULT-07` expansion)* | Shipped Web UI (`#/dashboard/users`) exposes active **Delete** on sole admin card, triggering rejected `400`, forced `#/login` ejection, and durable private playlist deletion; Slot 3 isolates `userCount==1` (`500`) vs `adminCount==1,userCount==2` (`400`) vs `adminCount==2` (`204`) | Local Browser Session 2 + Scaleway Slot 3 (`CTRL-F07-1/2/3`) | [prop03-sole-admin-delete-ejection.mp4](faults/media/prop03-sole-admin-delete-ejection.mp4) |

---

## Key Cross-Provider Collaboration Chains (How Debate Changed Experiments & Conclusions)

| Topic | Proposer | Challenger(s) | How the Experiment Changed | Impact on Conclusion |
|---|---|---|---|---|
| **`PROP-24` Playlist Reordering** | `openai-sol` (`#3`) & `gemini-auditor` (`#5`) | `openai-sol` (`#9`), `gemini-browser` (`#10`), `deepseek-pro` (`#13`, `#14`) | `gemini-browser` added `[V1,V2,H1,V3]` `0->2` move-to-end arm; `deepseek-pro` flagged GUID vs `PlaylistItemId` no-op trap; Slot 1/B1 pilot discovered `BaseItem.IsVisible` uses `BlockedTags` rather than `EnabledFolders`. | Confirmed **both** `PlaylistManager.cs` bugs (`0->1` snapback + `0->2` wrong index) in API, SQLite, and real Chrome MP4 footage, with passing all-visible and reverse controls. |
| **`PROP-07` Multi-Version Resume** | `openai-sol` (`#3`) | `deepseek-pro` (`#13`), `gemini-browser` (`#10`) | `openai-sol` explicitly separated DTO `ApplyTo` from `Items/Resume` SQL; Slot 1 confirmed the split; `gemini-browser` built Browser Session 3 (`#20`) and Slot 5 added direct-primary-completion control (`#23`). | **Disproved** the original single-vs-batch DTO hypothesis **and** confirmed a brand-new user-visible Continue Watching bug ([FAULT-R3-02](faults/FAULT-R3-02-multiversion-continue-watching-stale-tile.md)). |
| **`PROP-11` BoxSet & `DisplayOrder` Reset** | `openai-sol` (`#3`) & `gemini-auditor` (`#5`) | `openai-sol` (`#9`), `deepseek-pro` (`#25`), `gemini-reviewer` (`#27`) | `openai-sol` added `DisplayOrder=Default` verification to Slot 1 → unexpectedly caught `Default -> PremiereDate` reset! In Phase 3.4, `deepseek-pro` and `gemini-reviewer` **refuted** the coordinator's initial `BaseXmlSaver` hypothesis and pinned the true `BoxSet()` + `MetadataService.RefreshWithProviders` bug AND `ItemPersistenceService.cs:604–613` SQLite dedup barrier. | **Disproved** SQLite duplicate-row persistence while confirming a brand-new `DisplayOrder` clobber defect ([FAULT-R3-03](faults/FAULT-R3-03-boxset-displayorder-silent-reset.md)) with an accurate source-verified root cause. |
| **`PROP-06` Trickplay Pruning** | `deepseek-pro` (`#7`) | `openai-sol` (`#8`) | `openai-sol` warned to check prune log lines separately from post-prune 320px re-extraction; Slot 2 diagnosed disabled default `EnableTrickplayImageExtraction`; Slot 4 enabled extraction and confirmed 5 arms. | **Disproved** the suspected mid-migration pruning regression (dual-location guard holds). |
| **Round 2 Overclaims (`F01`, `F02`, `F03`, `F05`)** | `openai-sol` (`#2`), `gemini-auditor` (`#4`), `deepseek-pro` (`#6`) | Joint disconfirming controls implemented in Slots 3 & 5 (`#15`, `#21`, `#23`) | Built cold-restart B-first vs A-first (`CTRL-F03`), missing-manifest + valid-restore recovery (`CTRL-F02`), `DELETE /Videos/ActiveEncodings` + `70s` timer + `36 KiB` truncation (`CTRL-F05`), and isolated direct `dm-flakey error_writes` without prior `POST /Users/New` (`CTRL-F01`). | Overturned 4 overstated Round 2 claims (permanent F03 leak, irreversible F02 wipe, indefinite F05 poisoning under cleanup, and Vector B EROFS confound in F01); see [rejected-hypotheses.md](rejected-hypotheses.md). |

---

## Navigation Index

- **Inter-Agent Communications**: [comms/MESSAGE_BOARD.md](comms/MESSAGE_BOARD.md) · [comms/board.jsonl](comms/board.jsonl)
- **Rejected Hypotheses & Narrowed Round 2 Claims**: [rejected-hypotheses.md](rejected-hypotheses.md)
- **Provenance & Resource Ledger**: [PROVENANCE.md](PROVENANCE.md)
- **Phase 3.1 Independent Audits & Proposals**:
  - OpenAI (`gpt-6.2-sol`): [openai-sol-r2-audit.md](reviews/openai-sol-r2-audit.md) · [openai-sol-proposals.md](designs/openai-sol-proposals.md)
  - DeepSeek (`deepseek-v4-pro`): [deepseek-pro-r2-audit.md](reviews/deepseek-pro-r2-audit.md) · [deepseek-pro-proposals.md](designs/deepseek-pro-proposals.md)
  - Google Gemini (`gemini-auditor`): [gemini-auditor-r2-audit.md](reviews/gemini-auditor-r2-audit.md) · [gemini-auditor-browser-proposals.md](designs/gemini-auditor-browser-proposals.md)
- **Phase 3.4 Independent Cross-Provider Verdicts**:
  - OpenAI (`gpt-6-luna`, reviewing DeepSeek & Gemini only): [openai-luna-r3-verdict.md](reviews/openai-luna-r3-verdict.md)
  - DeepSeek (`deepseek-v4-pro`, reviewing OpenAI & Gemini): [deepseek-pro-r3-verdict.md](reviews/deepseek-pro-r3-verdict.md)
  - Google Gemini (`gemini-reviewer`, isolated): [gemini-reviewer-r3-verdict.md](reviews/gemini-reviewer-r3-verdict.md)
- **Executable Harnesses**:
  - Scaleway KVM: [slot1_functional_api.py](harnesses/slot1_functional_api.py) · [slot2_media_recovery.py](harnesses/slot2_media_recovery.py) · [slot3_r2_disconfirming_controls.py](harnesses/slot3_r2_disconfirming_controls.py) · [slot4_followup_and_verification.py](harnesses/slot4_followup_and_verification.py) · [slot5_repro_and_f01_f05_controls.py](harnesses/slot5_repro_and_f01_f05_controls.py)
  - Local Browser (Bombadil `0.9.0`): [run_local_browser_session.py](harnesses/browser/run_local_browser_session.py) · [run_prop07_browser_check.py](harnesses/browser/run_prop07_browser_check.py) · [prop24_playlist_spec.ts](harnesses/browser/prop24_playlist_spec.ts) · [prop03_admin_delete_spec.ts](harnesses/browser/prop03_admin_delete_spec.ts) · [prop07_continue_watching_spec.ts](harnesses/browser/prop07_continue_watching_spec.ts) · [prop11_boxset_spec.ts](harnesses/browser/prop11_boxset_spec.ts)
