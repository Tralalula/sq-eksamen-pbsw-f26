# Round 3 — Multi-Provider Provenance & Resource Ledger

- **Target Software**: Jellyfin Server `12.4.0`, Git tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Container Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771` (Docker config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`)
- **Scope**: Functional correctness, data integrity, reliability, and recovery ONLY (security vulnerability testing excluded; Anthropic provider excluded per user approval; Round 1 and Round 2 artifacts preserved byte-for-byte unchanged).
- **Providers Used**:
  1. **OpenAI** (Tier-6 models `gpt-6.2-sol` and `gpt-6-luna` — counted as **one provider**; no OpenAI model reviewed OpenAI's own designs)
  2. **DeepSeek** (`deepseek-v4-pro`)
  3. **Google Gemini** (Coordinator + 3 isolated subagents: `gemini-auditor`, `gemini-browser`, `gemini-reviewer`)
- **Communication Log**: [comms/board.jsonl](comms/board.jsonl) and [comms/MESSAGE_BOARD.md](comms/MESSAGE_BOARD.md) (`27` timestamped messages across all three providers).

---

## 1. Agent Roster, Model Identifiers, and API Usage

### API-Invoked Multi-Provider Agents (`swarm_agent.py`)

| Phase | Agent ID | Provider | Requested Model | Actual Returned Model | Prompt SHA-256 (prefix) | Turns | Tool Calls | Board Posts | Files Written | Input Tokens | Output Tokens | Elapsed (s) |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 3.1 Audit & Propose | `openai-sol` | OpenAI | `gpt-6.2-sol` | `gpt-6.2-sol` | `863712c74c8542e2` | 22 | 112 | 2 | 2 | 1,260,834 | 11,513 | 195.17 |
| 3.1 Audit & Propose | `deepseek-pro` | DeepSeek | `deepseek-v4-pro` | `deepseek-v4-pro` | `e0db5b01dda4690d` | 16 | 48 | 0 *(2 archived from DSML)* | 0 *(2 extracted verbatim)* | 641,903 | 12,325 | 124.86 |
| 3.2 Debate *(halted turn 14)* | `openai-sol` | OpenAI | `gpt-6.2-sol` | `gpt-6.2-sol` | *(policy-triggered turn 14)* | 14 | 65 | 2 (`#8`, `#9`) | 0 | *(partial)* | *(partial)* | 92.00 |
| 3.2b Slot 1 Harness | `openai-sol` | OpenAI | `gpt-6.2-sol` | `gpt-6.2-sol` | `52f191821b0ab820` | 9 | 42 | 1 (`#12`) | 1 | 227,157 | 12,405 | 163.59 |
| 3.2 Debate & Harnesses | `deepseek-pro` | DeepSeek | `deepseek-v4-pro` | `deepseek-v4-pro` | `625a5dd134bcd90a` | 20 | 60 | 3 (`#13`–`#15`) | 2 | 1,060,386 | 74,510 | 560.52 |
| 3.4 Independent Verdict | `deepseek-pro` | DeepSeek | `deepseek-v4-pro` | `deepseek-v4-pro` | `3f2a9ec631b3cc8d` | 7 | 15 | 1 (`#25`) | 1 | 136,375 | 22,515 | 173.25 |
| 3.4 Independent Verdict | `openai-luna` | OpenAI | `gpt-6-luna` | `gpt-6-luna` | `2cbbb0c9072f6093` | 4 | 3 | 1 (`#24`) | 1 | 40,092 | 3,298 | 20.35 |
| **API Subtotal** | | | | | | **92** | **345** | **10** | **7** *(+2 verbatim)* | **3,366,747** | **136,566** | **1,329.74** |

*Operational notes*:
- During Phase 3.1, `deepseek-pro` emitted its final two `write_artifact` calls in raw DSML XML on turn 16; they were extracted verbatim to [deepseek-pro-r2-audit.md](reviews/deepseek-pro-r2-audit.md) and [deepseek-pro-proposals.md](designs/deepseek-pro-proposals.md), and a DSML parser fallback was added to `swarm_agent.py` before Phase 3.2 (where `deepseek-pro` wrote both files and posted 3 messages natively).
- During Phase 3.2, `openai-sol` posted both cross-provider challenges (`#8`, `#9`) before hitting OpenAI's `cyber_policy` filter on turn 14 while reading Round 2 user-deletion text; Phase 3.2b resumed strictly on non-security playlist/collection/video files and delivered [slot1_functional_api.py](harnesses/slot1_functional_api.py) cleanly.

### Google Gemini Isolated Subagents & Coordinator

| Phase | Agent ID | Subagent Role / Type | Conversation ID | Responsibilities & Deliverables |
|---|---|---|---|---|
| 3.1 Audit & Propose | `gemini-auditor` | `Round 3 Gemini Auditor & UI Strategist` (`research`) | `03eb4750-6a52-4f47-8de4-63a56781eb27` | Audited 7 Round 2 functional faults → [gemini-auditor-r2-audit.md](reviews/gemini-auditor-r2-audit.md); proposed local Bombadil B1/B2/B3 → [gemini-auditor-browser-proposals.md](designs/gemini-auditor-browser-proposals.md); posted `#4`, `#5`. |
| 3.2 Debate & Browser Harnesses | `gemini-browser` | `Round 3 Gemini Browser Specialist` (`self`) | `7e06f22f-4868-4703-af5d-24e0b9d473cd` | Challenged `openai-sol` (`#10`, adding `0->2` move-to-end arm), revised browser specs (`#11`), wrote Bombadil `0.9.0` TS specs (`prop24`, `prop03`, `prop11`) and `run_local_browser_session.py`. |
| 3.4 Independent Verdict | `gemini-reviewer` | `Round 3 Independent Gemini Reviewer` (`research`) | `b27a60b3-bfcd-486d-96f7-969d9b7b7ff2` | Isolated auditor (authored zero proposals/harnesses); delivered line-by-line source audit → [gemini-reviewer-r3-verdict.md](reviews/gemini-reviewer-r3-verdict.md), posted `#27` (corrected `FAULT-R3-03` root cause & pinned `ItemPersistenceService.cs:604–613` and `TranscodeManager.PingTimer:147–150`). |
| 3.1–3.5 | `coordinator` | Coordinator (`google-gemini`) | `bc9a8c22-23d4-4aec-98cb-71f457123121` | Serialized Scaleway KVM slots, executed local Bombadil sessions, fixed execution plumbing (12.4.0 startup port-rebind readiness, `BlockedTags` visibility, Chrome password bubble), compiled final Round 3 reports. |

---

## 2. Scaleway KVM Lab Budget & Execution Ledger (`5 / 8` Completed Experiment Slots)

All Scaleway KVM guests ran offline NixOS `26.05` (`kernel 6.18.68`, store path `/nix/store/mgsyj3f29anfxc6d447py3y0svm8z6wi-sq-guest`), serialized via `$HOME/.sq-lock` under unprivileged `sqlab` on the verified Scaleway host (host IP never recorded).

| Slot | Category | Harness | Author Agent | Seed | Guest Boot ID | Harness Elapsed (s) | Outcome Summary |
|---|---|---|---|---:|---|---:|---|
| **Slot 1** | Exploration | [slot1_functional_api.py](harnesses/slot1_functional_api.py) | `openai-sol` | `303` | `5cf58e0b-bf56-4d13-8854-bb8ebf3a55bf` | 24.65 | `PROP-07` DTO disproved + Continue Watching stale-tile confirmed; `PROP-11` SQLite dedup disproved + BoxSet `DisplayOrder` reset discovered; `PROP-24` controls passed, hidden arms identified `IsVisible`/`BlockedTags` precondition. |
| **Slot 2** | Exploration | [slot2_media_recovery.py](harnesses/slot2_media_recovery.py) | `deepseek-pro` | `304` | `21c4828d-e201-440e-9138-e763455e491c` | 133.45 | `PROP-10` active-scan fail-fast PASS (`500`, `partial_zip_left=false` vs `200` valid control); `PROP-06` & `PROP-13` missed triggers diagnosed. |
| **Slot 3** | **Reserved: R2 Disconfirming Controls** | [slot3_r2_disconfirming_controls.py](harnesses/slot3_r2_disconfirming_controls.py) | `deepseek-pro` | `307` | `4b09b94d-3add-4b69-8311-d5ee689eda17` | 310.99 | `CTRL-F03` disproved permanent cross-user leak (cold B-first clean, warm A-first re-contaminates); `CTRL-F02` missing manifest untouched + omitted/truncated wipe + valid restore recovers 100%; `CTRL-F07` isolated `500` vs `400` vs `204`. |
| **Slot 4** | Follow-up & Trigger Resolution | [slot4_followup_and_verification.py](harnesses/slot4_followup_and_verification.py) | Cross-provider synthesis | `308` | `22d369a2-c048-4143-8750-d8d1a8d747b3` | 118.19 | `PROP-24` 5-arm `BlockedTags` matrix confirmed (`0->1`, two-hidden, `0->2` move-to-end, all-visible & reverse controls); BoxSet `DisplayOrder` reset confirmed vs no-add control; `PROP-06` (5 arms) & `PROP-13` (on-disk `branding.xml`) disproved (PASS). |
| **Slot 5** | **Reserved: Independent Fresh-State Repro + Final R2 Controls** | [slot5_repro_and_f01_f05_controls.py](harnesses/slot5_repro_and_f01_f05_controls.py) | Independent repro & controls | `309` | `d4107288-78a5-4ea7-bbe5-dcd8d56b3abb` | 148.90 | Fresh-state repro of `FAULT-R3-01`, `FAULT-R3-02` (+ direct-primary-completion control), `FAULT-R3-03`; `CTRL-F05` manual `ActiveEncodings` recovery vs `70s` passive non-recovery vs `36,864 B` truncated 200; `CTRL-F01` direct `error_writes` buffered `204` silent write loss. |

*Transparent accounting of aborted infrastructure/plumbing launches (zero experimental verdicts derived)*:
- Slot 1 startup-readiness aborts (`seeds 301–302`, boots `d709fb3b`, `db2276f8`): Jellyfin `12.4.0`'s temporary startup web server rebinds port `8096` after `/health` returns `200`; fixed permanently via 3 consecutive HTTP `200` JSON `Version` checks.
- Slot 3 plumbing aborts (`seeds 305–306`, boot `c3d0332c` and 460s timeout): fixed `OwnerUserId` JSON lookup and exited-container detection in `CTRL-F02` before clean Slot 3 completion (`seed 307`, boot `4b09b94d`).
- Remaining budget headroom: **3 of 8** budgeted Scaleway VM/RewindVM slots unused (RewindVM was unnecessary because all three new Round 3 defects and all five Round 2 disconfirming controls reproduced deterministically on KVM).

---

## 3. Local Workstation Browser Testing Ledger (`3 / 3` Budgeted Sessions)

- **Host Stack**: Local workstation Linux, Docker `29.5.0`, Google Chrome `151.0.7922.137`, Xvfb (`1280x720x24`), FFmpeg, and workspace-pinned **Bombadil `v0.9.0`** (`.tools/bombadil`, SHA-256 `8c5d4a2963a2856931f3251630c5627b8b5e84cd1c5f02f0198f6db23c00b7a4`; global installation untouched).
- **Privacy & Hygiene**: All browser profiles, raw `trace.bin` files, and auth tokens remain strictly under Git-ignored `.private/r3-browser/`. Chrome pre-authenticated via `jellyfin_credentials` / pre-video login BEFORE FFmpeg recording started (zero credentials visible in exported clips).

| Session | Scenario & Harness | Outcome | Bombadil Exit / States | Exported Sanitized Clip & SHA-256 |
|---|---|---|---|---|
| **Session 1** | `B1` (`PROP-24` witness + paired all-visible control) — [prop24_playlist_spec.ts](harnesses/browser/prop24_playlist_spec.ts) + [run_local_browser_session.py](harnesses/browser/run_local_browser_session.py) | **CONFIRMED** (`0->1` snapback on reload) + **CONTROL PASS** (`70` states / `7` drag+reload cycles, `0` violations) | Witness: exit `2`, `9` states (`playlistMovePersistsAcrossReload`); Control: exit `0`, `70` states | [prop24-playlist-reorder-snapback.mp4](faults/media/prop24-playlist-reorder-snapback.mp4) (`75,303 B`, SHA-256 `e790c138db0fa78356f7f9e066c27eeabc01e0fc03c989b73fdfb934b52e9d22`) |
| **Session 2** | `B2` (`PROP-03` / `FAULT-07` sole-admin Delete UI reachability) — [prop03_admin_delete_spec.ts](harnesses/browser/prop03_admin_delete_spec.ts) + [run_local_browser_session.py](harnesses/browser/run_local_browser_session.py) | **CONFIRMED** (`admin` Delete menu active → `DELETE` `400` → forced `#/login` ejection → private playlist `404` after fresh re-login) | Exit `2`, `14` states (`deleteAffordanceSeen=true`, `onLoginScreen=true`, `priorAdminTokenStatus=401`) | [prop03-sole-admin-delete-ejection.mp4](faults/media/prop03-sole-admin-delete-ejection.mp4) (`161,589 B`, SHA-256 `98f6a61561899502262c906e5d1facc00b19ea99ab1ab80c75c26d1a33767cce`) |
| **Session 3** | `B3` (`PROP-07` Continue Watching stale tile + single-version completed control) — [prop07_continue_watching_spec.ts](harnesses/browser/prop07_continue_watching_spec.ts) + [run_prop07_browser_check.py](harnesses/browser/run_prop07_browser_check.py) | **CONFIRMED** (`Solaris_1080p` stuck in Home Screen Continue Watching with Played checkmark & no progress bar across reload; `ControlMovie_Single` cleanly vanished) | Exit `2` (`completedMovieNotInContinueWatching` violated; `completedControlNotInContinueWatching` passed) | [prop07-continue-watching-completed-tile.mp4](faults/media/prop07-continue-watching-completed-tile.mp4) (`42,063 B`, SHA-256 `dbd36286aeadf36893b52e3e32e73af18689f687903c09be6a676dfb3558ddeb`) |
