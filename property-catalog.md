# Jellyfin 12.4.0 — Consolidated Property Catalogue

- **Campaign ID**: `jf12.4-r1-2026-12-20` (see [campaign.md](campaign.md))
- **Target**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Stage**: Round 1 Complete — Proposed, Peer-Critiqued (`rev 2`), Unexecuted (`results: []`, `review: pending`)
- **Sealed Submissions & Provenance**: [discovery/PROVENANCE.md](discovery/PROVENANCE.md) & [discovery/SHA256SUMS](discovery/SHA256SUMS)
- **Methodology**: [Property Catalogue Skill](.agents/skills/property-catalogue/SKILL.md) & [PROTOCOL.md](PROTOCOL.md)

---

## 1. Discovery Funnel & Provenance Summary

| Phase | Artifact / Activity | Volume |
|---|---|---:|
| **Round 1a — Independent Discovery** | 6 isolated researchers across 4 model families (Anthropic `claude-opus-5-5`, OpenAI `gpt-5.5-2026-04-23`, OpenAI `gpt-5.4-2026-03-05`, DeepSeek `deepseek-v4-pro`, and 2 isolated Google Gemini `research` subagents), each jailed to an identical frozen Jellyfin 12.4.0 packet | **42** sealed proposals |
| **Round 1b — Cross-Model Peer Critique** | 3 cross-provider critics (`gpt-5.5`, `deepseek-v4-pro`, `gpt-5.4`, zero self-critique) executing 129 direct source-verification tool calls against `target/` | **42 / 42** audited |
| **Consolidation & Deduplication** | Merged independently converged duplicates, split over-bundled rules into single-oracle invariants, narrowed overbroad expectations, and strengthened weak oracles | **32** active properties (`PROP-01`–`PROP-32`) |
| **Deferred / Subsumed Ledger** | Raw proposals deferred, superseded, or folded into stronger consolidated properties (preserved with explicit reasons in Section 6) | **6** deferred + **4** merged/split |
| **Round 2 Primary Shortlist** | Top-ranked candidates selected per [PROTOCOL.md](PROTOCOL.md) cap (max 6) using the 0–6 rubric (`impact + strength + feasibility`) and stable-ID tie-break | **6** (`PROP-01`–`PROP-06`) |

### Independent Convergence vs. Critique-Driven Refinement

Per [PROTOCOL.md](PROTOCOL.md), we distinguish ideas that emerged **independently** across isolated researchers from refinements that emerged through **Round 1b cross-model discussion**:

| Consolidated ID | Independent Convergence / Origin | Key Refinements Introduced in Round 1b Critique (`rev 1 -> rev 2`) |
|---|---|---|
| `PROP-01` | **Converged independently**: `RESEARCHER-01-P04` (Anthropic Opus 5.5) & `RESEARCHER-04-P02` (Gemini #1) | Merged into one sharp session-isolation rule; removed overly strict `PositionTicks` equality; separated `TranscodingInfo` device-scoping sub-check (`critic-openai-a`). |
| `PROP-02` | **Converged independently**: `RESEARCHER-04-P04` (Gemini #1) & `RESEARCHER-06-P06` (Gemini #2) | Separated deterministic queue-loss from trigger-validation atomicity; required attributing follow-up run `k+1` strictly to the lost queued request without incidental re-triggers (`critic-openai-a`, `critic-openai-b`). |
| `PROP-03` | `RESEARCHER-06-P05` (Part 1, Gemini #2) | Split deterministic pre-validation side-effect bug (`UserController.DeleteUser`) out from concurrent admin-survival race so it stands alone with 2/2/2 feasibility (`critic-openai-b`). |
| `PROP-04` | `RESEARCHER-04-P05` (Part 2, Gemini #1) | Split unambiguous non-admin in-place `TranscodingInfo` mutation bug from HTTP/WebSocket scheduled-tasks parity (`PROP-29`); noted WebSocket bypasses `GetSessions` (`critic-openai-a`). |
| `PROP-05` | `RESEARCHER-02-P01` (OpenAI GPT-5.5) | Added metadata-reversion check (catches implementations that delete retired rows instead of updating them) and documented `SaveUserData` caching last key `GetUserDataKeys()[^1]` (`critic-deepseek`). |
| `PROP-06` | `RESEARCHER-03-P06` (DeepSeek V4 Pro) | Tightened oracle from directory existence to `*.jpg` tile presence and corrected source line citations (`critic-openai-b`). |
| `PROP-08` | `RESEARCHER-03-P01` (DeepSeek V4 Pro) | Excluded `#EXT-X-MAP` init URI (`actualSegmentLengthTicks=0`) from segment sum; added `#EXTINF` duration alignment check (`critic-openai-b`). |
| `PROP-09` | `RESEARCHER-05-P02` (OpenAI GPT-5.4) | Strengthened containment oracle to require symlink-target canonicalization (`ResolveLinkTarget`), exposing a string-prefix blind spot in both code and original oracle (`critic-deepseek`). |
| `PROP-14` | `RESEARCHER-05-P05` (OpenAI GPT-5.4) | Added mandatory `bounded_progress` deadline because `catch { continue; }` can spin infinitely on a perpetually throwing `MoveNextAsync` enumerator (`critic-deepseek`). |
| `PROP-21` | **Converged across distinct paths**: `RESEARCHER-01-P05` (Anthropic Opus 5.5 — lockout) & `RESEARCHER-06-P05` (Part 2, Gemini #2 — concurrent delete/demote) | Unified under administrator-survival invariant with separate sequential lockout-counter sub-check (`critic-openai-a`, `critic-openai-b`). |
| `PROP-25` | Merged `RESEARCHER-03-P02` + `RESEARCHER-03-P07` + `RESEARCHER-03-P04` (DeepSeek V4 Pro) | Narrowed `ComputeSegments` domain to strictly increasing unique keyframes; corrected exact clamp condition; made fMP4 `-1` init filename check platform-aware (`critic-openai-b`). |

---

## 2. Priority Ranking & Round-2 Operator Skill Map

Scoring rubric (0–2 each, total 0–6; tie-break by stable ascending ID `PROP-01`..`PROP-32`):
- **Impact (`I`)**: `2` = security/isolation breach, data loss/corruption, unrecoverable hang/leak, or major contract failure; `1` = noticeable UX/feature defect; `0` = minor.
- **Strength (`S`)**: `2` = documented contract, explicit code invariant/test, or indisputable domain law; `1` = strongly inferred from implementation/callers; `0` = speculative.
- **Feasibility (`F`)**: `2` = clean black-box or deterministic stateful oracle with crisp trigger; `1` = requires controlled concurrency, fault injection, or schedule harness; `0` = intrusive/ambiguous.

### Tier 1 — Primary Round-2 Execution Shortlist (Top 6 per Protocol Cap)

| ID | Rev | Title | Domain | Provenance | I | S | F | Total | Planned Skill(s) |
|---|---:|---|---|---|---:|---:|---:|---:|---|
| `PROP-01` | 2 | Cross-User Session Isolation Under Shared or Client-Supplied `DeviceId` | Auth / Sessions | `01-P04` + `04-P02` (converged) | 2 | 2 | 2 | **6** | `$hegel`, `$nixos-chaos-lab` |
| `PROP-02` | 2 | Scheduled Task Queue Preservation Across Unrelated Completions & Single-Flight Exclusion | Scheduled Tasks | `04-P04` + `06-P06` (converged) | 2 | 2 | 2 | **6** | `$hegel`, `$rewindvm` |
| `PROP-03` | 2 | Atomic Rejection on `DELETE /Users/{userId}` (Zero Pre-Validation Token/Playlist Destruction) | Users / Playlists / Sessions | `06-P05` (Part 1) | 2 | 2 | 2 | **6** | `$hegel`, `$bombadil` |
| `PROP-04` | 2 | Non-Mutating Read Redaction & Cross-Transport Telemetry Parity on `/Sessions` | Sessions / WebSockets | `04-P05` (Part 2) | 2 | 2 | 2 | **6** | `$hegel`, `$nixos-chaos-lab` |
| `PROP-05` | 2 | UserData Retired-Key Precedence, Write Agreement & Cache Coherence Across Metadata Churn | UserData / Persistence | `02-P01` | 2 | 2 | 2 | **6** | `$hegel` |
| `PROP-06` | 2 | Trickplay Orphan DB Pruning Must Check Both Local Metadata and Media-Side Tile Locations | Media / Trickplay | `03-P06` | 2 | 2 | 2 | **6** | `$hegel`, `$nixos-chaos-lab` |

### Tier 2 — High-Impact Core Properties (`PROP-07`–`PROP-18`)

| ID | Rev | Title | Domain | Provenance | I | S | F | Total | Planned Skill(s) |
|---|---:|---|---|---|---:|---:|---:|---:|---|
| `PROP-07` | 2 | Multi-Version Media Aggregate Resume & Watched-State Consistency Across DTO Paths | UserData / Multi-Version | `02-P02` | 2 | 2 | 2 | **6** | `$hegel` |
| `PROP-08` | 2 | HLS VOD Equal-Length Main Playlist Timeline & `#EXTINF` Runtime Conservation | Media / HLS | `03-P01` | 2 | 2 | 2 | **6** | `$hegel` |
| `PROP-09` | 2 | Plugin Image Serving Path Confinement (Traversal, Sibling-Prefix & Symlink Escape) | Security / Plugins | `05-P02` | 2 | 2 | 2 | **6** | `$hegel`, `$nixos-chaos-lab` |
| `PROP-10` | 2 | Backup Creation Fail-Fast Guard During Active Library Scans | Backup / Library | `05-P04` | 2 | 2 | 2 | **6** | `$hegel` |
| `PROP-11` | 2 | Manual Box-Set Collection Ordered-Set Semantics & Reload Persistence | Collections / DB | `02-P05` | 2 | 2 | 2 | **6** | `$hegel` |
| `PROP-12` | 2 | Backup Restore & Manifest Lookup Strict Path Confinement Under `BackupPath` | Security / Backup | `05-P01` | 2 | 2 | 2 | **6** | `$hegel` |
| `PROP-13` | 2 | Branding Configuration Update Preserves Unexposed Fields (`SplashscreenLocation`) | Config / API | `05-P03` | 2 | 2 | 2 | **6** | `$hegel` |
| `PROP-14` | 2 | Backup Creation Bounded-Progress Resilience Against Localized Corrupt Database Rows | Backup / Faults | `05-P05` | 2 | 2 | 2 | **6** | `$hegel`, `$fault-injection` |
| `PROP-15` | 2 | Full-System Backup Restore All-or-Nothing Atomicity Under Invalid Archives & Faults | Backup / Durability | `06-P02` | 2 | 2 | 1 | **5** | `$fault-injection`, `$nixos-chaos-lab` |
| `PROP-16` | 2 | Failed Migration Rollback Completeness in SQLite WAL Mode | Migrations / SQLite | `06-P03` | 2 | 2 | 1 | **5** | `$fault-injection`, `$nixos-chaos-lab` |
| `PROP-17` | 2 | Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` LRU Cache Isolation | Concurrency / Users / Isolation | `06-P04` | 2 | 2 | 1 | **5** | `$rewindvm`, `$hegel` |
| `PROP-18` | 2 | SyncPlay `WaitingGroupState` Rejection Retention & Exit Broadcast Consistency | SyncPlay / Real-Time | `04-P01` | 2 | 2 | 1 | **5** | `$hegel` (swarm), `$bombadil` |

### Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties (`PROP-19`–`PROP-32`)

| ID | Rev | Title | Domain | Provenance | I | S | F | Total | Planned Skill(s) |
|---|---:|---|---|---|---:|---:|---:|---:|---|
| `PROP-19` | 2 | QuickConnect Single-Use / Bounded-Replay Redemption & Concurrent Authorization Atomicity | Security / QuickConnect | `01-P01` + `01-P02` | 2 | 2 | 1 | **5** | `$hegel`, `$rewindvm` |
| `PROP-20` | 2 | QuickConnect Token Issuance Policy Parity (Disabled User & Parental Schedule) | Security / QuickConnect | `01-P03` | 2 | 1 | 2 | **5** | `$hegel` |
| `PROP-21` | 2 | Administrator Survival Under Lockout Thresholds & Concurrent Admin Mutations | Security / Availability | `01-P05` + `06-P05` (Part 2) | 2 | 1 | 2 | **5** | `$hegel`, `$rewindvm` |
| `PROP-22` | 2 | Credential Change & Admin Password Reset Session/Token Revocation Consistency | Security / Auth | `01-P07` | 2 | 1 | 2 | **5** | `$hegel` |
| `PROP-23` | 2 | WebSocket Lock-Safe Async Disposal, Outbound Send Serialization & Subscription Cleanup | WebSockets / Concurrency | `04-P06` | 2 | 2 | 1 | **5** | `$rewindvm`, `$hegel` |
| `PROP-24` | 2 | Playlist Multiplicity, Order Persistence & Hidden-Child Preservation Under Filtered Moves | Playlists / Isolation | `02-P03` + `02-P04` | 2 | 2 | 1 | **5** | `$hegel`, `$bombadil` |
| `PROP-25` | 2 | HLS Keyframe Segmentation Monotonicity, Matroska Zero-Duration Clamping & fMP4 `-1` Init Addressing | Media / HLS / MKV | `03-P02` + `03-P04` + `03-P07` | 2 | 2 | 1 | **5** | `$hegel` |
| `PROP-26` | 2 | Non-Admin User-Scope Enforcement Across `RequestHelpers.GetUserId` Controller Paths | Security / AuthZ | `05-P06` | 2 | 2 | 2 | **6*** | `$hegel` |
| `PROP-27` | 2 | Parental-Control SQL Query Filter vs Independent Visibility Table Leak-Prevention Agreement | Parental Controls / Query | `01-P06` | 2 | 1 | 1 | **4** | `$hegel` |
| `PROP-28` | 2 | Live Stream Consumer Reference-Count Conservation Across Idle Reap, Logout & Shared Close | Live TV / Sessions | `04-P03` | 2 | 1 | 1 | **4** | `$hegel`, `$nixos-chaos-lab` |
| `PROP-29` | 2 | HTTP vs WebSocket Admin Authorization Parity for `ScheduledTasksWebSocketListener` | Security / WebSockets | `04-P05` (Part 1) | 2 | 1 | 2 | **5** | `$hegel`, `$nixos-chaos-lab` |
| `PROP-30` | 2 | Crash-Safe & Atomic Configuration Persistence (`system.xml` & Named Configs) Under ENOSPC/SIGKILL | Durability / Config | `06-P01` | 2 | 1 | 1 | **4** | `$fault-injection`, `$nixos-chaos-lab` |
| `PROP-31` | 2 | HLS Partial-File Deletion Retry Resilience (`AggregateException` Bypass) & Mid-Start Transcode Cleanup | Media / Faults | `06-P07` | 2 | 1 | 1 | **4** | `$fault-injection`, `$rewindvm` |
| `PROP-32` | 2 | DVR Recording Pre-Start Cancellation, Timer Non-Resurrection & `KeepUpTo` Failure-Retention Floor | Live TV / DVR | `04-P07` | 2 | 1 | 1 | **4** | `$hegel`, `$fault-injection` |

> *Note on `PROP-26` ranking*: Although `PROP-26` scores 6/6 on the protocol rubric, it is ranked in Tier 3 because `RequestHelpers.GetUserId` already has strong unit-test coverage in `RequestHelpersTests.cs`, whereas `PROP-01`–`PROP-06` target verified high-consequence cross-component seams and suspected live defects with zero existing regression coverage.

---

## 3. Tier 1 — Primary Round-2 Execution Shortlist Worksheets (`PROP-01`–`PROP-06`)

### `PROP-01` — Cross-User Session Isolation Under Shared or Client-Supplied `DeviceId`

```yaml
id: PROP-01
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Multi-user isolation across session lifecycle, authentication tokens & client-supplied DeviceId headers
provenance:
  independent_origins:
    - RESEARCHER-01-P04 (Anthropic claude-opus-5-5)
    - RESEARCHER-04-P02 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 merged RESEARCHER-01-P04 and RESEARCHER-04-P02 (independent convergence).
    Removed overly strict exact PlayState.PositionTicks equality (position may legitimately advance);
    separated ReportTranscodingInfo/ClearTranscodingInfo cross-user overwrite into a secondary
    observation because TranscodingInfo is currently keyed by deviceId in source.
source_evidence:
  - Emby.Server.Implementations/Session/SessionManager.cs :: GetSessionKey (L478-482) — explicitly documents that Client/DeviceId headers are attacker-controlled and not bound to the access token, so sessions are keyed by (Client, DeviceId, UserId)
  - Emby.Server.Implementations/Session/SessionManager.cs :: Logout(Device) (L1836-1858) — filters Sessions by DeviceId (OrdinalIgnoreCase) WITHOUT checking UserId, calling ReportSessionEnded on other users' sessions
  - Emby.Server.Implementations/Session/SessionManager.cs :: GetAuthorizationToken (L1784-1813) & RevokeUserTokens (L1862-1878) — invoke Logout(Device) on re-login and admin revocation
  - Emby.Server.Implementations/Session/SessionManager.cs :: ReportTranscodingInfo (L2008-2016) & ClearTranscodingInfo (L2019-2023) — look up session solely by DeviceId
  - tests/Jellyfin.Server.Implementations.Tests/SessionManager/SessionManagerTests.cs :: LogSessionActivity_Should_NotReuseAnotherUsersSession (L162-172)
expectation: >
  Given two distinct authenticated users U1 and U2 holding active sessions S1 and S2 that share
  the same client-supplied DeviceId D (exact or case-variant, same or different Client name),
  when U2 performs Logout (POST /Sessions/Logout), re-authenticates on D, or has tokens revoked
  by an administrator (disable/delete/password change for U2), then S1 MUST remain present in
  SessionManager.Sessions (same S1.Id, intact NowPlayingItem identity, WebSocketController not
  disposed, SyncPlay membership retained), and SessionEnded MUST NOT fire for S1.
  Secondary check: U2 reporting DirectPlay start/stop on D must not clear U1's active TranscodingInfo.
basis: documented
alternative: >
  On a shared physical living-room TV, "log out of this device" could historically have been
  assumed to terminate every user session on that DeviceId. However, GetSessionKey (L478-482)
  and SessionManagerTests explicitly establish that DeviceId is an untrusted request header and
  sessions are isolated per (Client, DeviceId, UserId), making cross-user session termination an
  unintended privilege/availability flaw.
priority_and_reason: >
  Rank #1 (6/6, independent cross-model convergence). Any low-privilege authenticated user can
  forcibly disconnect any other user (including admins), terminate WebSockets, close live streams,
  and evict them from SyncPlay simply by logging in/out with the victim's DeviceId header.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  Fresh Jellyfin instance (or SessionManager harness) with two distinct non-admin users U1 and U2
  and a seeded media item I. Both U1 and U2 authenticate with explicit Authorization header
  DeviceId = D; U1 starts playback of item I (and optionally joins a SyncPlay group).
generator: >
  Generate pairs (U1, U2), shared DeviceId strings (identical and case-variant e.g. "tv-1"/"TV-1"),
  client-name pairs (identical and distinct), and an action sequence for U2 drawn from:
  {U2.Logout, U2.Relogin(D), Admin.RevokeUserTokens(U2), Admin.DisableUser(U2), U2.PlayDirectAndStop(D)}.
input_partitions:
  - "Same Client + identical DeviceId; U2 calls POST /Sessions/Logout"
  - "Same Client + identical DeviceId; U2 logs in a second time (triggers Logout(existing) in GetAuthorizationToken)"
  - "Different Client + case-variant DeviceId; Admin disables U2 (triggers RevokeUserTokens)"
  - "U1 active TranscodingInfo + U2 starts/stops DirectPlay on same DeviceId (secondary check)"
  - "Distinct DeviceIds control (D1 != D2); U2 logs out (S2 removed, S1 intact)"
trigger_evidence: >
  Before U2's action, GET /Sessions (admin) shows both S1 (UserId == U1.Id) and S2 (UserId == U2.Id)
  with S1.Id != S2.Id and equal DeviceId (OrdinalIgnoreCase), and server log confirms Logout/revocation
  executed for U2's device.
oracle: >
  Observation point: Admin GET /Sessions snapshot, SessionEnded event log (or WebSocket open state),
  and GET /Users/Me using U1's token immediately after U2's action.
  Independent rule:
  - S1.Id MUST remain in Sessions with UserId == U1.Id and unchanged NowPlayingItem.Id.
  - SessionEnded MUST NOT fire for S1.Id (only for S2.Id).
  - U1's access token MUST still return HTTP 200 on GET /Users/Me.
  - Note: Do NOT require exact unchanged PositionTicks (auto-progress may advance).
  - Secondary rule (reported separately): U1's TranscodingInfo MUST NOT be nulled by U2's DirectPlay.
smallest_plausible_counterexample: >
  (Hypothetical) U1 plays movie M with DeviceId="shared-tv" -> S1 active. U2 logs in twice with
  DeviceId="shared-tv" (or calls POST /Sessions/Logout). SessionManager.Logout(deviceU2) queries
  Sessions matching DeviceId without filtering UserId and calls ReportSessionEnded(S1.Id),
  terminating U1's session and WebSocket.
positive_control: >
  A mutant (or current unpatched Logout) that filters Sessions by DeviceId alone must be flagged
  when S1 disappears from GET /Sessions or SessionEnded fires for S1.
negative_control: >
  U2 logs out on distinct DeviceId D2 != D1: S2 disappears, S1 stays intact with NowPlayingItem M,
  and U1's token returns 200; oracle accepts. Same-user logout by U1 removes S1 (verified separately).
disconfirming_test: >
  Execute U1 login(D) + play(M), U2 login(D), U2 POST /Sessions/Logout, then admin GET /Sessions.
  If S1.Id remains active and SessionEnded fired only for S2.Id across all partitions, the suspected
  bug is disconfirmed.
exclusion_criteria: >
  Exclude trials where S1 expired via idle timeout during the test window (record LastActivityDate)
  or where an admin explicitly revoked U1's tokens.
reproduction: >
  Integration test against disposable Jellyfin fixture (or SessionManager unit harness) with two
  users sending explicit Authorization MediaBrowser headers sharing DeviceId; capture GET /Sessions
  before/after and SessionEnded events.
stateful_sequence:
  initial_model: "sessions = {S1(U1, D, item=M), S2(U2, D)}; tokens = {T1: U1, T2: U2}."
  guarded_transitions:
    - "U2.Logout() [T2 active]: remove S2 and T2; S1 and T1 unchanged."
    - "U2.Relogin(D): replace T2 and S2; S1 and T1 unchanged."
    - "Admin.Revoke(U2): remove S2 and T2; S1 and T1 unchanged."
  reset: "Fresh SQLite DB and SessionManager instance between trials."
  first_observation_point: "Immediately after U2's action returns HTTP 2xx, before U1 sends any request."
results: []
review: pending
```

### `PROP-02` — Scheduled Task Queue Preservation Across Unrelated Completions & Single-Flight Exclusion

```yaml
id: PROP-02
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Concurrency & stateful orchestration in Scheduled Tasks (work preservation & mutual exclusion)
provenance:
  independent_origins:
    - RESEARCHER-04-P04 (Google Gemini research subagent #1)
    - RESEARCHER-06-P06 (Google Gemini research subagent #2)
  peer_critique: critic-openai-a (OpenAI gpt-5.5) & critic-openai-b (OpenAI gpt-5.4)
  revision_notes: >
    Rev 2 merged RESEARCHER-04-P04 and RESEARCHER-06-P06 (independent convergence).
    Split trigger-validation atomicity out to Deferred/Split Ledger (separate failure class).
    Replaced arbitrary wall-clock wait with event-driven settlement and required forbidding
    incidental re-queues so run k+1 is strictly attributable to the original queued request.
source_evidence:
  - Emby.Server.Implementations/ScheduledTasks/TaskManager.cs :: CancelIfRunningAndQueue (L52-65), QueueScheduledTask (L157-172), OnTaskCompleted (L227-232), ExecuteQueuedTasks (L238-261) — ExecuteQueuedTasks drains the entire shared _taskQueue on ANY task completion and drops entries whose worker is not currently Idle
  - Emby.Server.Implementations/ScheduledTasks/ScheduledTaskWorker.cs :: State (L151-164), Execute (L284-299), ExecuteInternal (L301-356), CancelIfRunning (L390-396) — Task.Run launch creates an async window before CurrentCancellationTokenSource is assigned
  - Jellyfin.Api/Controllers/ScheduledTasksController.cs :: StartTask (L98-116)
expectation: >
  Given a TaskManager managing two or more distinct enabled scheduled tasks {TaskA, TaskB}:
  (1) Queued Work Preservation: Whenever TaskA is queued via QueueScheduledTask<TaskA> or
  CancelIfRunningAndQueue<TaskA> while TaskA is Running or Cancelling, and no subsequent
  queue/trigger call is issued for TaskA, TaskA MUST start one follow-up execution strictly after
  its in-flight run completes — even if one or more unrelated tasks TaskB != TaskA complete while
  TaskA is still Running or Cancelling.
  (2) Single-Flight Mutual Exclusion: Concurrent calls to QueueScheduledTask<T> or StartTask(T)
  from Idle MUST NEVER execute two overlapping invocations of T.ExecuteAsync concurrently and MUST
  NOT emit unhandled/unobserved InvalidOperationException ("Cannot execute a Task that is already running").
basis: inferred
alternative: >
  Coalescing multiple queued requests for the SAME task into a single follow-up execution is
  intentional and explicitly allowed by ExecuteQueuedTasks deduplication. However, silently
  dropping a queued TaskA to zero follow-up runs merely because an unrelated background task
  TaskB finished first has no legitimate rationale and breaks CancelIfRunningAndQueue callers
  (e.g., library rescans triggered during an active scan).
priority_and_reason: >
  Rank #2 (6/6, independent convergence). In real deployments, short periodic tasks routinely
  finish during long library or guide scans; draining _taskQueue globally silently drops queued
  rescans forever. Deterministic 5-step witness requires zero timing flakiness.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, rewindvm]
preconditions: >
  Fresh TaskManager with temp IApplicationPaths and 2+ instrumented fake enabled IScheduledTask
  workers (TaskA, TaskB) gated by TaskCompletionSources recording atomic enter/exit counts,
  max concurrent in-flight executions, and TaskScheduler.UnobservedTaskException events.
generator: >
  Generate interleaved schedules over {Start(TaskA), Start(TaskB), Queue(TaskA),
  CancelIfRunningAndQueue(TaskA), Complete(TaskB), Complete(TaskA), ConcurrentStartBurst(TaskA, k=2..5)}
  with no extra Queue(TaskA) calls after the tracked queue request.
input_partitions:
  - "TaskA running + TaskB running -> Queue(TaskA) -> Complete(TaskB) -> Complete(TaskA)"
  - "TaskA running + TaskB running -> CancelIfRunningAndQueue(TaskA) (slow cancel) -> Complete(TaskB) -> Complete(TaskA)"
  - "TaskA running -> Queue(TaskA) x3 (no TaskB) -> Complete(TaskA) (coalescing control: exactly 1 follow-up)"
  - "TaskA idle -> k in {2..5} barrier-synchronized concurrent QueueScheduledTask<TaskA> calls"
trigger_evidence: >
  For (1): TaskA was Running/Cancelling when Queue(TaskA) returned, TaskB fired TaskCompleted
  while TaskA was still Running/Cancelling, no second Queue(TaskA) occurred, and TaskA's first
  run subsequently completed.
  For (2): >= 2 concurrent threads entered QueueScheduledTask<TaskA> at a barrier while State == Idle.
oracle: >
  Observation point: Atomic EnterCount[TaskA], MaxConcurrent[TaskA], TaskCompleted event stream,
  and UnobservedTaskException collector.
  Independent rule:
  - For (1): After TaskA run #1 completes and dispatcher settles, EnterCount[TaskA] MUST be >= 2
    (specifically 2 when no later queue call occurred).
  - For (2): MaxConcurrent[T] MUST equal 1 for every task T, and zero unobserved
    InvalidOperationException("Cannot execute a Task that is already running") may occur.
smallest_plausible_counterexample: >
  (Hypothetical) Start(TaskA) [Running]; Start(TaskB) [Running]; QueueScheduledTask<TaskA>()
  [enqueues TaskA]; Complete(TaskB) -> OnTaskCompleted -> ExecuteQueuedTasks dequeues TaskA,
  sees State == Running, discards it; Complete(TaskA) -> _taskQueue is empty -> TaskA run #2
  NEVER starts (EnterCount == 1 instead of 2).
positive_control: >
  An implementation that clears _taskQueue and discards non-Idle items on unrelated completion
  (current code) must be caught with EnterCount == 1.
negative_control: >
  Start(TaskA) [Running]; QueueScheduledTask<TaskA>(); Complete(TaskA) (no TaskB completion
  in between) -> EnterCount reaches 2 and MaxConcurrent == 1; oracle accepts.
disconfirming_test: >
  Run the deterministic 5-step TCS-gated sequence Start(A), Start(B), Queue(A), Complete(B),
  Complete(A) and observe whether TaskA starts run #2.
exclusion_criteria: >
  Exclude coalescing of multiple queued requests for the SAME task into 1 follow-up run (permitted).
  Exclude disabled IConfigurableScheduledTask instances when triggered by scheduled timer triggers.
reproduction: >
  In-process TaskManager unit/integration harness with two TCS-gated IScheduledTask fakes (for
  queue loss) and a thread-barrier / RewindVM schedule sweep (for concurrent Start burst).
stateful_sequence:
  initial_model: "state[T] = Idle, queued[T] = false, starts[T] = 0 for T in {TaskA, TaskB}."
  guarded_transitions:
    - "Queue(T): if state[T] == Idle -> state[T] = Running, starts[T] += 1; else queued[T] = true."
    - "Finish(T) [state[T] == Running]: if queued[T] -> queued[T] = false, starts[T] += 1 (stays Running); else state[T] = Idle. Crucially queued[U] for U != T is NEVER cleared."
  reset: "Dispose TaskManager, complete/cancel all TCS gates, clean temp paths."
  first_observation_point: "After Finish(TaskA) event handler settles."
schedule_variation:
  permitted_outcomes: "For k concurrent Queue(TaskA) from Idle: 1 run (all coalesced) or 2 serial runs (1 immediate + 1 coalesced). MaxConcurrent > 1 or unobserved InvalidOperationException is forbidden."
  overlap_witness: "Barrier release timestamps confirming >= 2 threads entered QueueScheduledTask before CurrentCancellationTokenSource was set."
  replay_conditions: "Deterministic TCS ordering for Part (1); 200 barrier bursts or RewindVM single-vCPU schedule forks for Part (2)."
results: []
review: pending
```

### `PROP-03` — Atomic Rejection on `DELETE /Users/{userId}` (Zero Pre-Validation Token or Playlist Destruction)

```yaml
id: PROP-03
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Rejected-request atomicity across User, Session, and Playlist subsystems
provenance:
  independent_origins:
    - RESEARCHER-06-P05 (Part 1, Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 split deterministic rejected-delete atomicity (PROP-03) from concurrent last-admin
    survival (merged into PROP-21) per critic-openai-b recommendation. Relaxed exact HTTP error
    class (accept any non-2xx rejection) so 4xx vs 500 exception mapping cannot mask the side-effect bug.
source_evidence:
  - Jellyfin.Api/Controllers/UserController.cs :: DeleteUser (DELETE /Users/{userId}, L150-166) — invokes _sessionManager.RevokeUserTokens(user.Id, null) and _playlistManager.RemovePlaylistsAsync(userId) BEFORE calling _userManager.DeleteUserAsync(userId)
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: DeleteUserAsync (L388-408) — rejects deletion with InvalidOperationException when target is the last user or last administrator
  - Emby.Server.Implementations/Playlists/PlaylistManager.cs :: RemovePlaylistsAsync (L586-615) — permanently deletes private playlists and reassigns shared playlists immediately
expectation: >
  Given an initialized Jellyfin server with an administrator user A who holds an active access
  token T_A and owns >= 1 private playlist P_priv (and optionally >= 1 shared playlist P_shared),
  when DELETE /Users/{A.Id} is rejected because A is the sole user or sole administrator in the
  system, then:
  (1) User A MUST remain in the database with identical permissions;
  (2) Token T_A MUST remain valid (GET /Users/Me with T_A returns HTTP 200);
  (3) All playlists owned by A (both private and shared) MUST remain intact with unchanged
      OwnerUserId, Shares, and LinkedChildren.
basis: documented
alternative: >
  Revoking tokens and cleaning up playlists before deleting a user is only valid once deletion is
  known to be permitted (or inside an atomic rollback). There is no legitimate product rationale
  for a rejected DELETE request to silently log out the sole administrator and permanently delete
  their private playlists.
priority_and_reason: >
  Rank #3 (6/6). 100% deterministic, zero concurrency required, severe user impact: a single
  rejected API call (or accidental UI click) permanently deletes the sole admin's playlists and
  immediately revokes their active session token.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, bombadil]
preconditions: >
  Running Jellyfin server with sole administrator A (active token T_A), 0 or 1 non-admin users,
  and >= 1 private playlist P_priv (plus >= 1 shared playlist P_shared) owned by A.
generator: >
  Vary user topology ({sole user = A}, {sole admin A + 1..3 non-admin users}) and playlist fixture
  ({1 private}, {1 private + 1 shared with non-admin}, {multiple private playlists}); invoke
  DELETE /Users/{A.Id} authenticated as A (or via API key).
input_partitions:
  - "Sole user in system (A only) with active token + private playlist"
  - "Sole administrator A alongside 1+ non-admin users, with private + shared playlists"
  - "Control: 2 admins A and B; delete B (succeeds 204, B's token revoked and private playlists deleted)"
trigger_evidence: >
  DELETE /Users/{A.Id} returned a non-2xx HTTP status (4xx or 5xx) AND independent SQLite / API
  query confirms user A still exists in Users.
oracle: >
  Observation point: Authenticated GET /Users/Me using T_A, plus direct SQLite / API-key
  inspection of Users, Devices, and Playlist items/shares before and after the rejected DELETE.
  Independent rule:
  - GET /Users/Me with T_A MUST return HTTP 200 (token not revoked; Devices row for T_A preserved).
  - Every playlist P owned by A before DELETE MUST still exist with identical OwnerUserId == A.Id,
    identical Shares set, and identical LinkedChildren sequence.
  - Any revoked token (401) or deleted/reassigned playlist after rejected DELETE is a VIOLATION.
smallest_plausible_counterexample: >
  (Hypothetical) Sole admin A has active token T_A and private playlist "Weekend Mix". Caller
  sends DELETE /Users/{A.Id}. DeleteUser revokes T_A and deletes "Weekend Mix" before
  DeleteUserAsync throws "there must be at least one user in the system". Request fails, yet
  GET /Users/Me with T_A returns 401 and "Weekend Mix" is permanently gone.
positive_control: >
  Unpatched UserController.DeleteUser calling RevokeUserTokens and RemovePlaylistsAsync before
  DeleteUserAsync must be flagged on both T_A -> 401 and missing playlist.
negative_control: >
  With two admins A and B, deleting B succeeds (204), removes B, revokes B's token, removes B's
  private playlists, and leaves A untouched; oracle accepts.
disconfirming_test: >
  Issue DELETE /Users/{A.Id} against sole admin A with token T_A and private playlist P_priv;
  immediately call GET /Users/Me with T_A and query playlists via API key.
exclusion_criteria: >
  Exclude trials where a second administrator existed (deletion legitimately succeeds) or where
  DELETE was rejected by auth middleware (401/403) before entering UserController.DeleteUser.
reproduction: >
  Disposable Jellyfin fixture with 1 admin + 1 playlist; execute single curl DELETE /Users/{A.Id}
  followed by curl GET /Users/Me and SQLite/API-key playlist listing.
stateful_sequence:
  initial_model: "users = {A (admin)}, tokens[A] = {T_A}, playlists[A] = {P_priv, P_shared}."
  guarded_transitions:
    - "AttemptDeleteUser(A) [adminCount == 1]: expects non-2xx; model state completely unchanged."
    - "DeleteUser(B) [adminCount >= 2]: expects 204; removes B, tokens[B], and B's private playlists."
  reset: "Fresh SQLite fixture per trial."
  first_observation_point: "Immediately after DELETE /Users/{A.Id} returns."
results: []
review: pending
```

### `PROP-04` — Non-Mutating Read Redaction & Cross-Transport Telemetry Parity on `/Sessions`

```yaml
id: PROP-04
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Read-only API side-effect freedom & cross-user telemetry integrity across HTTP and WebSocket
provenance:
  independent_origins:
    - RESEARCHER-04-P05 (Part 2, Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 split the unambiguous in-place read-mutation bug in SessionManager.GetSessions (PROP-04)
    from ScheduledTasksWebSocketListener admin-auth parity (PROP-29). Highlighted critic-openai-a's
    finding that SessionInfoWebSocketListener bypasses GetSessions and calls ToSessionInfoDto directly,
    creating a dual anomaly (HTTP mutates live state; WebSocket skips redaction).
source_evidence:
  - Emby.Server.Implementations/Session/SessionManager.cs :: GetSessions (L2160-2171) — for non-admin callers, executes `r.TranscodingInfo.HardwareAccelerationType = HardwareAccelerationType.none;` in-place on the live SessionInfo object
  - Jellyfin.Api/WebSocketListeners/SessionInfoWebSocketListener.cs :: GetDataToSendForConnection (L62-82) — filters non-admin to own sessions then calls _sessionManager.ToSessionInfoDto directly without redacting HardwareAccelerationType
  - Jellyfin.Api/Controllers/SessionController.cs :: GetSessions (GET /Sessions)
expectation: >
  Given an active transcoding session S belonging to non-admin user U_std whose live
  TranscodingInfo has HardwareAccelerationType == H (where H != HardwareAccelerationType.none,
  e.g., vaapi, nvenc, qsv):
  (1) Read-Only Non-Mutation (Primary): When U_std calls GET /Sessions, the read MUST NOT mutate
  server-side SessionInfo.TranscodingInfo in place; a subsequent GET /Sessions (or WebSocket
  Sessions push) observed by an administrator U_admin while S continues transcoding MUST still
  report HardwareAccelerationType == H (never overwritten to none).
  (2) Transport Redaction Parity (Secondary): Whatever redaction policy applies to U_std over HTTP
  GET /Sessions (hiding H as none) MUST match what U_std receives over WebSocket SessionsStart.
basis: documented
alternative: >
  A product owner might debate whether non-admins should see their own session's hardware
  acceleration type (Part 2). However, there is ZERO legitimate explanation for a read-only
  HTTP GET /Sessions call by a non-admin user to permanently destroy live server-side
  HardwareAccelerationType telemetry visible to administrators (Part 1).
priority_and_reason: >
  Rank #4 (6/6). Pure read-mutates-shared-state bug with a trivial 3-request deterministic
  reproduction (Admin GET -> Non-Admin GET -> Admin GET) and zero ambiguity on Part 1.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  Running Jellyfin server (or SessionManager + SessionController + SessionInfoWebSocketListener
  harness) with U_admin (IsAdministrator=true) and U_std (IsAdministrator=false), where U_std has
  an active session S with TranscodingInfo.HardwareAccelerationType == H != none.
generator: >
  Enumerate all non-none HardwareAccelerationType enum values (vaapi, nvenc, qsv, videotoolbox,
  amf, rkmpp, v4l2m2m); run sequences interleaving Admin GET /Sessions, U_std GET /Sessions,
  and U_std WebSocket SessionsStart frames while S stays active.
input_partitions:
  - "Admin GET /Sessions -> U_std GET /Sessions -> Admin GET /Sessions (for each H != none)"
  - "U_std WebSocket SessionsStart before and after U_std HTTP GET /Sessions"
  - "Control: repeated Admin GET /Sessions without non-admin read (H stays unchanged)"
trigger_evidence: >
  Admin pre-check GET /Sessions returns 200 with S.TranscodingInfo.HardwareAccelerationType == H
  (H != none); U_std GET /Sessions returns 200 containing S; no playback stop or DirectPlay
  transition occurred between pre-check and post-check.
oracle: >
  Observation point: HTTP 200 JSON responses to Admin GET /Sessions before and after U_std's GET,
  plus U_std's HTTP and WebSocket SessionInfoDto payloads.
  Independent rule:
  - Primary: Admin post-check S.TranscodingInfo.HardwareAccelerationType MUST equal H (identical
    to Admin pre-check). Observing `none` is a VIOLATION.
  - Secondary (recorded separately): U_std HTTP and U_std WebSocket HardwareAccelerationType values
    for S MUST agree (both `none` if redaction is intended).
smallest_plausible_counterexample: >
  (Hypothetical) Session S has HardwareAccelerationType=vaapi.
  1. Admin GET /Sessions -> returns `vaapi`.
  2. U_std GET /Sessions -> SessionManager.GetSessions mutates `r.TranscodingInfo.HardwareAccelerationType = none` in place and returns `none`.
  3. Admin GET /Sessions -> now returns `none` instead of `vaapi`.
positive_control: >
  Current SessionManager.GetSessions mutating r.TranscodingInfo in place must be caught when
  step 3 returns `none`.
negative_control: >
  Cloning TranscodingInfo (or redacting on the DTO copy in ToSessionInfoDto) preserves `vaapi`
  for Admin in step 3 while returning `none` to U_std; oracle accepts.
disconfirming_test: >
  Execute the 3-request sequence (Admin GET -> U_std GET -> Admin GET) on a session with
  TranscodingInfo.HardwareAccelerationType = vaapi and compare pre vs post Admin responses.
exclusion_criteria: >
  Exclude trials where S stopped transcoding or ClearTranscodingInfo was legitimately invoked
  between Admin pre-check and post-check.
reproduction: >
  Unit/integration test calling SessionManager.ReportTranscodingInfo(D, infoWithVaapi), then
  GetSessions(admin), GetSessions(nonAdmin), GetSessions(admin) and asserting equality of
  HardwareAccelerationType.
results: []
review: pending
```

### `PROP-05` — UserData Retired-Key Precedence, Write Agreement & Cache Coherence Across Metadata Churn

```yaml
id: PROP-05
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Stateful persistence of watched/resume/favorite state across metadata key changes and LRU caching
provenance:
  independent_origins:
    - RESEARCHER-02-P01 (OpenAI gpt-5.5-2026-04-23)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated two critical findings from critic-deepseek:
    (1) Added a mandatory metadata-reversion / DB-rehydration step to catch wrong implementations
        that delete retired-key rows instead of updating them in agreement;
    (2) Documented and handled the SaveUserData cache quirk where userData.Key ends up set to the
        LAST current key (GetUserDataKeys()[^1]) in _cache, preventing false failures while
        exposing cache-vs-DB Key divergence explicitly.
source_evidence:
  - Emby.Server.Implementations/Library/UserDataManager.cs :: SaveUserData (L50-109), GetUserDataBatch (L197-260), GetUserData (L369-377), ResolveUserDataRow (L386-404)
  - tests/Jellyfin.Server.Implementations.Tests/Library/UserDataManagerTests.cs :: GetUserData_RowsUnderCurrentAndRetiredKeys_PrefersCurrentKeyRow, SaveUserData_RowUnderRetiredKey_IsKeptInAgreement (L97-248)
expectation: >
  For a single user U and persisted item I whose GetUserDataKeys() evolves across metadata edits
  (leaving retired custom-data-key rows alongside current-key rows for the same (U.Id, I.Id)):
  (1) Read Precedence: Across both GetUserData and GetUserDataBatch (cache-warm and DB-fallback),
  rows matching an earlier key in I.GetUserDataKeys() MUST outrank later current keys and retired
  keys regardless of database insertion order; if only retired keys exist, the retired row is
  returned; if no rows exist, a default UserItemData keyed by GetUserDataKeys()[0] is returned.
  (2) Write Agreement & Retention: SaveUserData MUST update all existing same-(U, I) rows
  (current AND retired) to agree on semantic fields (Played, PlayCount, PlaybackPositionTicks,
  IsFavorite, Likes, LastPlayedDate, Rating, AudioStreamIndex, SubtitleStreamIndex) WITHOUT
  deleting retired rows, so reverting metadata to a prior key still observes the newly saved state.
  (3) Cache Coherence: A post-save cached GetUserDataBatch read MUST agree semantically with a
  fresh DB-backed GetUserData read (and record any Key discrepancy where SaveUserData mutates
  userData.Key to GetUserDataKeys()[^1] before caching).
basis: documented
alternative: >
  Retired-key rows might be treated as immutable historical snapshots rather than kept in
  agreement, or deleted on write. However, UserDataManagerTests explicitly tests
  SaveUserData_RowUnderRetiredKey_IsKeptInAgreement and comments explain retired rows exist to
  survive incomplete refreshes and delete/re-add lifecycles without resurrecting stale progress.
priority_and_reason: >
  Rank #5 (6/6). Watched state, Continue Watching resume positions, and favorites are among the
  highest-value durable user data in Jellyfin; subtle key-precedence or cache-coherence bugs
  resurrect stale playback state after metadata edits.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Fresh in-memory SQLite DB + UserDataManager with an item class supporting changing
  GetUserDataKeys() (e.g., AudioBook with mutable Album/AlbumArtist/IndexNumber/Name) and 1..2 users.
generator: >
  Generate stateful sequences over {SaveUserData(U, I, fields), MutateMetadataKeys(I, meta_k),
  RevertMetadataKeys(I, prior_meta), ClearCache, ReadSingle(U, I), ReadBatch(U, [I])}, varying
  row insertion order (retired-before-current vs current-before-retired) and multi-user presence.
input_partitions:
  - "Retired row inserted BEFORE current row; read via GetUserData and GetUserDataBatch"
  - "SaveUserData with Played=true, Position=0 while retired row has Position=111 -> revert metadata -> read (must see Played=true, Position=0)"
  - "No primary current key row, only secondary current key + retired key"
  - "SaveUserData followed immediately by warm-cache GetUserDataBatch vs cold-cache GetUserData (cache coherence)"
  - "Two users U1, U2 on same item I: saving U1 must leave U2's rows untouched"
trigger_evidence: >
  Logged ordered GetUserDataKeys() before/after metadata mutation confirming >= 1 key retired
  while I.Id stayed constant, DB row keys present before/after SaveUserData, and cache hit/miss mode.
oracle: >
  Independent model tracking map (U.Id, I.Id, customKey) -> fields plus current key list.
  - On DB-backed read: must match earliest current key present, else first existing retired row,
    else default with key = GetUserDataKeys()[0].
  - After SaveUserData: ALL existing rows in SQLite for (U.Id, I.Id) (including retired keys) must
    still exist (count non-decreasing) and match the saved semantic fields; other users unchanged.
  - After metadata reversion + fresh read: must return the latest saved semantic fields (proving
    retired rows were updated, not deleted or left stale).
  - On warm-cache read immediately after SaveUserData: semantic fields must match; log if cached
    Key == GetUserDataKeys()[^1] != GetUserDataKeys()[0] as a cache-key coherence anomaly.
smallest_plausible_counterexample: >
  (Hypothetical) AudioBook saved under key K1 with Position=111. Metadata changes to keys [K2, K3].
  SaveUserData writes Played=true, Position=0. If retired key K1 is either left at 111 OR deleted
  and metadata later reverts to K1, GetUserData returns Position=111 (stale) or default Position=0
  with Played=false (lost watched state).
positive_control: >
  (a) Implementation picking first DB row ignoring key order fails retired-before-current partition;
  (b) Implementation deleting retired rows on SaveUserData fails the metadata-reversion partition.
negative_control: >
  Item with no persisted rows returns default UserItemData keyed by GetUserDataKeys()[0]; oracle accepts.
disconfirming_test: >
  Save UserItemData on an AudioBook with 2 current keys [K_primary, K_fallback], immediately call
  GetUserDataBatch([item], user) without clearing cache, and inspect returned Key vs K_primary;
  also revert metadata after save and confirm retired row survives with updated fields.
exclusion_criteria: >
  Exclude items whose GetUserDataKeys() is empty; exclude trials where item.Id changes or
  SaveUserData is cancelled before commit.
reproduction: >
  Extend UserDataManagerTests SQLite harness to execute generated save/churn/revert/read sequences
  with and without cache clearing.
stateful_sequence:
  initial_model: "rows[(u, i, k)] = {}, currentKeys[i] = [k0, k1]."
  guarded_transitions:
    - "Save(u, i, val): upsert val for all k in currentKeys[i]; update all existing (u, i, k_old) to val (no deletions)."
    - "ChurnMetadata(i, newKeys) [len(newKeys) >= 1]: currentKeys[i] = newKeys; rows unchanged."
    - "Read(u, i, cacheMode): returns earliest matching k in currentKeys[i], else retired row, else default."
  reset: "Fresh SQLite DB and fresh UserDataManager instance per trial."
  first_observation_point: "After each Save, ChurnMetadata, RevertMetadata, and cache-warm/cold Read."
results: []
review: pending
```

### `PROP-06` — Trickplay Orphan Database Pruning Must Check Both Local Metadata and Media-Side Tile Locations

```yaml
id: PROP-06
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media pipeline & storage-migration data durability (Trickplay metadata/DB consistency)
provenance:
  independent_origins:
    - RESEARCHER-03-P06 (DeepSeek deepseek-v4-pro)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 corrected line citations (L140-175 in TrickplayManager.cs) and tightened the oracle
    from generic folder existence to strict `*.jpg` tile presence per critic-openai-b, matching
    HasTrickplayTiles semantics and avoiding false failures on empty or non-jpg directories.
source_evidence:
  - 'Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs :: DiscoverExistingTrickplayAsync (L140-175) — explicit comment at L145-146: "Checking both locations avoids dropping rows mid-SaveTrickplayWithMedia migration", deletion guard `!HasTrickplayTiles(localDir) && !HasTrickplayTiles(mediaDir)` (L151-156)'
  - Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs :: MoveGeneratedTrickplayDataAsync (L83-124), HasTrickplayTiles
expectation: >
  During TrickplayManager.DiscoverExistingTrickplayAsync for an item with an existing
  TrickplayInfos database row (width W, tile size T):
  (1) The DB row MUST be preserved whenever valid `*.jpg` tile image files exist in EITHER the
  local metadata trickplay directory OR the media-side trickplay directory (regardless of the
  current `SaveTrickplayWithMedia` toggle state, protecting mid-migration libraries).
  (2) The DB row MUST be pruned as orphaned ONLY when NEITHER location contains any `*.jpg` tile
  files (including when directories are absent, empty, or contain only non-`.jpg` files).
basis: documented
alternative: >
  One might expect discovery to consult only the currently configured `SaveTrickplayWithMedia`
  location. However, source comments at L145-146 explicitly document checking both locations as a
  deliberate invariant to prevent destructive DB row loss while migrating trickplay storage modes.
priority_and_reason: >
  Rank #6 (6/6). Trickplay generation is CPU/GPU-expensive across large libraries; falsely
  pruning valid DB rows during a storage-mode toggle forces hours of unnecessary regeneration,
  while failing to prune truly missing rows leaves broken scrubbing previews in clients.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  In-memory SQLite DB with seeded TrickplayInfos row for a Video item at width W, temp filesystem
  providing distinct local metadata and media-side directories, and TrickplayManager wired to
  configurable LibraryOptions.SaveTrickplayWithMedia in {true, false}.
generator: >
  Cross-product of:
  - localDir state in {absent, empty_dir, non_jpg_only, valid_jpg_tiles}
  - mediaDir state in {absent, empty_dir, non_jpg_only, valid_jpg_tiles}
  - SaveTrickplayWithMedia in {true, false}
  - multi-resolution rows (e.g. 320px present, 640px orphaned)
input_partitions:
  - "localDir has *.jpg, mediaDir absent, SaveTrickplayWithMedia = true (mid-migration to media)"
  - "localDir absent, mediaDir has *.jpg, SaveTrickplayWithMedia = false (mid-migration to local)"
  - "Both dirs exist with valid *.jpg tiles"
  - "Both dirs exist but contain only empty subdirs or .txt/.png non-jpg files (must prune)"
  - "Both dirs absent (must prune)"
  - "Two resolutions (320px has tiles, 640px empty) -> only 640px pruned, 320px preserved"
trigger_evidence: >
  DiscoverExistingTrickplayAsync ran to completion without CancellationToken cancellation,
  inspected the seeded TrickplayInfos row(s), and saved DB changes.
oracle: >
  Independent boolean predicate on the filesystem snapshot before discovery:
  `hasTiles(dir) := dir exists and contains >= 1 '*.jpg' file in the expected width-subdir`.
  `shouldKeep(row) := hasTiles(localDir(row)) OR hasTiles(mediaDir(row))`.
  After DiscoverExistingTrickplayAsync completes, query TrickplayInfos in SQLite directly:
  row presence MUST equal `shouldKeep(row)` for every seeded row.
smallest_plausible_counterexample: >
  (Hypothetical) Library has `SaveTrickplayWithMedia = true`; existing 320px `0.jpg` tiles still
  reside in local metadata dir while media dir has none yet. Discovery checks only mediaDir and
  deletes the valid TrickplayInfos row.
positive_control: >
  (a) Mutant checking only the active configured location fails the cross-mode migration partitions;
  (b) Mutant checking Directory.Exists instead of `*.jpg` presence fails the empty/non-jpg directory partition.
negative_control: >
  Both local and media dirs contain valid `0.jpg` -> row retained; both absent -> row deleted;
  oracle accepts.
disconfirming_test: >
  Run all 4x4x2 = 32 combinations of (localDir state x mediaDir state x SaveTrickplayWithMedia)
  against DiscoverExistingTrickplayAsync and verify exact agreement with `shouldKeep(row)`.
exclusion_criteria: >
  Exclude cancelled discovery runs (CancellationToken triggered mid-scan) and I/O permission errors
  preventing directory enumeration.
reproduction: >
  Unit/integration test using temp directory + in-memory SQLite JellyfinDbContext + TrickplayManager
  looping over the 32-cell fixture matrix.
results: []
review: pending
```

---

## 4. Tier 2 — High-Impact Core Properties (`PROP-07`–`PROP-18`)

### `PROP-07` — Multi-Version Media Aggregate Resume & Watched-State Consistency Across Selector and DTO Paths

```yaml
id: PROP-07
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Multi-version media playback resume & completion consistency across selector and DTO layers
provenance:
  independent_origins:
    - RESEARCHER-02-P02 (OpenAI gpt-5.5-2026-04-23)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 required end-to-end verification across all three layers (VersionPlaybackSelector,
    VersionResumeData.ApplyTo, and DtoService.GetBaseItemDtos / UserDataManager.GetUserDataDto)
    and mandated recording/freezing GetAllVersions() order before tie-breaking checks.
source_evidence:
  - Emby.Server.Implementations/Library/UserDataManager.cs :: GetResumeUserData, GetResumeUserDataBatch, GetUserDataDto (L263-356, L407-426)
  - MediaBrowser.Controller/Library/VersionPlaybackSelector.cs :: SelectMostRecentlyPlayed<T> (L7-57)
  - MediaBrowser.Controller/Library/VersionResumeData.cs :: ApplyTo (L7-39)
  - Emby.Server.Implementations/Dto/DtoService.cs :: GetBaseItemDtos (L171-180), AttachUserSpecificInfo (L671-685)
  - tests/Jellyfin.Server.Implementations.Tests/Library/VersionResumeDataTests.cs
expectation: >
  For a primary Video item P (with PrimaryVersionId == null) having >= 2 versions V = GetAllVersions()
  in a fixed recorded order:
  (1) Selector Eligibility & Precedence: Eligibility is `PlaybackPositionTicks > 0 || Played`
  (missing user-data rows treated as ineligible). The winning version MUST be the eligible version
  with maximum LastPlayedDate (null treated as DateTime.MinValue; ties broken by first encountered
  in V's recorded order).
  (2) DTO Propagation Parity: Both single-item GetUserDataDto and batch DtoService.GetBaseItemDtos
  MUST reflect VersionResumeData.ApplyTo: Played is OR'd with the winner's Played, LastPlayedDate
  is maxed, and when a DIFFERENT version finished (Played == true, Position == 0) more recently
  than the primary's partial progress, PlaybackPositionTicks and PlayedPercentage MUST be cleared
  to 0 rather than leaving stale resume state from the older version.
basis: documented
alternative: >
  No legitimate alternative exists for primary vs alternate disagreement when VersionResumeData
  explicitly implements cross-version Continue Watching aggregation. Order of ties may vary if
  GetAllVersions() order is unstable; therefore tests must freeze V's order before selecting.
priority_and_reason: >
  High (6/6). Multi-version movies (e.g., 4K HDR + 1080p SDR) are a core Jellyfin workflow;
  broken DTO batch propagation leaves finished movies stuck in Continue Watching or loses progress.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Primary video P with 2..4 linked alternate versions in fixed GetAllVersions() order, user U,
  and UserDataManager + DtoService wired to in-memory SQLite.
generator: >
  Generate per-version tuples (Played in {true, false}, PositionTicks in {0, partial},
  LastPlayedDate in {null, t1, t2, t3}, RunTimeTicks > 0) across 2..4 versions; evaluate through
  GetResumeUserData, GetResumeUserDataBatch, GetUserDataDto, and DtoService.GetBaseItemDtos.
input_partitions:
  - "Primary partially watched at t1; alternate finished (Played=true, Pos=0) at t2 > t1"
  - "Primary unplayed; alternate partially watched at t1"
  - "All versions ineligible (Played=false, Pos=0, even with non-null LastPlayedDate)"
  - "Exact timestamp tie (t1 == t2) or both null LastPlayedDate under fixed GetAllVersions() order"
  - "Batch DTO query mixing primary multi-version items and single-version items"
trigger_evidence: >
  Recorded GetAllVersions() list has length >= 2, P.PrimaryVersionId == null, and both single
  and batch DTO paths returned UserItemDataDto for P.
oracle: >
  Independent model over recorded V: filter eligible (Pos > 0 || Played), pick first argmax
  by (LastPlayedDate ?? DateTime.MinValue). Apply model rule to primary UserItemDataDto and assert
  exact equality on Played, LastPlayedDate, PlaybackPositionTicks, and PlayedPercentage across
  GetUserDataDto AND DtoService.GetBaseItemDtos.
smallest_plausible_counterexample: >
  (Hypothetical) Primary has Position=5000 at t1; Alternate has Played=true, Position=0 at t2 > t1.
  DtoService.GetBaseItemDtos fails to invoke resumeData.ApplyTo and returns PlaybackPositionTicks=5000
  while GetUserDataDto returns 0.
positive_control: >
  Stubbing GetResumeUserDataBatch to return empty dictionary in DtoService must fail the batch
  DTO assertion when an alternate version is newer.
negative_control: >
  Single-version video or multi-version with only primary watched matches primary UserData directly;
  oracle accepts.
disconfirming_test: >
  Compare GetUserDataDto(P) vs DtoService.GetBaseItemDtos([P])[0].UserData across 200 generated
  multi-version playback histories.
exclusion_criteria: >
  Exclude items where GetAllVersions() order mutates non-deterministically between read and model
  snapshot, or where RunTimeTicks <= 0 when testing PlayedPercentage.
reproduction: >
  Extend VersionResumeDataTests to drive DtoService.GetBaseItemDtos alongside GetUserDataDto on
  generated multi-version fixtures.
results: []
review: pending
```

### `PROP-08` — HLS VOD Equal-Length Main Playlist Timeline & `#EXTINF` Runtime Conservation

```yaml
id: PROP-08
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media streaming timeline & playlist arithmetic conservation
provenance:
  independent_origins:
    - RESEARCHER-03-P01 (DeepSeek deepseek-v4-pro)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 incorporated two critic-openai-b corrections:
    (1) Explicitly excluded `#EXT-X-MAP` init URI (`actualSegmentLengthTicks=0`) from segment
        counting/summation by parsing only media segment URIs immediately following `#EXTINF` lines;
    (2) Strengthened oracle to verify `#EXTINF` duration consistency with `actualSegmentLengthTicks`
        and narrowed throw-domain exclusion to actual code guard (`desiredSegmentLengthMs == 0 || totalRuntimeTicks == 0`).
source_evidence:
  - src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs :: CreateMainPlaylist (L34-110), ComputeEqualLengthSegments (L188-213)
  - tests/Jellyfin.MediaEncoding.Hls.Tests/Playlist/DynamicHlsPlaylistGeneratorTests.cs (L63-75)
expectation: >
  When DynamicHlsPlaylistGenerator.CreateMainPlaylist takes the equal-length fallback path
  (!IsRemuxingVideo || MediaSourceId == null || !TryExtractKeyframes) for positive
  totalRuntimeTicks and positive desiredSegmentLengthMs (for both `.ts` and `.mp4` containers):
  (1) Every media segment entry (i.e., URI immediately following an `#EXTINF:` line, excluding
  any `#EXT-X-MAP` init line) has strictly positive `actualSegmentLengthTicks`;
  (2) The sum of `actualSegmentLengthTicks` across all media segments equals `totalRuntimeTicks`
  exactly (zero tick drift);
  (3) For segment index i, `runtimeTicks` equals the cumulative sum of preceding segments'
  `actualSegmentLengthTicks`, and the `#EXTINF` duration matches `actualSegmentLengthTicks / 1e7`
  within HLS formatting tolerance (<= 1e-6 s);
  (4) The media segment count equals `ComputeEqualLengthSegments(desiredSegmentLengthMs, totalRuntimeTicks).Length`.
basis: documented
alternative: >
  HLS `#EXTINF` decimal formatting rounds to fixed decimal places (which is allowed within 1e-6 s),
  whereas query-string integer ticks (`runtimeTicks`, `actualSegmentLengthTicks`) are exact integer
  arithmetic and must conserve totalRuntimeTicks with zero drift.
priority_and_reason: >
  High (6/6). Segment tick drift causes seeking offsets, audio/video desync, premature playback
  termination, or infinite buffering on the final segment across all HLS clients.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  DynamicHlsPlaylistGenerator with positive TotalRuntimeTicks (1 tick .. 24 hours), positive
  desiredSegmentLengthMs (100ms .. 60000ms), and equal-length trigger satisfied.
generator: >
  Generate tuples (totalRuntimeTicks, desiredSegmentLengthMs, segmentContainer in {"ts", "mp4"},
  equalLengthBranch in {notRemuxing, nullMediaSourceId, keyframeExtractionFalse}), including
  exact multiples, off-by-1 tick remainders, very short runtimes (< 1 segment), and 10+ hour streams.
input_partitions:
  - "Exact multiple: totalRuntimeTicks % (desiredSegmentLengthMs * 10000) == 0 (ts and mp4)"
  - "Tiny trailing remainder: +1 tick and +1ms past an exact segment boundary"
  - "Runtime shorter than 1 segment length (single segment)"
  - "fMP4 container (.mp4) emitting #EXT-X-MAP with runtimeTicks=0&actualSegmentLengthTicks=0"
  - "Zero invalid-input partition: desiredSegmentLengthMs == 0 or totalRuntimeTicks == 0 (expect exception)"
trigger_evidence: >
  Parsed M3U8 playlist contains `#EXT-X-ENDLIST` (VOD), `>= 1` `#EXTINF` lines, and was generated
  via the equal-length branch (confirmed by parameters).
oracle: >
  Independent M3U8 parser extracting ONLY (`#EXTINF` duration, next-line URI query params
  `runtimeTicks` and `actualSegmentLengthTicks`) pairs, ignoring `#EXT-X-MAP`.
  Assert:
  - sum(actualSegmentLengthTicks) == totalRuntimeTicks (exact);
  - all actualSegmentLengthTicks > 0;
  - runtimeTicks[i] == sum_{j < i} actualSegmentLengthTicks[j];
  - abs(extinfSeconds[i] - actualSegmentLengthTicks[i] / 10_000_000.0) <= 1e-6;
  - segment count == expected independent integer ceiling/floor formula.
smallest_plausible_counterexample: >
  (Hypothetical) totalRuntimeTicks = 60_000_001 (6s + 1 tick), desiredSegmentLengthMs = 6000 ->
  rounding drops the 1-tick remainder so sum(actualSegmentLengthTicks) == 60_000_000 != 60_000_001,
  or `#EXTINF` emits wrong seconds while query params look right.
positive_control: >
  Mutant truncating the final partial segment or emitting wrong `#EXTINF` duration while keeping
  query params intact must be caught.
negative_control: >
  fMP4 VOD playlist with `#EXT-X-MAP` line (0 ticks) + valid equal-length `#EXTINF` segments
  summing to totalRuntimeTicks must be accepted.
disconfirming_test: >
  Run 500 generated (runtimeTicks, segmentLengthMs, container) triples across `.ts` and `.mp4`
  and verify exact tick conservation and `#EXTINF` agreement.
exclusion_criteria: >
  Exclude live/non-VOD streams without totalRuntimeTicks and exclude non-positive inputs outside
  the documented zero-throw partition.
reproduction: >
  Direct property test against DynamicHlsPlaylistGenerator.CreateMainPlaylist in
  Jellyfin.MediaEncoding.Hls.Tests.
results: []
review: pending
```

### `PROP-09` — Plugin Image Serving Path Confinement (Traversal, Sibling-Prefix & Symlink Escape)

```yaml
id: PROP-09
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security / filesystem confinement for plugin-supplied relative image paths
provenance:
  independent_origins:
    - RESEARCHER-05-P02 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated critic-deepseek's security strengthening: current code AND the rev 1 oracle
    only checked lexical Path.GetFullPath().StartsWith(pluginDir + sep) without resolving symlinks.
    Rev 2 requires canonical link-target confinement (ResolveLinkTarget) as a distinct security
    partition so symlink escapes are explicitly detected rather than falsely passed.
source_evidence:
  - Jellyfin.Api/Controllers/PluginsController.cs :: GetPluginImage (L217-258) — uses Path.TrimEndingDirectorySeparator, Path.GetFullPath(imagePath, pluginPath), and StartsWith(pluginPath + Path.DirectorySeparatorChar) without symlink resolution
  - tests/Jellyfin.Api.Tests/Controllers/PluginsControllerTests.cs — tests traversal and sibling-prefix rejection
expectation: >
  When a plugin manifest supplies a filesystem ImagePath (not an embedded ImageResourceName),
  GET /Plugins/{pluginId}/{version}/Image MUST serve bytes ONLY IF:
  (1) The lexical canonical path resolves strictly inside the plugin's own directory (rejecting
      `..` traversal, absolute paths, and sibling-prefix directories like `PluginA_secret/img.png`),
  (2) The final symlink-resolved target path (if any path component is a symlink) ALSO resolves
      strictly inside the plugin's real directory (never serving bytes from outside the plugin root),
  (3) The target file exists (otherwise 404 NotFound).
basis: documented
alternative: >
  A platform operator might intentionally symlink a shared assets directory into a plugin folder,
  in which case symlink-following could be argued as intentional; however, third-party plugin
  manifests are untrusted relative to host secrets (`/etc/passwd`, `system.xml`, `jellyfin.db`),
  making real-path confinement a high-value security property (with symlink partition logged distinctly).
priority_and_reason: >
  High (6/6). Arbitrary file read via plugin manifest path traversal or symlink escape exposes
  credentials, database files, and host secrets.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  Temp filesystem containing plugin dir `/tmp/.../plugins/PluginA`, sibling dir
  `/tmp/.../plugins/PluginA_evil/secret.png`, outside secret file `/tmp/.../secret.txt`, and
  PluginsController wired to fake IPlugin with controllable Path and ImagePath.
generator: >
  Generate ImagePath strings across partitions: valid nested relative (`img/logo.png`), `..`
  traversal (`../PluginA_evil/secret.png`, `../../secret.txt`), sibling-prefix attacks, absolute
  paths (`/tmp/.../secret.txt`), symlink inside `PluginA/link.png -> /tmp/.../secret.txt`,
  missing files, and mixed path separators.
input_partitions:
  - "Valid regular file inside PluginA (must return 200 with exact file bytes)"
  - "Relative traversal (../secret.txt) and absolute path (must return 404)"
  - "Sibling directory prefix collision (../PluginA_evil/secret.png) (must return 404)"
  - "Symlink inside PluginA pointing to outside secret.txt (must NOT return outside bytes)"
  - "Non-existent path inside PluginA (must return 404)"
trigger_evidence: >
  Plugin lookup matched (pluginId, version), ImageResourceName was null, and GetPluginImage
  executed the filesystem ImagePath branch.
oracle: >
  Independent realpath (`os.path.realpath` / `FileInfo.ResolveLinkTarget(returnFinalTarget: true)`)
  check comparing final resolved target against `realpath(plugin.Path) + sep`.
  - If outside or missing: HTTP MUST be 404 and response body MUST NOT contain outside sentinel bytes.
  - If inside and regular file exists: HTTP MUST be 200 with exact file bytes.
smallest_plausible_counterexample: >
  (Hypothetical) Plugin directory `/plugins/PluginA` contains symlink `logo.png -> /config/system.xml`.
  `Path.GetFullPath("logo.png", "/plugins/PluginA")` equals `/plugins/PluginA/logo.png`, passing
  `StartsWith("/plugins/PluginA/")` and serving `system.xml` bytes with HTTP 200.
positive_control: >
  Current PluginsController serving bytes of a symlinked outside file (or a mutant dropping
  `+ Path.DirectorySeparatorChar` serving sibling dir) must be caught.
negative_control: >
  Regular file `/plugins/PluginA/assets/logo.png` returns HTTP 200 with exact bytes; traversal
  `../PluginA_evil/secret.png` returns 404; oracle accepts.
disconfirming_test: >
  Place symlink `logo.png -> outside_secret.txt` inside `PluginA`, invoke GetPluginImage, and check
  whether HTTP 200 returns `outside_secret.txt` bytes.
exclusion_criteria: >
  Exclude plugins using embedded `ImageResourceName` (separate code path) and exclude Windows-only
  short-name quirks when running on Linux.
reproduction: >
  Extend PluginsControllerTests with temp directory fixture including regular files, sibling-prefix
  dir, and symlink to an external sentinel file.
results: []
review: pending
```

### `PROP-10` — Backup Creation Fail-Fast Guard During Active Library Scans

```yaml
id: PROP-10
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Operational safety / cross-component guard between LibraryManager and BackupService
provenance:
  independent_origins:
    - RESEARCHER-05-P04 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 tightened oracle per critic-deepseek to assert zero filesystem side effects (including
    no creation of BackupPath directory if absent, not merely no zip file creation) and zero calls
    to RunScheduledOptimisation.
source_evidence:
  - Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs :: CreateBackupAsync (L269-277) — checks _libraryManager.IsScanRunning before RunScheduledOptimisation, free-space checks, Directory.CreateDirectory, or File.OpenWrite
expectation: >
  Whenever ILibraryManager.IsScanRunning is true at the start of BackupService.CreateBackupAsync,
  the call MUST fail fast with InvalidOperationException before executing any database optimization
  (RunScheduledOptimisation), creating BackupPath, creating/opening any backup archive file, or
  mutating server state.
basis: documented
alternative: >
  None for the synchronous entry check; racing scan start *after* the initial check passes is a
  separate concurrency window excluded from this fail-fast guard property.
priority_and_reason: >
  High (6/6). Creating a full-system backup concurrently with a library scan risks inconsistent
  metadata/DB snapshots and SQLite lock contention; verifying zero pre-guard side effects ensures
  failed backup attempts leave no partial/corrupt archives or unintended DB optimizations.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  BackupService wired to mock ILibraryManager with IsScanRunning = true, instrumented
  IJellyfinDatabaseProvider, and a nonexistent (or empty) temp BackupPath directory.
generator: >
  Vary BackupOptionsDto combinations (Database/Metadata/Subtitles/Trickplay all true/false subsets)
  paired with BackupPath state in {nonexistent_dir, empty_dir, dir_with_prior_backups}.
input_partitions:
  - "IsScanRunning == true, BackupPath does not exist yet"
  - "IsScanRunning == true, BackupPath exists with prior backups (prior files must remain untouched)"
  - "Control: IsScanRunning == false -> backup creation proceeds normally"
trigger_evidence: >
  ILibraryManager.IsScanRunning getter was observed returning true and CreateBackupAsync threw
  InvalidOperationException.
oracle: >
  Assert:
  - CreateBackupAsync throws InvalidOperationException;
  - RunScheduledOptimisation call count == 0;
  - Directory listing / existence of BackupPath is identical before and after (if absent, stays absent;
    if present, exact file set and hashes unchanged; zero new `.zip` or temp files).
smallest_plausible_counterexample: >
  (Hypothetical) CreateBackupAsync creates BackupPath or invokes RunScheduledOptimisation or opens
  an empty `jellyfin_backup_*.zip` before checking IsScanRunning, leaving a 0-byte orphan archive
  after throwing InvalidOperationException.
positive_control: >
  Reordering Directory.CreateDirectory or RunScheduledOptimisation above the IsScanRunning check
  must be caught immediately.
negative_control: >
  IsScanRunning == false creates a valid backup archive with manifest.json; oracle accepts.
disconfirming_test: >
  Run CreateBackupAsync with IsScanRunning == true across all 16 BackupOptionsDto flag combinations
  and verify 0 filesystem/DB side effects.
exclusion_criteria: >
  Exclude trials where IsScanRunning flips from false to true mid-backup (separate race window).
reproduction: >
  Unit/integration test in BackupServiceTests using a nonexistent temp BackupPath and mocked
  ILibraryManager.IsScanRunning = true.
results: []
review: pending
```

### `PROP-11` — Manual Box-Set Collection Ordered-Set Semantics & Reload Persistence

```yaml
id: PROP-11
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Stateful set-membership durability for manual BoxSet collections
provenance:
  independent_origins:
    - RESEARCHER-02-P05 (OpenAI gpt-5.5-2026-04-23)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated critic-deepseek's strengthening: required fresh repository reload after
    mutations (not only inspecting in-memory LinkedChildren) and cleanly separated no-op remove
    event firing as an explicit documented nuance rather than a false failure.
source_evidence:
  - Emby.Server.Implementations/Collections/CollectionManager.cs :: CreateCollectionAsync, AddToCollectionAsync, RemoveFromCollectionAsync, CollapseItemsWithinBoxSets (L158-392)
  - Jellyfin.Api/Controllers/CollectionController.cs :: CreateCollection, AddToCollection, RemoveFromCollection (L49-110)
expectation: >
  Manual BoxSet collection membership behaves as an insertion-ordered set of item IDs that survives
  repository persistence and reload:
  (1) Adding IDs already in the collection is idempotent (no duplicate LinkedChildren persisted);
  (2) Adding multiple new IDs (including duplicates within the same request) appends only the
      not-yet-linked IDs in first-occurrence request order;
  (3) Removing present IDs deletes exactly those IDs while preserving remaining order; removing
      absent IDs leaves persisted membership unchanged;
  (4) Public AddToCollectionAsync fires ItemsAddedToCollection ONLY when >= 1 new item was added
      (whereas CreateCollectionAsync initial add passes fireEvent: false and fires no add event).
basis: documented
alternative: >
  RemoveFromCollectionAsync currently fires ItemsRemovedFromCollection (with empty list) and calls
  UpdateToRepositoryAsync even when all requested IDs are absent; this side-effect nuance is
  excluded from the membership oracle and tracked as a product question.
priority_and_reason: >
  High (6/6). Collections drive library grouping (`CollapseItemsWithinBoxSets`) and user curation;
  duplicate links or lost membership after reload corrupt library browsing.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Fresh SQLite repository + CollectionManager + pool of 5..10 persisted media items.
generator: >
  Generate stateful action sequences over {CreateCollection(ids), AddToCollection(col, ids_with_dups),
  RemoveFromCollection(col, ids_present_and_absent), ReloadCollection(col)}.
input_partitions:
  - "Add duplicate of existing item (idempotent, no ItemsAddedToCollection event)"
  - "Add batch [A, B, A, C] where A already exists (appends [B, C] only)"
  - "Remove absent IDs only (membership unchanged after reload)"
  - "Remove subset then re-add removed ID (appends at end)"
  - "Reload from SQLite after each mutation"
trigger_evidence: >
  At least one duplicate add, one multi-item add, one absent remove, and one full repository
  reload executed in the sequence.
oracle: >
  Independent Python/C# ordered-set model `M`:
  - After every mutation AND after fresh repository reload of the BoxSet, persisted
    `LinkedChildren.Select(c => c.ItemId)` MUST equal `M` exactly (element identity, multiplicity=1,
    and insertion order).
  - Public AddToCollectionAsync event count increments iff `M_after != M_before`.
smallest_plausible_counterexample: >
  (Hypothetical) Add [A, B], then Add [B, C] -> reload from SQLite yields [A, B, B, C] (duplicate
  link persisted) or drops A.
positive_control: >
  Mutant that omits deduplication in AddToCollectionAsync or drops SortOrder on reload must fail.
negative_control: >
  Create [A], Add [A, B], Remove [X], Reload -> persisted order is [A, B] and 1 add event fired;
  oracle accepts.
disconfirming_test: >
  Run 200 random Create/Add/Remove/Reload sequences of length 15 and assert exact equality between
  reloaded SQLite LinkedChildren and the ordered-set model.
exclusion_criteria: >
  Exclude concurrent collection edits and exclude automatic metadata-provider box-set mutations.
reproduction: >
  Stateful test against CollectionManager + SQLite BaseItemRepository with fresh reload checks.
stateful_sequence:
  initial_model: "ordered_set M = []"
  guarded_transitions:
    - "Add(xs): for x in xs: if x not in M: M.append(x)"
    - "Remove(xs): M = [m for m in M if m not in xs]"
    - "Reload(): DB LinkedChildren == M"
  reset: "Fresh SQLite DB per trial."
  first_observation_point: "After each mutation and immediately after fresh repository reload."
results: []
review: pending
```

### `PROP-12` — Backup Restore & Manifest Lookup Strict Path Confinement Under `BackupPath`

```yaml
id: PROP-12
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security / path confinement on administrative backup restore and manifest endpoints
provenance:
  independent_origins:
    - RESEARCHER-05-P01 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 added platform-parameterized path-separator handling and explicit capture of the exact
    path string passed to IBackupService.ScheduleRestoreAndRestartServer / GetBackupManifest per
    critic-deepseek, plus flagged nested-subdirectory backup support as an open product question.
source_evidence:
  - Jellyfin.Api/Controllers/BackupController.cs :: StartRestoreBackup (L57-71), GetBackup (L119-126), SanitizePath — applies Path.GetFileName(Path.GetFullPath(path)) and recombines with IApplicationPaths.BackupPath before File.Exists check
expectation: >
  For any caller-supplied path string P submitted to POST /Backup/Restore or GET /Backup/Manifest,
  BackupController MUST strictly confine filesystem access and any path forwarded to IBackupService
  to `Path.Combine(BackupPath, Path.GetFileName(Path.GetFullPath(P)))`. Traversal payloads (`../`),
  absolute paths outside BackupPath, and nonexistent basenames MUST return 404 NotFound and NEVER
  invoke ScheduleRestoreAndRestartServer or GetBackupManifest with a path outside BackupPath.
basis: documented
alternative: >
  If administrators expect nested subdirectories inside BackupPath (e.g., `BackupPath/2026/a.zip`)
  to be restorable by relative path, basename flattening intentionally rejects them (returns 404);
  nested subdirectory support is tracked separately in Open Product Questions.
priority_and_reason: >
  High (6/6). Restore extracts zip contents into live server config/data; failing to confine paths
  enables arbitrary zip restore from attacker-writable media/upload paths.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Temp BackupPath containing `valid.zip` and `subdir/nested.zip`, plus an outside file
  `/tmp/.../outside.zip`; BackupController wired to spy IBackupService recording exact arguments.
generator: >
  Generate path strings: `valid.zip`, `../outside.zip`, `/tmp/.../outside.zip`,
  `subdir/nested.zip`, `../backup/valid.zip`, empty/whitespace, trailing slash, null-byte/control chars.
input_partitions:
  - "Direct valid basename inside BackupPath (204 / 200, exact sanitized path passed to IBackupService)"
  - "Relative traversal and absolute path to existing outside.zip (404, 0 calls to IBackupService)"
  - "Traversal whose basename collides with existing BackupPath/valid.zip (must pass BackupPath/valid.zip, NEVER outside path)"
  - "Nested existing file subdir/nested.zip (404 under basename-flattening rule)"
trigger_evidence: >
  Both target files (`outside.zip` and `BackupPath/valid.zip`) exist on disk before request; HTTP
  status and exact IBackupService captured argument recorded.
oracle: >
  For every request:
  - Captured argument to IBackupService (if called) MUST start with `BackupPath + sep` and have
    `Path.GetDirectoryName(arg) == BackupPath`.
  - Requests referencing an outside file whose basename does NOT exist in BackupPath MUST return
    404 and record 0 IBackupService invocations.
smallest_plausible_counterexample: >
  (Hypothetical) POST /Backup/Restore {"Path": "../outside.zip"} bypasses basename stripping and
  calls ScheduleRestoreAndRestartServer("/tmp/.../outside.zip").
positive_control: >
  Mutant replacing SanitizePath with raw `Path.Combine(BackupPath, path)` must be caught on
  `/tmp/.../outside.zip` and `../outside.zip`.
negative_control: >
  POST /Backup/Restore {"Path": "valid.zip"} returns 204 and forwards `BackupPath/valid.zip`; oracle accepts.
disconfirming_test: >
  Fuzz 200 path strings against BackupController with existing outside sentinel archives and assert
  0 calls with paths outside BackupPath.
exclusion_criteria: >
  Exclude OS-specific invalid path characters rejected by model binding before entering controller.
reproduction: >
  Unit test on BackupController with temp BackupPath, outside sentinel zip, and spy IBackupService.
results: []
review: pending
```

### `PROP-13` — Branding Configuration Update Preserves Unexposed Fields (`SplashscreenLocation`)

```yaml
id: PROP-13
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: API DTO partial-update contract & configuration preservation
provenance:
  independent_origins:
    - RESEARCHER-05-P03 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 broadened invariant per critic-deepseek to all fields present on BrandingOptions that
    are omitted from BrandingOptionsDto (currently SplashscreenLocation) and noted the open
    product question around SplashscreenEnabled=false behavior.
source_evidence:
  - Jellyfin.Api/Controllers/ConfigurationController.cs :: UpdateBrandingConfiguration (POST /System/Configuration/Branding, L128-143)
  - MediaBrowser.Model/Branding/BrandingOptions.cs & Jellyfin.Api/Models/ConfigurationDtos/BrandingOptionsDto.cs
expectation: >
  When an administrator posts any valid BrandingOptionsDto to POST /System/Configuration/Branding,
  the exposed fields (LoginDisclaimer, CustomCss, SplashscreenEnabled) MUST update to match the
  request while ALL server-side BrandingOptions fields omitted from BrandingOptionsDto (specifically
  SplashscreenLocation) MUST be preserved verbatim across save and reload.
basis: documented
alternative: >
  A product could intentionally clear SplashscreenLocation when SplashscreenEnabled transitions to
  false; however, the current controller explicitly copies only the three DTO properties onto the
  existing BrandingOptions instance specifically to preserve SplashscreenLocation.
priority_and_reason: >
  High (6/6). Replacing BrandingOptions wholesale with a freshly instantiated DTO-mapped object
  would silently wipe custom splashscreen paths whenever an admin edits CustomCss or LoginDisclaimer.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Initialized ConfigurationController + IConfigurationManager with non-empty SplashscreenLocation
  persisted in branding configuration.
generator: >
  Generate arbitrary BrandingOptionsDto payloads (empty/long/Unicode LoginDisclaimer & CustomCss,
  SplashscreenEnabled in {true, false}) across varied existing SplashscreenLocation strings.
input_partitions:
  - "SplashscreenEnabled remains true while CustomCss/LoginDisclaimer change"
  - "SplashscreenEnabled toggles true -> false -> true (verify SplashscreenLocation survives round-trip)"
  - "Empty/null CustomCss and LoginDisclaimer updates"
trigger_evidence: >
  POST /System/Configuration/Branding returned 204 and SaveConfiguration("branding", ...) was called.
oracle: >
  Read persisted BrandingOptions directly from configuration store after POST:
  - Exposed fields MUST equal posted DTO values;
  - SplashscreenLocation (and any other non-DTO property) MUST equal pre-POST value verbatim.
smallest_plausible_counterexample: >
  (Hypothetical) Server has SplashscreenLocation="/config/splash.png". Admin posts CustomCss="body{}"
  -> controller constructs new BrandingOptions() from DTO -> SplashscreenLocation overwritten to "".
positive_control: >
  Mutant replacing existing BrandingOptions with `new BrandingOptions { ... }` from DTO must fail.
negative_control: >
  Mutating only the 3 DTO fields on loaded BrandingOptions preserves SplashscreenLocation; oracle accepts.
disconfirming_test: >
  Post 50 generated BrandingOptionsDto updates including SplashscreenEnabled=false and read back
  BrandingOptions from disk/configuration manager.
exclusion_criteria: >
  Exclude explicit splashscreen deletion endpoints (DELETE /Branding/Splashscreen).
reproduction: >
  Unit/integration test invoking POST /System/Configuration/Branding and inspecting persisted
  branding.xml / IConfigurationManager.GetConfiguration("branding").
results: []
review: pending
```

### `PROP-14` — Backup Creation Bounded-Progress Resilience Against Localized Corrupt Database Rows

```yaml
id: PROP-14
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Fault tolerance & bounded-progress termination in full-system backup export
provenance:
  independent_origins:
    - RESEARCHER-05-P05 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated critic-deepseek's critical liveness finding: BackupService catches
    MoveNextAsync exceptions and executes `continue` with NO retry/stuck-cursor guard. Added
    mandatory bounded_progress deadline and narrowed the corrupt-row partition to single-throw
    advancing rows vs perpetually-throwing cursors (the latter testing whether backup hangs).
source_evidence:
  - Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs :: CreateBackupAsync / table export loop (L322-376, L383-402) — catches exceptions from MoveNextAsync, logs, and `continue`s; rethrows JSON serialization errors
  - tests/Jellyfin.Server.Implementations.Tests/FullSystemBackup/BackupServiceTests.cs :: CreateBackupAsync_WithCorruptKeyframeDataRow_SkipsRowAndCompletesBackup
expectation: >
  During BackupService.CreateBackupAsync:
  (1) Recoverable Single-Row Corruption: When an advancing table async enumerator throws on
  MoveNextAsync for a localized corrupt row and subsequently advances to remaining healthy rows
  (or end-of-table), backup creation MUST skip and log the corrupt row, complete within a strict
  bounded deadline, and emit a valid JSON array containing ALL healthy rows from that table.
  (2) Non-Advancing / Persistent Cursor Fault (Liveness): If MoveNextAsync throws repeatedly on
  the same cursor position without advancing, backup creation MUST terminate (either by aborting
  the table or failing cleanly) within the bounded deadline rather than spinning infinitely.
basis: documented
alternative: >
  EF Core / SQLite data readers may advance past a row whose column-value materialization throws
  (e.g., invalid UTF-8 / corrupt KeyframeData); however, if a provider exception leaves the cursor
  unadvanced, an unbounded `while (true) { try { MoveNextAsync } catch { continue; } }` loop hangs
  forever, which cannot be legitimate behavior.
priority_and_reason: >
  High (6/6). Backups are most needed precisely when a database has minor localized corruption;
  failing to skip corrupt rows blocks backups, while an unguarded `continue` loop risks an infinite hang.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, fault-injection]
preconditions: >
  BackupService with controlled SQLite / IAsyncEnumerable table source injecting localized
  MoveNextAsync failures at chosen row indices.
generator: >
  Generate table sequences of 1..20 healthy rows with 1..3 injected MoveNextAsync faults at
  positions {first, middle, last}, plus a dedicated liveness partition where MoveNextAsync throws
  repeatedly without advancing (bounded to max 100 throws or 5s deadline).
input_partitions:
  - "Corrupt row at index 0 followed by healthy rows (advancing)"
  - "Corrupt row in middle between healthy rows (advancing)"
  - "Corrupt row at end followed by end-of-sequence (advancing)"
  - "Non-advancing persistent MoveNextAsync throw (liveness/infinite-loop probe)"
  - "Serialization exception (explicitly excluded / expected to rethrow per code)"
trigger_evidence: >
  Injected MoveNextAsync exception count >= 1 recorded and logged by BackupService; wall-clock
  completion or deadline expiry recorded.
oracle: >
  - For advancing corrupt-row partitions: CreateBackupAsync completes before deadline, resulting
    zip entry parses as valid JSON array, and deserialized healthy row set equals exact set of
    non-corrupt input rows.
  - For persistent non-advancing partition: CreateBackupAsync must terminate (return or throw)
    before deadline; hitting deadline with unbounded MoveNextAsync retries is a VIOLATION (hang).
smallest_plausible_counterexample: >
  (Hypothetical) An async enumerator throws DbException on every MoveNextAsync without advancing ->
  BackupService's `catch { continue; }` spins forever, hanging the backup task indefinitely.
positive_control: >
  Remove the catch block (fails advancing corrupt-row partition) OR run persistent non-advancing
  fault (catches infinite loop).
negative_control: >
  Healthy table with 0 faults exports all rows into valid JSON array; advancing single-fault row
  exports all N-1 healthy rows; oracle accepts.
disconfirming_test: >
  Run both (a) advancing 1-corrupt-row fixture and (b) perpetually-throwing IAsyncEnumerable
  fixture with a 5-second timeout against CreateBackupAsync.
exclusion_criteria: >
  Exclude JSON serialization exceptions (intentionally rethrown by code) and scan-running errors.
reproduction: >
  Extend BackupServiceTests with deterministic fault-injecting IAsyncEnumerable fixtures under a
  5-second CancellationToken / stopwatch deadline.
bounded_progress:
  clock: "In-process Stopwatch (UTC monotonic)."
  start: "Invocation of BackupService.CreateBackupAsync."
  deadline: "5 seconds (or 100 consecutive MoveNextAsync exceptions on one table)."
  cancellation: "Normal completion or thrown exception cancels deadline."
  timeout_verdict: "VIOLATION (unbounded spin / livelock in corrupt-row catch loop)."
results: []
review: pending
```

### `PROP-15` — Full-System Backup Restore All-or-Nothing Atomicity Under Invalid Archives & Faults

```yaml
id: PROP-15
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Partial-failure atomicity, crash/ENOSPC durability & disaster recovery
provenance:
  independent_origins:
    - RESEARCHER-06-P02 (Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 refined per critic-openai-b: prioritized the deterministic file-before-validation and
    non-transactional DB purge/load atomicity defect; acknowledged that current code allows optional
    omitted table JSON files (so oracle checks whole S_live vs S_backup state across all seeded
    tables); softened the pooled PRAGMA foreign_keys clause to a secondary runtime probe.
source_evidence:
  - Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs :: RestoreBackupAsync (L89-249) — extracts Config/Data/Root with overwrite:true (L146-155) BEFORE verifying Database/HistoryRow.json (L159-172), then deletes/re-inserts __EFMigrationsHistory, calls PurgeDatabase, and saves tables without a wrapping DB transaction, swallowing dbContext.Add exceptions (L233-241)
  - src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs :: PurgeDatabase (L404-420) — runs `PRAGMA foreign_keys = OFF; DELETE ...; PRAGMA foreign_keys = ON;` outside a transaction
  - Jellyfin.Server/Program.cs :: StartServer (L199-211)
expectation: >
  Given a healthy initialized Jellyfin server with live state S_live (Config XML, Data/playlists,
  populated jellyfin.db) and a restore archive A targeting distinct state S_backup, when
  RestoreBackupAsync fails due to (a) missing/corrupt Database/HistoryRow.json, (b) corrupt JSON
  or entity failure in a Database/*.json table, (c) ENOSPC mid-restore, or (d) SIGKILL mid-restore:
  The resulting on-disk server state MUST be all-or-nothing — either purely S_live (uncorrupted
  and bootable) OR purely S_backup (if commit completed) — NEVER a hybrid state where Config/Data
  was overwritten with S_backup while jellyfin.db was purged empty or left half-written.
  Secondary probe: After any mid-PurgeDatabase failure, pooled SQLite connections must still report
  `PRAGMA foreign_keys = 1`.
basis: inferred
alternative: >
  A developer may consider `--restore-archive` a best-effort admin operation assuming valid
  archives and ample disk space. Even so, overwriting live `system.xml` and Data BEFORE checking
  that `Database/HistoryRow.json` even exists in the zip—and purging the entire DB outside a
  transaction—turns routine corrupt-archive errors into irreversible destruction of a live server.
priority_and_reason: >
  High (5/6). Destructive data loss on a disaster-recovery path; the missing-HistoryRow witness is
  100% deterministic with zero concurrency or timing complexity.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [fault-injection, nixos-chaos-lab]
preconditions: >
  Disposable Jellyfin fixture with distinct S_live ("LiveServer", user "live_admin", seeded items)
  and a valid archive A_good from distinct S_backup ("BackupServer", user "backup_admin").
generator: >
  Mutate A_good into failure archives + fault points:
  (1) delete Database/HistoryRow.json while keeping manifest.Options.Database=true and Config/system.xml;
  (2) truncate Database/BaseItems.json mid-array;
  (3) ENOSPC on data/config mount during extraction or SaveChangesAsync;
  (4) SIGKILL between Config extraction / PurgeDatabase and final commit.
input_partitions:
  - "Valid manifest (Database=true) + valid Config/Data, missing Database/HistoryRow.json (deterministic)"
  - "Valid HistoryRow + Users.json, truncated/corrupt BaseItems.json (deterministic)"
  - "Valid A_good under ENOSPC mid-restore"
  - "Valid A_good under SIGKILL after PurgeDatabase and before commit"
  - "Matched clean control: unmodified A_good on ample disk space (must reach pure S_backup)"
trigger_evidence: >
  RestoreBackupAsync began processing archive A and hit the injected error/signal after
  CopyDirectory or PurgeDatabase started; clean control logs "Restored Jellyfin system".
oracle: >
  Independent offline inspector comparing Config XML hashes, Data files, and full SQLite dumps
  (Users, BaseItems, UserData, __EFMigrationsHistory, PRAGMA integrity_check, PRAGMA foreign_key_check).
  - On failed/interrupted restore: disk state MUST match S_live completely OR S_backup completely;
    any hybrid (e.g., ServerName=="BackupServer" with Users empty or still "live_admin") is VIOLATION.
  - On clean control: disk state and booted API match S_backup with empty PRAGMA foreign_key_check.
smallest_plausible_counterexample: >
  (Hypothetical) Archive has valid manifest.json (Database=true) and Config/system.xml
  (ServerName="BackupServer"), but Database/HistoryRow.json is deleted. RestoreBackupAsync
  overwrites live system.xml first via CopyDirectory, then throws InvalidOperationException on
  missing HistoryRow. Live server now has BackupServer config paired with LiveServer DB (or 0-row
  purged DB if failure occurs after PurgeDatabase).
positive_control: >
  Unpatched RestoreBackupAsync given A_missing_history or truncated BaseItems.json must be caught
  with hybrid Config/DB state.
negative_control: >
  Staged restore (validate archive + restore into temp DB/dirs + atomic swap) leaves S_live 100%
  untouched on error and S_backup 100% intact on A_good; oracle accepts.
intervention: >
  Deterministic archive mutations + controlled ENOSPC / SIGKILL injection inside NixOS disposable
  guest, paired with matched clean restore of A_good.
disconfirming_test: >
  Run `--restore-archive` with A_missing_history against S_live and inspect `system.xml` ServerName
  and `sqlite3 jellyfin.db` immediately after exit.
exclusion_criteria: >
  Exclude archives rejected before any disk mutation (missing manifest.json, incompatible
  BackupEngineVersion).
reproduction: >
  Disposable NixOS/Linux fixture; capture A_good from S_backup; delete Database/HistoryRow.json;
  invoke `jellyfin --restore-archive mutated.zip` on S_live; compare system.xml and jellyfin.db.
results: []
review: pending
```

### `PROP-16` — Failed Migration Rollback Completeness in SQLite WAL Mode

```yaml
id: PROP-16
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Upgrade rollback durability & SQLite WAL lifecycle safety
provenance:
  independent_origins:
    - RESEARCHER-06-P03 (Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 refined per critic-openai-b: oracle focuses strictly on post-failure logical DB equality
    with D_pre (after process exit AND after a subsequent open/restart) rather than flagging log
    messages alone, and requires trigger evidence that at least one migration actually dirtied
    SQLite WAL before failure.
source_evidence:
  - Jellyfin.Server/Migrations/JellyfinMigrationService.cs :: PrepareSystemForMigration (L410-496), MigrateStepAsync (L253-357) — holds `await using (dbContext)` across the catch block, invoking RestoreBackupFast BEFORE dbContext is disposed
  - src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs :: RestoreBackupFast (L316-354), TryRetireWriteAheadLog (L346-384), RunShutdownTask (L140-169) — refuses restore silently if `-wal` exists, while Program.StartServer finally always runs RunShutdownTask (`PRAGMA wal_checkpoint(TRUNCATE)`)
  - Jellyfin.Server/Program.cs :: StartServer (L211-290)
expectation: >
  Given a SQLite WAL-mode jellyfin.db in pre-migration state D_pre with a pending migration batch
  that triggers a pre-migration backup (MigrationBackupFast), when a migration fails AFTER earlier
  DDL/DML writes have already dirtied jellyfin.db (in CoreInitialisation or AppInitialisation):
  Once StartServer exits, the logical state of jellyfin.db (schema DDL, `__EFMigrationsHistory`,
  and table rows after WAL replay/checkpoint) MUST equal D_pre completely with `PRAGMA integrity_check == ok`.
  RestoreBackupFast MUST NOT silently skip rollback due to Jellyfin's own undisposed dbContext or
  service connections while Program.StartServer's finally RunShutdownTask checkpoints the failed
  migration WAL permanently into jellyfin.db.
basis: documented
alternative: >
  RestoreBackupFast intentionally refuses to overwrite jellyfin.db while a live `-wal` exists to
  prevent corrupt WAL replay against an older main DB file, logging manual recovery instructions.
  However, because MigrateStepAsync itself holds the undisposed dbContext blocking WAL retirement
  and StartServer immediately checkpoints the dirty WAL in `finally`, automatic rollback fails
  precisely when needed most.
priority_and_reason: >
  High (5/6). Failed version upgrades leave users with half-migrated schemas that crash every
  subsequent startup retry unless manually rescued from SQLiteBackups/.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [fault-injection, nixos-chaos-lab]
preconditions: >
  WAL-mode jellyfin.db fixture D_pre with >= 2 pending migrations (or CoreInitialisation +
  AppInitialisation pending batch) where PrepareSystemForMigration creates a JellyfinDb backup.
generator: >
  Generate failing multi-step migration batches:
  (1) M1 commits to WAL in CoreInitialisation, M2 throws while MigrateStepAsync holds dbContext;
  (2) CoreInitialisation commits M1, appHost.InitializeServices opens connections, AppInitialisation
      migration M2 throws;
  (3) Matched clean control: M1 + M2 succeed without fault.
input_partitions:
  - "Two CoreInitialisation migrations: M1 commits to WAL, M2 throws"
  - "CoreInitialisation M1 commits + AppInitialisation M2 throws (services hold active connections)"
  - "Matched clean control: M1 + M2 both succeed (all pending migrations applied, backup cleaned)"
trigger_evidence: >
  Backup file created in DataPath/SQLiteBackups/; >= 1 WAL write committed before M2 threw;
  MigrateStepAsync entered catch rollback and invoked RestoreBackupFast.
oracle: >
  Independent `sqlite3 jellyfin.db .dump` (schema + __EFMigrationsHistory + all rows) and
  `PRAGMA integrity_check` executed after StartServer exits AND after a clean SQLite reopen.
  - On failed batch: logical dump MUST equal D_pre (zero half-applied migrations in
    __EFMigrationsHistory); any persisted M1 changes constitute a VIOLATION.
  - On clean control: dump equals expected D_post and temporary SQLiteBackup removed.
smallest_plausible_counterexample: >
  (Hypothetical) M1 applies in WAL mode; M2 throws inside MigrateStepAsync while dbContext is still
  open; RestoreBackupFast sees jellyfin.db-wal present, logs Critical and returns without restoring;
  StartServer finally runs `PRAGMA wal_checkpoint(TRUNCATE)` committing M1 permanently into
  jellyfin.db. Post-failure dump contains M1 != D_pre.
positive_control: >
  Failing M2 after M1 dirties WAL on current code must be caught with M1 persisting in
  __EFMigrationsHistory.
negative_control: >
  Disposing all DB contexts/pools before retiring WAL and restoring backup atomically yields
  post-failure dump == D_pre; oracle accepts.
intervention: >
  Deterministic fault injected in second migration step inside disposable NixOS guest, paired with
  matched clean upgrade control on identical D_pre snapshot.
disconfirming_test: >
  Run failing two-step WAL migration batch on D_pre and diff `sqlite3 jellyfin.db .dump` before vs after.
exclusion_criteria: >
  Exclude trials where no pre-migration DB backup was requested or where failure occurred before
  any write modified jellyfin.db/WAL.
reproduction: >
  Disposable guest with WAL-mode D_pre fixture; run startup with failing step 2; capture logs and
  diff pre/post SQLite dumps.
results: []
review: pending
```

### `PROP-17` — Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` LRU Cache Isolation

```yaml
id: PROP-17
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Concurrency race & cross-user privacy/state leakage via cache-key collision
provenance:
  independent_origins:
    - RESEARCHER-06-P04 (Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 adopted critic-openai-b's two-phase design: (1) deterministic cache-isolation probe
    confirming GET /Users/{u2}/Items exercises GetUserDataBatch and `_cache`, and (2) concurrent
    POST /Users/New schedule exploration asserting strict InternalId uniqueness in SQLite.
source_evidence:
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: CreateUserInternalAsync (L317-330), CreateUserAsync (L343-363) — computes `max(InternalId) + 1` with no lock or serializable transaction
  - src/Jellyfin.Database/Jellyfin.Database.Implementations/ModelConfiguration/UserConfiguration.cs :: Configure (L13-57) — unique indexes on Username/NormalizedUsername, NO unique index on InternalId
  - Emby.Server.Implementations/Library/UserDataManager.cs :: GetCacheKey (L363-366), SaveUserData (L96-99), GetUserDataBatch (L204-217, L255-256) — keys FastConcurrentLru `_cache` solely by `internalUserId + "-" + itemId`
  - Jellyfin.Server.Implementations/Extensions/ServiceCollectionExtensions.cs (L100) — default `DatabaseLockingBehaviorTypes.NoLock`
expectation: >
  Given a running Jellyfin server with seeded item I and admin caller:
  (1) Concurrent Creation Uniqueness: When k >= 2 concurrent POST /Users/New requests create users
  with distinct valid usernames, every committed user row MUST have a strictly unique `InternalId`
  in SQLite (partial failure with clean contention error is permitted; duplicate `InternalId` is NEVER permitted).
  (2) Cross-User UserData Isolation: Writing UserData (Played, IsFavorite, PlaybackPositionTicks)
  for created user U_a on item I MUST NEVER leak into any other user U_b's read of item I via
  `UserDataManager.GetUserDataBatch` / `GET /Users/{U_b}/Items` (warm cache).
basis: documented
alternative: >
  Transient contention errors on one of two concurrent user-creation requests are acceptable if no
  duplicate InternalId is committed; there is NO legitimate explanation for two users sharing an
  InternalId or leaking each other's watch history/favorites via `_cache`.
priority_and_reason: >
  High (5/6). Permanent silent DB corruption that causes persistent cross-user watch-history and
  favorite leakage across server restarts until manual SQLite repair.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [rewindvm, hegel]
preconditions: >
  Running Jellyfin server (default NoLock SQLite) with 1 admin and 1 seeded Movie item I.
generator: >
  Release k in {2, 4, 8} barrier-synchronized concurrent POST /Users/New requests with distinct
  usernames (including after a prior user deletion); then have U_0 mark item I favorite + played
  + PositionTicks=600_000_000 and query GET /Users/{U_j}/Items for every other created user U_j.
input_partitions:
  - "k = 2 concurrent POST /Users/New on fresh 1-user DB"
  - "k = 4..8 concurrent POST /Users/New bursts (repeated across schedule forks)"
  - "Concurrent creation after deleting a prior user (max+1 with gap)"
  - "Sequential baseline control: k = 2 sequential creations (must yield distinct InternalIds & zero leak)"
trigger_evidence: >
  Client intervals of >= 2 successful (HTTP 200) POST /Users/New calls overlap (max(start) < min(end)),
  SaveUserData for U_0 returned 200, and GET /Users/{U_j}/Items returned item I via GetUserDataBatch
  while server cache remained warm.
oracle: >
  (1) SQLite query `SELECT InternalId, COUNT(*) FROM Users GROUP BY InternalId HAVING COUNT(*) > 1;`
      MUST return 0 rows.
  (2) Every U_j (j != 0) reading item I via GET /Users/{U_j}/Items MUST observe Played == false,
      IsFavorite == false, PlaybackPositionTicks == 0.
smallest_plausible_counterexample: >
  (Hypothetical) Concurrent POST /Users/New for "alice" and "bob" both read max(InternalId)=1 and
  commit InternalId=2. Alice marks Movie M Favorite=true, Position=600_000_000 -> cached under
  "2-<M.Id>". Bob calls GET /Users/{bobId}/Items -> GetUserDataBatch returns Alice's cache entry.
positive_control: >
  Directly seeding two users with identical InternalId=2 in a probe confirms GetUserDataBatch leaks
  Alice's state to Bob (validating the cache-leak observation point).
negative_control: >
  Sequential creation yields InternalId=2 and 3; Bob observes default unplayed UserData; oracle accepts.
disconfirming_test: >
  Run 200 barrier bursts (or RewindVM single-vCPU schedule forks interleaving MaxAsync before
  SaveChangesAsync) and verify 0 duplicate InternalIds in SQLite.
exclusion_criteria: >
  Exclude trials with < 2 successful distinct creations or non-overlapping request intervals.
reproduction: >
  Disposable Jellyfin fixture + RewindVM schedule forking (or multi-client barrier burst) +
  direct sqlite3 InternalId check and Alice-write / Bob-read probe.
schedule_variation:
  permitted_outcomes: "All k succeed with distinct InternalIds, or subset succeeds with distinct InternalIds and others fail cleanly with contention error."
  overlap_witness: "Overlapping wall-clock intervals [start_i, end_i]; in RewindVM, two threads passing CreateUserInternalAsync MaxAsync before either commits."
  replay_conditions: "Fresh DB fixture per run; deterministic single-vCPU replay via RewindVM."
results: []
review: pending
```

### `PROP-18` — SyncPlay `WaitingGroupState` Rejection Retention & Exit Broadcast Consistency

```yaml
id: PROP-18
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Collaborative state-machine integrity & broadcast consistency in SyncPlay
provenance:
  independent_origins:
    - RESEARCHER-04-P01 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 incorporated critic-openai-a's nuance: relaxed the playback-command broadcast requirement
    to allow the documented ReadyGroupRequest optimization where `Unpause` is sent to
    `AllExceptCurrentSession` when the triggering client is already playing, while preserving the
    two sharp bug-exposing invariants (no silent Waiting->Idle drop on rejected navigation; no
    silent Waiting->Paused exit with zero Pause/StateUpdate when InitialState == Idle).
source_evidence:
  - Emby.Server.Implementations/SyncPlay/Group.cs :: CreateGroup, SessionLeave, HandleRequest, SetPlayQueue, HandleGroupWaitTimeout
  - MediaBrowser.Controller/SyncPlay/GroupStates/WaitingGroupState.cs :: SessionLeaving (L97-129), PlayGroupRequest (L132-169), SetPlaylistItemGroupRequest (L172-208), ReadyGroupRequest (L408-576), NextItemGroupRequest (L579-623), PreviousItemGroupRequest (L626-670)
  - tests/Jellyfin.Server.Implementations.Tests/SyncPlay/WaitingGroupStateTests.cs :: SessionJoined_GroupWasPaused_TimeoutLeavesTheGroupPaused
expectation: >
  Given a SyncPlay group with >= 1 active participant currently in GroupStateType.Waiting and
  holding a non-empty play queue:
  (1) Rejection Retention: Submitting a rejected or no-op navigation/queue request while already in
  Waiting (NextItem at end of queue under RepeatNone, PreviousItem at index 0 under RepeatNone,
  SetPlaylistItem for unknown Guid, or PlayGroupRequest denied by library access) MUST keep the
  group in Waiting with unchanged queue and buffering barrier — NEVER silently dropping to Idle.
  (2) Exit Broadcast Consistency: Whenever the group leaves Waiting into target state S in
  {Playing, Paused} with remaining participants R != empty (including when Waiting was entered from
  Idle and ResumePlaying became false via PauseGroupRequest), every participant in R MUST receive
  a SyncPlayStateUpdate matching S, and every participant not already locally in S MUST receive
  the corresponding playback command (Pause for Paused; Unpause for Playing, allowing
  AllExceptCurrentSession when the triggering Ready client is already playing).
basis: documented
alternative: >
  Clients could attempt periodic polling of GroupInfoDto to recover from missed state updates;
  however, WaitingGroupStateTests explicitly asserts SyncPlayStateUpdate(Paused) broadcast on
  leaving Waiting, and Group.cs defines Idle as "no media is playing and clients should be idle",
  contradicting silent Waiting->Idle drops on no-op NextItem.
priority_and_reason: >
  High (5/6). Silent Waiting->Idle or unbroadcast Waiting->Paused transitions permanently wedge
  collaborative SyncPlay rooms into stalled buffering spinners or desynchronized states.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [hegel, bombadil]
preconditions: >
  SyncPlay Group / SyncPlayManager harness (pattern of WaitingGroupStateTests.GroupHarness) with
  2+ sessions and mock ISessionManager recording all SendSyncPlayCommand and SendSyncPlayGroupUpdate calls.
generator: >
  Stateful histories using classical swarm testing over SyncPlay actions (omitting Stop/Unpause in
  swarm subsets to spend deeper steps inside Waiting): {Play(valid|denied), SetPlaylistItem(valid|invalid),
  NextItem, PreviousItem, Pause, Unpause, Seek, Buffer, Ready, SetIgnoreWait, RemoveFromPlaylist,
  SessionLeave, GroupWaitTimeout}.
input_partitions:
  - "Idle -> Play([item1]) -> Waiting -> NextItem (at end, RepeatNone) while still Waiting"
  - "Idle -> Play([item1]) -> Waiting -> Pause (ResumePlaying=false) -> all Ready (InitialState == Idle)"
  - "Waiting with ResumePlaying=false -> sole buffering member leaves (SessionLeave)"
  - "Already Waiting -> SetPlaylistItem(unknown Guid) or denied PlayGroupRequest"
  - "Control: Playing -> Buffer -> Waiting (InitialState=Playing) -> Pause -> all Ready -> Paused broadcast"
trigger_evidence: >
  Pre-step Group.GetInfo().State == Waiting AND either (a) navigation/queue handler returned false
  while prevState == Waiting, or (b) post-step State transitioned Waiting -> {Playing, Paused} with |R| >= 1.
oracle: >
  Inspect Group.GetInfo().State, queue items/index, and per-session outbound messages emitted by
  the step:
  - On rejected/no-op navigation while Waiting: post-state MUST remain Waiting and queue unchanged.
  - On Waiting -> Paused (|R| >= 1): every r in R MUST receive SyncPlayStateUpdate(Paused) AND
    Pause command.
  - On Waiting -> Playing (|R| >= 1): every r in R MUST receive SyncPlayStateUpdate(Playing), and
    every r in R (except triggering session if Ready reported IsPlaying=true) MUST receive Unpause.
smallest_plausible_counterexample: >
  (Hypothetical) (a) Idle -> Play([item1]) -> Waiting -> NextItem -> PlayQueue.Next() returns false
  -> switch(prevState=Waiting) hits `_ => new IdleGroupState`, silently dropping group to Idle.
  (b) Idle -> Play([item1]) -> Pause -> Ready -> enters PausedGroupState skipping both
  `InitialState == Playing` and `InitialState == Paused` branches -> 0 StateUpdate / Pause messages.
positive_control: >
  Current WaitingGroupState on sequences (a) and (b) must be flagged on Idle drop and 0 messages.
negative_control: >
  Playing -> Buffer -> Waiting -> Pause -> all Ready emits Pause + StateUpdate(Paused) to all
  members; oracle accepts.
disconfirming_test: >
  Run sequences (a) and (b) directly in WaitingGroupStateTests.GroupHarness and inspect post-state
  and captured ISessionManager sends.
exclusion_criteria: >
  Exclude last-participant SessionLeave (group deleted), intentional StopGroupRequest, and
  RemoveFromPlaylist emptying the queue.
reproduction: >
  Unit/property harness extending WaitingGroupStateTests.GroupHarness under deterministic seed.
classical_swarm:
  feature_universe: [Play_valid, Play_denied, SetPlaylistItem_valid, SetPlaylistItem_invalid, NextItem, PreviousItem, Pause, Unpause, Stop, Seek, Buffer, Ready, IgnoreWait, RemoveFromPlaylist, SessionLeave, GroupWaitTimeout]
  mandatory_actions: [CreateGroup/SessionJoin, Play_valid (to reach Waiting), independent Group.GetInfo + message-log oracle]
  subset_policy: "Fair coin (p=0.5) per optional feature fixed per trial; omitting Stop and Unpause increases time spent in Waiting to reach nested Waiting transitions; compare against all-enabled baseline."
  baseline: "All 16 features enabled, 40 steps/trial."
  budget: "500 trials per arm, separate subset-RNG and step-RNG seeds."
results: []
review: pending
```

---

## 5. Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties (`PROP-19`–`PROP-32`)

### `PROP-19` — QuickConnect Single-Use / Bounded-Replay Redemption & Concurrent Authorization Atomicity

```yaml
id: PROP-19
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security & concurrency atomicity in QuickConnect secret lifecycle
provenance:
  independent_origins:
    - RESEARCHER-01-P01 (Anthropic claude-opus-5-5)
    - RESEARCHER-01-P02 (Anthropic claude-opus-5-5)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 merged QuickConnect replay and concurrent authorization under one domain workflow while
    incorporating critic-openai-a's two essential fixes:
    (1) Count Device rows per `(UserId, DeviceId)` (not bare `DeviceId`, since distinct users may
        legitimately share a DeviceId);
    (2) Always probe returned tokens against `/Users/Me` and explicitly distinguish one-time
        redemption vs idempotent same-token retry vs duplicate token minting.
source_evidence:
  - Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: AuthorizeRequest (L136-169) — lock-free check-then-act on `result.Authenticated` across `await _sessionManager.AuthenticateDirect`, writing `_authorizedSecrets[result.Secret]` last-writer-wins
  - Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: GetAuthorizedRequest (L173-184), ExpireRequests (L198-229) — reads `_authorizedSecrets.TryGetValue` without removing the secret; only expires after 10 min
  - Jellyfin.Api/Controllers/UserController.cs :: AuthenticateWithQuickConnect (L245-253)
  - Jellyfin.Api/Controllers/QuickConnectController.cs :: AuthorizeQuickConnect (L104-120), GetQuickConnectState (L77-85)
expectation: >
  For any pending QuickConnect code C with secret S:
  (1) Authorization Atomicity: When k >= 2 concurrent POST /QuickConnect/Authorize?code=C calls
  race (same user or different users, e.g., admin specifying userId=X vs user Y self), at most
  ONE call may invoke AuthenticateDirect and succeed; all competing calls MUST fail as already
  authorized, only the single winning user's identity may be bound to S, and at most one Device
  row may be created for `(WinnerUserId, DeviceId)`.
  (2) Redemption Replay Safety: Once S is redeemed via POST /Users/AuthenticateWithQuickConnect
  returning a live AccessToken T (verified via GET /Users/Me -> 200), a subsequent redemption of
  S MUST fail (404/401) rather than handing out a live token again (or, if product explicitly
  designates idempotent retry within 10 minutes, must NEVER mint a second token/Device row and
  must fail once expired).
basis: inferred
alternative: >
  For Part (2), idempotent redemption within the 10-minute window could be an intentional retry
  aid for flaky networks (tracked in Open Product Questions). For Part (1), there is no legitimate
  rationale for two concurrent Authorize calls on one code to both report success while silently
  racing last-writer-wins on which user the device logs into.
priority_and_reason: >
  High (5/6). Secret replay extends credential exposure window (especially when `/QuickConnect/Connect`
  passes secret in query strings); check-then-act authorization race lets timing decide which user
  account a device is logged into.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [hegel, rewindvm]
preconditions: >
  QuickConnect enabled; two authenticated callers (Admin A and User B); unauthenticated client C
  calling POST /QuickConnect/Initiate.
generator: >
  (a) Replay suite: Initiate -> Authorize -> Redeem(S) -> Redeem(S) at delta=0s and after expiry,
      probing every returned token with GET /Users/Me;
  (b) Concurrency suite: k in {2, 4} parallel Authorize(code=C) calls with user mixes {same user,
      Admin targeting X vs User B self}, followed by Redeem(S) and GET /Users/Me.
input_partitions:
  - "Initiate -> Authorize -> Redeem(S) -> immediate second Redeem(S) (same & different IP)"
  - "2..4 parallel Authorize(code=C) as Admin(userId=X) vs User B"
  - "2..4 parallel Authorize(code=C) as same user A"
  - "Serial control: Authorize -> Authorize (second fails with already authorized)"
trigger_evidence: >
  (a) First Redeem returned 200 with live token verified on GET /Users/Me before second Redeem;
  (b) >= 2 parallel Authorize calls overlapped in wall-clock time (or passed line 146 under barrier/delay).
oracle: >
  - Concurrency: count of successful Authorize calls == 1; AuthenticateDirect invocation count == 1;
    Redeemed token accepted by GET /Users/Me returning the exact single winning UserId; Device row
    count for `(WinnerUserId, DeviceId)` == 1.
  - Replay: second Redeem returns 404/401 (no live token); record explicitly if 200 returns same
    live token vs newly minted token.
smallest_plausible_counterexample: >
  (Hypothetical) (a) Initiate -> Authorize -> Redeem => 200 {Token:T}; second Redeem => 200 {Token:T}
  (live on /Users/Me). (b) Parallel Authorize(code) as User A and User B both pass `if (result.Authenticated)`
  before await completes, both return 200 true, and Redeem returns B's token while A's call claimed success.
positive_control: >
  (a) Current GetAuthorizedRequest using TryGetValue without removal returns 200 live token twice;
  (b) Fake ISessionManager.AuthenticateDirect with 200ms barrier causes lock-free AuthorizeRequest
      to invoke AuthenticateDirect twice.
negative_control: >
  Serial Authorize then Authorize rejects the second call; unknown secret on Redeem returns 404;
  oracle accepts.
disconfirming_test: >
  Run 200 parallel Authorize trials with a 200ms barrier in fake ISessionManager plus immediate
  double-Redeem probe against /Users/Me.
exclusion_criteria: >
  Exclude trials with no overlap witness in the concurrency suite, trials where QuickConnect is
  disabled, or trials exceeding the 10-minute expiry window.
reproduction: >
  QuickConnectManager unit harness with barrier-delayed fake ISessionManager (Part 1) +
  JellyfinApplicationFactory integration test (Part 2).
schedule_variation:
  permitted_outcomes: "Exactly 1 Authorize succeeds; others fail as already authorized; Redeem yields winner's valid token."
  overlap_witness: "Two AuthenticateDirect calls active concurrently for the same code (or overlapping HTTP intervals)."
  replay_conditions: "Deterministic barrier in fake ISessionManager or RewindVM single-vCPU schedule fork."
results: []
review: pending
```

### `PROP-20` — QuickConnect Token Issuance Policy Parity (Disabled User & Parental Schedule)

```yaml
id: PROP-20
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Policy enforcement parity across authentication entry points
provenance:
  independent_origins:
    - RESEARCHER-01-P03 (Anthropic claude-opus-5-5)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 narrowed per critic-openai-a: elevated Disabled-User QuickConnect token issuance as the
    primary invariant (remote-access parity is weaker because AuthorizeRequest lacks the initiating
    device's RemoteEndPoint), and made the "lift restriction and probe pre-minted token" check mandatory.
source_evidence:
  - 'Emby.Server.Implementations/Session/SessionManager.cs :: AuthenticateDirect / AuthenticateNewSessionInternal(enforcePassword: false) (L1711-1782) — skips UserManager.AuthenticateUser (IsDisabled, EnableRemoteAccess, IsParentalScheduleAllowed), checking only CanAccessDevice and MaxActiveSessions'
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: AuthenticateUser (L623-650)
  - Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: AuthorizeRequest (L154-161) — does not populate RemoteEndPoint
  - Emby.Server.Implementations/HttpServer/Security/AuthService.cs :: Authenticate (L21-41)
  - Jellyfin.Api/Auth/DefaultAuthorizationPolicy/DefaultAuthorizationHandler.cs (L41-94)
expectation: >
  (1) Disabled-User Guard (Primary): QuickConnect authorization (`POST /QuickConnect/Authorize?userId=U`)
  MUST NOT mint a persistent Device row or return an AccessToken for a user U with `IsDisabled == true`
  (where `AuthenticateByName` refuses login on disabled-user policy). In particular, no token
  pre-minted while U was disabled may silently become valid when an admin later re-enables U.
  (2) Parental-Schedule Guard (Secondary): QuickConnect authorization for a user U outside their
  permitted `AccessSchedules` MUST NOT mint a dormant token that activates without re-approval
  when the schedule window opens or works on `ValidateParentalSchedule=false` endpoints.
basis: inferred
alternative: >
  Because `AuthService.Authenticate` rejects disabled users on subsequent requests, minting a token
  while disabled might be viewed as harmless until the user is re-enabled. However, creating a
  persisted Device row, logging session activity, consuming a `MaxActiveSessions` slot, and
  activating an unapproved dormant token upon re-enablement violates login policy parity.
priority_and_reason: >
  High (5/6). Plain access-control parity gap reachable by routine admin approval of a QuickConnect
  code for a disabled or schedule-restricted child account.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 2, total: 5 }
recommended_skills: [hegel]
preconditions: >
  QuickConnect enabled; Admin A logged in; User U configured with IsDisabled=true (primary) or
  closed AccessSchedules (secondary); client C initiates QuickConnect.
generator: >
  For each policy restriction in {IsDisabled=true, AccessSchedules_closed, unrestricted_control}:
  first verify AuthenticateByName(U, correctPassword) fails on policy (proving restriction active),
  then Admin A authorizes QuickConnect for userId=U, client C redeems, then Admin lifts restriction
  and client C probes GET /Users/Me with redeemed token.
input_partitions:
  - "Disabled user (IsDisabled=true) -> Authorize -> Redeem -> re-enable U -> probe /Users/Me"
  - "Parental schedule closed -> Authorize -> Redeem -> open schedule -> probe /Users/Me"
  - "Unrestricted user control -> both AuthenticateByName and QuickConnect succeed"
trigger_evidence: >
  AuthenticateByName(U, validPassword) returned 401/403 with policy rejection BEFORE QuickConnect
  Authorize was invoked for U.
oracle: >
  Violation if QuickConnect Authorize returns true and creates a Device row / AccessToken for a
  disabled (or schedule-blocked) user, OR if that token returns HTTP 200 on GET /Users/Me once the
  restriction is later lifted without a new authorization.
smallest_plausible_counterexample: >
  (Hypothetical) U.IsDisabled=true -> AuthenticateByName fails -> Admin POST /QuickConnect/Authorize?code=c&userId=U
  returns true -> Redeem returns AccessToken T -> Admin sets U.IsDisabled=false -> GET /Users/Me
  with T returns HTTP 200 without re-authorization.
positive_control: >
  Current AuthenticateNewSessionInternal(enforcePassword:false) skipping AuthenticateUser must be
  flagged when Redeem yields a Device token that later works upon re-enabling U.
negative_control: >
  Unrestricted user U succeeds on both AuthenticateByName and QuickConnect; oracle accepts.
disconfirming_test: >
  Run the Disabled-User sequence end-to-end and verify whether Authorize rejects and 0 Device rows
  are created for U.
exclusion_criteria: >
  Exclude remote-access parity unless RemoteEndPoint is explicitly propagated on a documented path;
  exclude trials where AuthenticateByName did not fail first (restriction not active).
reproduction: >
  Integration test via JellyfinApplicationFactory configuring U via UpdateUserPolicy then running
  QuickConnect Initiate -> Authorize -> Redeem -> lift policy -> GET /Users/Me.
results: []
review: pending
```

### `PROP-21` — Administrator Survival Under Lockout Thresholds & Concurrent Admin Mutations

```yaml
id: PROP-21
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: System availability / anti-lockout invariants across login lockout & concurrent user admin APIs
provenance:
  independent_origins:
    - RESEARCHER-01-P05 (Anthropic claude-opus-5-5 — lockout disabling sole admin & counter double-increment)
    - RESEARCHER-06-P05 (Part 2, Google Gemini research subagent #2 — concurrent delete/demote of last two admins)
  peer_critique: critic-openai-a (OpenAI gpt-5.5) & critic-openai-b (OpenAI gpt-5.4)
  revision_notes: >
    Rev 2 unified the two independent admin-survival paths (failed-login lockout and concurrent
    delete/demote of last two admins) while cleanly distinguishing:
    (a) Concurrent admin delete/demote (strong documented invariant: 2/2);
    (b) Sole-admin failed-login lockout (product-decision nuance vs hardening, 1/2) plus separate
        exact sequential InvalidLoginAttemptCount counter check (double-increment bug in source).
source_evidence:
  - Jellyfin.Api/Controllers/UserController.cs :: UpdateUserPolicy (L417-452) — checks GetUsers().Count(IsAdministrator) == 1 and enabled-user count == 1 OUTSIDE any lock; enforces "Administrators cannot be disabled"
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: DeleteUserAsync (L388-408) — locks only per-user `_userLock.LockAsync(userId)` before checking last-admin CountAsync
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: UpdatePolicyAsync (L848-928) — locks only per-user `_userLock`, maps LoginAttemptsBeforeLockout 0 -> 3 and -1 -> null
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: AuthenticateUser lockout branch (L678-704) — sets IsDisabled=true with NO admin/last-admin guard AND increments InvalidLoginAttemptCount in-memory (saved via SaveChanges) AND again via ExecuteUpdate (+1 double-count)
expectation: >
  (1) Concurrent Admin Survival (Documented): Given exactly two enabled administrators A and B,
  any concurrent combination of DELETE /Users/{A|B} and POST /Users/{A|B}/Policy (IsAdministrator=false)
  MUST allow at most one to succeed so the committed SQLite database ALWAYS retains >= 1 enabled
  administrator (and >= 1 enabled user).
  (2) Lockout Availability & Counter Accuracy (Inferred): Sequential failed password attempts
  against the sole administrator (with LoginAttemptsBeforeLockout = k > 0) MUST NOT leave the
  system with zero enabled administrators (unless a documented CLI/recovery path is accepted), AND
  after m sequential non-concurrent failed logins (before reset), InvalidLoginAttemptCount MUST
  equal m (never m+1 from double-incrementing on the lockout attempt).
basis: inferred
alternative: >
  For Part (2), locking out admins after k failed passwords could be defended as brute-force
  hardening assuming operator DB/CLI recovery (flagged in Open Product Questions); however, the
  double-increment of InvalidLoginAttemptCount (m+1 after m failures) and Part (1) concurrent
  elimination of the last two administrators have no legitimate rationale.
priority_and_reason: >
  High (5/6). Permanent administrative lockout requiring raw SQLite surgery — triggered either by
  unauthenticated remote wrong passwords (Part 2) or concurrent admin edits (Part 1).
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 2, total: 5 }
recommended_skills: [hegel, rewindvm]
preconditions: >
  (a) For Part 1: 2 enabled admin users A, B and 0 other admins;
  (b) For Part 2: 1 sole enabled admin A with LoginAttemptsBeforeLockout = k in {1, 3, 5}, plus API
      key for independent observation.
generator: >
  (a) Concurrent barrier pairs: {DELETE A || DELETE B}, {Demote A || Demote B}, {DELETE A || Demote B};
  (b) Sequential wrong-password bursts of length m in {k-1, k, k+1} against sole admin A and against
      a non-admin control user U, interleaved with successful logins verifying reset to 0.
input_partitions:
  - "Concurrent DELETE A || DELETE B when A, B are the only admins"
  - "Concurrent Policy(A, IsAdmin=false) || Policy(B, IsAdmin=false)"
  - "Concurrent DELETE A || Policy(B, IsAdmin=false)"
  - "Sequential k bad passwords against sole admin A (LoginAttemptsBeforeLockout=3)"
  - "Control: sequential k bad passwords against non-admin U (must lock out, counter == k)"
  - "Control: admin with LoginAttemptsBeforeLockout = -1 (null -> never locks out)"
trigger_evidence: >
  Part 1: overlapping wall-clock intervals for both admin-removing requests with >= 1 returning 204.
  Part 2: k-th failed AuthenticateByName returns 401 and lockout log fires (or counter >= k).
oracle: >
  Independent SQLite / API-key observation after each step:
  - Part 1: COUNT(*) of enabled administrators in DB MUST be >= 1.
  - Part 2a: Enabled administrator count >= 1 (if lockout-protection policy holds).
  - Part 2b: After m sequential failures (no concurrency), `InvalidLoginAttemptCount == m` exactly.
smallest_plausible_counterexample: >
  (Hypothetical) (1) Concurrent Demote(A) || Demote(B) both see adminCount==2 outside any global
  lock and both commit IsAdministrator=false -> 0 admins left.
  (2) Sole admin with threshold=3 receives 3 wrong passwords -> IsDisabled=true (0 enabled admins)
      AND InvalidLoginAttemptCount reads 4 instead of 3.
positive_control: >
  Non-admin control with threshold=3 MUST disable after 3 wrong passwords (proving lockout fires);
  unpatched double-write counter produces 4 instead of 3.
negative_control: >
  Sequential DELETE A then DELETE B rejects B leaving 1 admin; admin with threshold -1 stays enabled;
  oracle accepts.
disconfirming_test: >
  Run 3 wrong passwords on sole admin (threshold 3) and inspect Policy.IsDisabled +
  InvalidLoginAttemptCount via API key; run 200 barrier pairs / RewindVM forks for Part 1.
exclusion_criteria: >
  Exclude custom IAuthenticationProvider plugins overriding password checks; exclude concurrent
  bad-login bursts from exact counter check (Part 2b is sequential).
reproduction: >
  Integration test with API key for Part 2; RewindVM / barrier harness for Part 1.
schedule_variation:
  permitted_outcomes: "For concurrent Part 1 pairs: {A succeeds & B fails}, {B succeeds & A fails}, or {both fail}. {both succeed} leaving 0 admins is FORBIDDEN."
  overlap_witness: "Overlapping wall-clock intervals [start, end] for both admin-removing requests."
  replay_conditions: "Fresh 2-admin DB per trial; RewindVM deterministic single-vCPU schedule forks."
results: []
review: pending
```

### `PROP-22` — Credential Change & Admin Password Reset Session/Token Revocation Consistency

```yaml
id: PROP-22
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security / session & token invalidation consistency across credential-mutation paths
provenance:
  independent_origins:
    - RESEARCHER-01-P07 (Anthropic claude-opus-5-5)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 incorporated critic-openai-a's two refinements:
    (1) Narrowed admin reset partition to non-admin target users (UserManager.ChangePassword
        intentionally throws when resetting an administrator to an empty password at L438-440);
    (2) Strengthened oracle to verify BOTH token rejection (401 on /Users/Me) AND Device row
        removal in SQLite/Devices table.
source_evidence:
  - Jellyfin.Api/Controllers/UserController.cs :: UpdateUserPassword (L270-319) — ResetPassword=true branch (L291-294) calls ResetPassword WITHOUT RevokeUserTokens, whereas normal password-change branch (L311-315) calls _sessionManager.RevokeUserTokens(user.Id, currentToken)
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: ResetPassword, ChangePassword (L419-449)
  - Emby.Server.Implementations/Session/SessionManager.cs :: RevokeUserTokens (L1862-1878)
expectation: >
  After any successful (HTTP 204) credential change or reset on POST /Users/Password for a
  non-admin user U (whether self password change, admin password change, or admin
  ResetPassword=true), every AccessToken issued for U prior to the change — except the caller's
  own token if U performed a self-change — MUST be rejected (HTTP 401) on subsequent authenticated
  requests AND its corresponding Device row MUST be removed from the Devices store.
basis: inferred
alternative: >
  An admin password reset (`ResetPassword=true`, setting an empty password so the user can set a
  new one) could intentionally preserve active sessions as a convenience; however, during account
  compromise incident response, admins routinely reset credentials expecting attacker tokens to be
  revoked immediately, matching the password-change, disable, and delete branches.
priority_and_reason: >
  High (5/6). Compromised tokens survive an admin password reset completely intact, leaving an
  attacker logged in indefinitely.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 2, total: 5 }
recommended_skills: [hegel]
preconditions: >
  Non-admin user U holding two live tokens T1 (DeviceId D1) and T2 (DeviceId D2, including
  QuickConnect-issued token partition); Admin A holding token T_admin.
generator: >
  Vary credential-mutation action in {U self-change using T1, Admin change U's password using T_admin,
  Admin ResetPassword=true for U using T_admin}; probe T1, T2, and Devices table before and after.
input_partitions:
  - "Self password change by U with T1 (control: T2 revoked -> 401 & deleted, T1 kept -> 200)"
  - "Admin password change for U (both T1 and T2 revoked -> 401 & deleted; T_admin kept)"
  - "Admin ResetPassword=true for non-admin U (both T1 and T2 probed -> suspected violation)"
  - "QuickConnect-issued token as T2 under Admin ResetPassword=true"
trigger_evidence: >
  POST /Users/Password returned HTTP 204 AND AuthenticateByName(U, oldPassword) now fails (401),
  proving credentials actually mutated.
oracle: >
  Probe every pre-existing token of U (excluding caller token on self-change) against GET /Users/Me
  AND inspect Devices table:
  - Every non-caller token of U MUST return HTTP 401;
  - Every non-caller Device row for U MUST be absent from Devices;
  - On self-change, caller token T1 MUST still return HTTP 200.
smallest_plausible_counterexample: >
  (Hypothetical) Non-admin U has live tokens T1, T2. Admin calls POST /Users/Password?userId=U
  {"ResetPassword": true} -> returns 204. GET /Users/Me with T1 and T2 both still return HTTP 200
  and both Device rows remain in SQLite.
positive_control: >
  Self-change partition MUST revoke T2 (401); if T2 stays 200 there, harness is broken.
negative_control: >
  Self-change preserves caller token T1 (200) while revoking T2 (401); oracle accepts.
disconfirming_test: >
  Run Admin ResetPassword=true for non-admin U holding tokens T1, T2, then probe /Users/Me and
  Devices table for T1 and T2.
exclusion_criteria: >
  Exclude admin target users on ResetPassword=true (empty admin password intentionally throws);
  exclude custom auth providers overriding ChangePassword.
reproduction: >
  Integration test logging U in on two distinct DeviceIds, executing POST /Users/Password with
  ResetPassword=true as Admin, and probing old tokens + Devices table.
results: []
review: pending
```

### `PROP-23` — WebSocket Lock-Safe Async Disposal, Outbound Send Serialization & Subscription Cleanup

```yaml
id: PROP-23
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time transport concurrency safety, async lock discipline & subscription leak prevention
provenance:
  independent_origins:
    - RESEARCHER-04-P06 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 refined per critic-openai-a: required a strict test double enforcing .NET's
    single-concurrent-SendAsync rule (so permissive fake sockets cannot mask violations), and
    relaxed abrupt-disconnect cleanup from "immediate zero entries" to "zero retained entries after
    one Stop or HandleMessages/cleanup sweep" (since BasePeriodicWebSocketListener prunes on send failure).
source_evidence:
  - Emby.Server.Implementations/Session/WebSocketController.cs :: DisposeAsync (L159-185) — holds ReaderWriterLockSlim.EnterWriteLock across `await socket.DisposeAsync().ConfigureAwait(false)`, risking SynchronizationLockException when resumed on another threadpool thread
  - 'Emby.Server.Implementations/Session/WebSocketController.cs :: SendMessage (L98-128) & Emby.Server.Implementations/HttpServer/WebSocketConnection.cs :: SendAsync (L95-112) — no per-socket send lock around `_socket.SendAsync`'
  - MediaBrowser.Controller/Net/BasePeriodicWebSocketListener.cs :: Start (L122-143), HandleMessages (L150-198), Stop (L247-259), DisposeConnection (L264-290) — Start appends duplicates without dedup; Stop removes only FirstOrDefault; HandleMessages uses Task.WhenAll concurrently
expectation: >
  Given an active WebSocket connection W attached to WebSocketController and subscribed to a
  BasePeriodicWebSocketListener:
  (1) Lock-Safe Async Disposal: `await controller.DisposeAsync()` when `socket.DisposeAsync()`
  yields asynchronously onto a different threadpool thread MUST complete cleanly without throwing
  `SynchronizationLockException`, releasing its lock and disposing W.
  (2) Concurrent Outbound Send Serialization: Concurrent outbound calls to W (e.g., KeepAlive +
  SyncPlayCommand + periodic listener push, or duplicate subscription ticks) MUST NEVER invoke
  overlapping `_socket.SendAsync(...)` calls violating .NET WebSocket's single-concurrent-send
  contract (`InvalidOperationException`).
  (3) Subscription Cleanup: After sending `StartType` k >= 1 times and then sending one `StopType`
  (or disconnecting W followed by one periodic HandleMessages sweep), W MUST receive zero further
  pushes and retain zero leaked entries in `_activeConnections`.
basis: documented
alternative: >
  Duplicate `StartType` messages without intervening `StopType` might be considered non-standard
  client behavior; however, concurrent sends from independent server producers (KeepAlive +
  Sessions push + SyncPlay) and async thread-hopping during `DisposeAsync` occur during completely
  normal well-behaved client operation.
priority_and_reason: >
  High (5/6). `SynchronizationLockException` on session shutdown corrupts `ReaderWriterLockSlim`
  state, while concurrent `SendAsync` aborts live WebSockets under routine load.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [rewindvm, hegel]
preconditions: >
  Deterministic fake `WebSocket` / `IWebSocketConnection` enforcing:
  (a) `DisposeAsync` yields across threads via `Task.Run`/`Task.Yield`;
  (b) `SendAsync` uses `Interlocked.CompareExchange` to throw `InvalidOperationException` immediately
      if two `SendAsync` calls overlap (matching .NET `ManagedWebSocket` semantics).
generator: >
  (1) DisposeAsync under thread-hopping fake socket across 100 trials;
  (2) Concurrent producers firing 2..6 overlapping SendMessage / KeepAlive / HandleMessages pushes;
  (3) Duplicate `StartType` (k in 1..4) -> single `StopType` -> trigger HandleMessages sweep;
  (4) Abrupt socket close -> trigger HandleMessages sweep -> inspect `_activeConnections`.
input_partitions:
  - "WebSocketController.DisposeAsync with thread-hopping socket.DisposeAsync()"
  - "2..4 concurrent SendMessage / WebSocketConnection.SendAsync calls on same open socket"
  - "Duplicate StartType x2 followed by single StopType, then periodic tick"
  - "Abrupt socket close without StopType followed by periodic tick"
trigger_evidence: >
  (1) Thread ID before `await socket.DisposeAsync()` differed from thread ID after resume;
  (2) >= 2 send producers entered SendAsync within overlapping intervals;
  (3) HandleMessages sweep executed after Stop/disconnect.
oracle: >
  - (1) `DisposeAsync()` completes with zero `SynchronizationLockException` and `socket.Disposed == true`.
  - (2) Strict fake WebSocket observes `MaxConcurrentSends == 1` (zero `InvalidOperationException`).
  - (3) After Stop or post-disconnect sweep, listener retains 0 active entries for W and sends 0 frames.
smallest_plausible_counterexample: >
  (Hypothetical) (a) `controller.DisposeAsync()` enters `_lock.EnterWriteLock()` on thread T1,
  awaits `socket.DisposeAsync().ConfigureAwait(false)`, resumes on thread T2, calls
  `_lock.ExitWriteLock()` -> throws `SynchronizationLockException`.
  (b) Two producers call `WebSocketConnection.SendAsync` concurrently -> second call enters
      `_socket.SendAsync` before first completes -> `InvalidOperationException` aborts socket.
positive_control: >
  Unpatched `WebSocketController.DisposeAsync` (holding ReaderWriterLockSlim across await) and
  unsynchronized `WebSocketConnection.SendAsync` must trigger exceptions on the strict fake socket.
negative_control: >
  Using `SemaphoreSlim` (or copying sockets out of the lock before awaiting) and serializing
  `SendAsync` with a per-connection `SemaphoreSlim(1,1)` passes all partitions; oracle accepts.
disconfirming_test: >
  Run the deterministic thread-hopping DisposeAsync test and barrier-overlapping SendAsync test
  against WebSocketController and WebSocketConnection.
exclusion_criteria: >
  Exclude real-network TCP reset flakes unrelated to concurrent SendAsync or lock ownership.
reproduction: >
  Unit/concurrency test with strict fake `System.Net.WebSockets.WebSocket` subclass enforcing
  single-concurrent-send and cross-thread DisposeAsync yield.
schedule_variation:
  permitted_outcomes: "All sends serialized in any valid linear order; DisposeAsync completes cleanly."
  overlap_witness: "Strict fake socket records concurrent entry attempt or thread-ID change across await."
  replay_conditions: "Deterministic via TaskCompletionSource barrier in fake socket (no timing flakes)."
results: []
review: pending
```

### `PROP-24` — Playlist Multiplicity, Order Persistence & Hidden-Child Preservation Under Filtered Moves

```yaml
id: PROP-24
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Shared playlist ordering, duplicate-entry durability & hidden-item integrity under visibility filtering
provenance:
  independent_origins:
    - RESEARCHER-02-P03 (OpenAI gpt-5.5-2026-04-23)
    - RESEARCHER-02-P04 (OpenAI gpt-5.5-2026-04-23)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 merged both playlist structural invariants and applied critic-deepseek's corrections:
    (1) Modeled resolved addable media items (excluding expandable Folder/MusicArtist/MusicGenre
        containers from raw-ID equality, testing expansion in its own partition);
    (2) Required DB persistence & reload check of `LinkedChildren` `(ParentId, SortOrder)`;
    (3) Separated unambiguous hidden-child preservation (never deleted/duplicated/reordered) from
        the product-question placement semantics of `newIndex` (visible projection vs full list).
source_evidence:
  - Emby.Server.Implementations/Playlists/PlaylistManager.cs :: AddToPlaylistInternal (L216-274), DetermineAdjustedIndex (L304-312), MoveItemAsync (L314-361), UpdatePlaylist (L604-638)
  - Jellyfin.Api/Controllers/PlaylistsController.cs :: MoveItem (L408-435), GetPlaylistItems (L513-567)
  - MediaBrowser.Controller/Playlists/Playlist.cs :: GetManageableItems (L159-170), IsVisible (L234-258)
  - src/Jellyfin.Database/Jellyfin.Database.Implementations/ModelConfiguration/LinkedChildConfiguration.cs — primary key `(ParentId, SortOrder)` enabling duplicates
  - tests/Jellyfin.Server.Implementations.Tests/Playlists/PlaylistManagerTests.cs (L8-39)
expectation: >
  (1) Ordered Multiset Durability: Adding or updating a playlist with resolved non-container media
  items (including repeated occurrences such as `[A, A, B, A]`) MUST preserve exact multiplicity
  and relative order across SQLite persistence (`LinkedChildren` `(ParentId, SortOrder)`), fresh
  reload, and paged reads (`GetPlaylistItems` across page boundaries).
  (2) Hidden-Child Preservation Under Shared Visibility-Filtered Moves: When a shared editor with
  `CanEdit=true` who can see only a subset of playlist entries invokes `MoveItemAsync(entryId, newIndex)`
  for a visible unique entry (`0 <= newIndex < visibleCount`), EVERY hidden entry MUST survive
  with exact multiplicity 1 and identical relative order among hidden entries (never dropped,
  duplicated, or reordered), AND the editor's post-move visible projection MUST match moving
  `entryId` to `newIndex` in the visible list.
basis: documented
alternative: >
  If product owners define `newIndex` as full-playlist index rather than visible-projection index,
  the visible-projection placement clause would change (tracked in Open Product Questions), while
  ordered-multiset persistence and hidden-child preservation remain indisputable invariants.
priority_and_reason: >
  High (5/6). Shared playlists with parental/library visibility restrictions and playlists with
  duplicate songs are everyday features; dropping hidden entries or silently collapsing duplicates
  on repository reload causes silent user data loss.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [hegel, bombadil]
preconditions: >
  SQLite-backed PlaylistManager + Playlist repository; pool of non-container media items (Audio/Video)
  labeled visible or hidden for shared editor U_edit, plus admin reader observing full LinkedChildren.
generator: >
  (a) Duplicate suite: sequences of Add(resolved_ids_with_dups), UpdateIds(seq), ReloadFromDb,
      ReadPaged(startIndex, limit);
  (b) Filtered-move suite: full playlists of length 3..12 with >= 1 hidden and >= 2 visible unique
      items (hidden before/between/after visible items), applying MoveItemAsync for visible entries
      and `newIndex in [0, visibleCount-1]`.
input_partitions:
  - "Add [A, A, B, A] -> persist -> reload from SQLite -> read across page size 2"
  - "Shared move with hidden entries before, between, and after visible items (e.g. [H1, V1, H2, V2, V3])"
  - "Move visible item to first (0), last (visibleCount-1), and no-op (oldVisibleIndex == newIndex)"
  - "Container expansion partition (separate): adding MusicArtist expands to resolved tracks"
trigger_evidence: >
  DB reload executed from fresh repository query; for moves, pre-move full sequence contained >= 1
  hidden item for U_edit and `MoveItemAsync` returned without exception.
oracle: >
  - Duplicate suite: reloaded SQLite `(ParentId, SortOrder) -> ChildId` sequence and concatenated
    paged `GetPlaylistItems` equal model list with exact multiplicity and order.
  - Filtered-move suite: admin-observed hidden subsequence `[x for x in post if isHidden(x)]` MUST
    equal `[x for x in pre if isHidden(x)]` exactly; U_edit's visible subsequence MUST equal
    independent visible-list move of `entryId` to `newIndex`.
smallest_plausible_counterexample: >
  (Hypothetical) (a) Add [A, A, B, A] -> reload returns [A, B] (duplicates collapsed on save).
  (b) Full playlist [H1, V1, H2, V2, V3]; U_edit moves V3 to visible index 0 -> H1 or H2 dropped
      or reordered to [H2, H1].
positive_control: >
  (a) Set-deduplicating playlist save fails [A, A, B, A];
  (b) Rebuilding LinkedChildren from `accessibleChildren` alone fails hidden preservation.
negative_control: >
  Playlist with all-visible distinct items [V1, V2, V3] moved to index 0 produces [V3, V1, V2];
  oracle accepts.
disconfirming_test: >
  Persist [A, A, B, A] to real SQLite via `UpdateToRepositoryAsync` and reload; run 100 generated
  filtered-move sequences and verify full-sequence hidden preservation.
exclusion_criteria: >
  Exclude duplicate ItemIds from MoveItem/RemoveItem (current `PlaylistItemId` uses non-unique
  `ItemId`); exclude `newIndex` out of `[0, visibleCount-1]` (bounds validation is separate).
reproduction: >
  PlaylistManager + real SQLite BaseItemRepository integration harness.
results: []
review: pending
```

### `PROP-25` — HLS Keyframe Segmentation Monotonicity, Matroska Zero-Duration Clamping & fMP4 `-1` Init Addressing

```yaml
id: PROP-25
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Media transcoding/remuxing pipeline invariants across Matroska extraction, HLS segmentation & fMP4 init serving
provenance:
  independent_origins:
    - RESEARCHER-03-P02 (DeepSeek deepseek-v4-pro)
    - RESEARCHER-03-P04 (DeepSeek deepseek-v4-pro)
    - RESEARCHER-03-P07 (DeepSeek deepseek-v4-pro)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 merged 03-P02, 03-P04, and 03-P07 per critic-openai-b with three crucial precision fixes:
    (1) Narrowed ComputeSegments positivity/strict-monotonicity domain to strictly increasing unique
        keyframes (duplicate keyframes are not rejected by KeyframeData);
    (2) Corrected exact effective-duration clamp formula to match source L157-160:
        `effectiveDuration = keyframeTicks.Count > 0 && TotalDuration < lastKeyframe ? lastKeyframe : TotalDuration`;
    (3) Made fMP4 `-1` init filename oracle platform-aware (Unix passes basename only to ffmpeg
        `-hls_fmp4_init_filename`, Windows passes full prefix path) and added independent greedy-cut simulation.
source_evidence:
  - src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs :: CreateMainPlaylist (L69-81 #EXT-X-MAP), ComputeSegments (L155-186)
  - src/Jellyfin.MediaEncoding.Keyframes/Matroska/MatroskaKeyframeExtractor.cs :: GetKeyframeData (L20-74), ScaleToTicks (L76-86)
  - Jellyfin.Api/Controllers/DynamicHlsController.cs :: GetDynamicSegment (L1452-1479), GetCommandLineArguments (L1600-1608), GetSegmentPath (L1916-1922)
  - tests/Jellyfin.MediaEncoding.Hls.Tests/Playlist/DynamicHlsPlaylistGeneratorTests.cs (L77-104)
expectation: >
  (1) Keyframe Segmentation & Clamping: For any positive desiredSegmentLengthMs and KeyframeData
  with strictly increasing unique non-negative KeyframeTicks (within non-overflow tick range),
  let `effectiveDuration = (KeyframeTicks.Count > 0 && TotalDuration < KeyframeTicks[^1]) ? KeyframeTicks[^1] : TotalDuration`.
  When `effectiveDuration > 0`, `ComputeSegments` MUST return a non-empty array of strictly positive
  segment lengths whose tick sum equals `effectiveDuration` exactly and whose cumulative cut points
  match the independent greedy cut simulation (`cut when keyframe >= desiredCutTime`).
  (2) Matroska Video-Track Scoping: `MatroskaKeyframeExtractor.GetKeyframeData` on a multi-track
  MKV (including missing/zero container `Duration`) MUST return ONLY video-track cue timestamps
  scaled by `timestampScale / 100` (excluding audio/subtitle cues), feeding cleanly into (1)'s clamp.
  (3) fMP4 `-1` Init Segment Parity: For `SegmentContainer == "mp4"`, the `#EXT-X-MAP:URI` emitted
  by `CreateMainPlaylist` MUST address segment `-1`, `GetDynamicSegment` MUST compute the `-1`
  init `segmentPath` BEFORE resetting `segmentId = 0`, and ffmpeg `-hls_fmp4_init_filename` MUST
  match that init filename (basename on Unix, full prefix path on Windows).
basis: documented
alternative: >
  Duplicate identical keyframes in malformed files are unvalidated by `KeyframeData` and may yield
  zero-length segments; therefore Part (1) explicitly scopes to strictly increasing unique keyframes
  (while duplicate keyframes are recorded as an open question/edge partition).
priority_and_reason: >
  High (5/6). Keyframe/fMP4 init mismatches break HLS video playback startup (404 on init.mp4)
  or cause frozen frames/unseekable timelines on MKVs lacking container duration headers.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [hegel]
preconditions: >
  Unit/property harness over DynamicHlsPlaylistGenerator, MatroskaKeyframeExtractor (with synthetic
  minimal EBML/MKV byte buffers), and DynamicHlsController.
generator: >
  (1) Strictly increasing non-negative keyframe tick arrays (empty, 1 element, dense, sparse) x
      TotalDuration in {0, < lastKeyframe, == lastKeyframe, > lastKeyframe} x desiredSegmentLengthMs;
  (2) Synthetic MKV fixtures with video + audio cues and missing/zero Duration;
  (3) fMP4 playlist + DynamicHlsController segment path & CLI argument capture.
input_partitions:
  - "Empty keyframes + positive TotalDuration -> single segment [TotalDuration]"
  - "Zero TotalDuration + non-empty video keyframes -> clamped to lastKeyframe, positive segments"
  - "Positive TotalDuration < lastKeyframe -> clamped to lastKeyframe"
  - "Multi-track MKV (video + audio cues, missing Duration) -> only video cues extracted"
  - "fMP4 #EXT-X-MAP URI vs GetSegmentPath(-1) vs -hls_fmp4_init_filename (Unix basename / Windows full)"
trigger_evidence: >
  Effective duration > 0 and branch reached (clamped vs unclamped; MKV parsed; fMP4 map emitted
  with init file not pre-existing on disk).
oracle: >
  (1) Independent greedy-cut reference implementation over (effectiveDuration, keyframes, desiredMs):
      exact array equality, all segments > 0, sum == effectiveDuration.
  (2) MKV output equals exact expected scaled video-only cue list.
  (3) Parsed `#EXT-X-MAP` URI resolves to segment `-1` matching `GetSegmentPath(..., -1)` basename
      and `-hls_fmp4_init_filename` argument (platform-aware).
smallest_plausible_counterexample: >
  (Hypothetical) (a) Zero-duration MKV with video cues [0, 5s, 10s] fails to clamp TotalDuration
  and returns empty segment array; (b) GetDynamicSegment resets `segmentId = 0` before calling
  `GetSegmentPath`, requesting `0.mp4` instead of `-1.mp4` init segment.
positive_control: >
  Mutant dropping the clamp at L157-160, leaking audio cues into keyframes, or swapping the order
  of `segmentId = 0` and `GetSegmentPath` must be caught.
negative_control: >
  Valid strictly increasing keyframes with TotalDuration >= lastKeyframe and matching `-1.mp4`
  init mapping passes; oracle accepts.
disconfirming_test: >
  Run 500 generated strictly-increasing KeyframeData cases + multi-track zero-duration MKV +
  fMP4 controller round-trip check; separately probe duplicate keyframes `[0, 6s, 6s, 10s]`.
exclusion_criteria: >
  Exclude unsorted or duplicate keyframes from Part (1) strict positivity; exclude synthetic
  timestampScale values overflowing `Int64`; exclude already-existing init files from CLI capture.
reproduction: >
  Property tests in Jellyfin.MediaEncoding.Hls.Tests and Jellyfin.Api.Tests.
results: []
review: pending
```

### `PROP-26` — Non-Admin User-Scope Enforcement Across `RequestHelpers.GetUserId` Controller Paths

```yaml
id: PROP-26
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Horizontal privilege-escalation prevention across user-scoped API endpoints
provenance:
  independent_origins:
    - RESEARCHER-05-P06 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated critic-deepseek's recommendation: split pure helper assertions from
    representative controller propagation checks (enumerating specific controllers like
    ItemsController, FilterController, UserLibraryController, SearchController) and narrowed to
    authenticated non-admin non-API-key users (excluding API-key Guid.Empty ambiguity).
source_evidence:
  - Jellyfin.Api/Helpers/RequestHelpers.cs :: GetUserId (L67-85) — throws SecurityException when a non-admin caller requests a userId differing from their authenticated claim
  - Jellyfin.Api/Controllers/ItemsController.cs, FilterController.cs, UserLibraryController.cs — callers flowing userId through RequestHelpers.GetUserId
  - tests/Jellyfin.Api.Tests/Helpers/RequestHelpersTests.cs
expectation: >
  For any authenticated non-administrator, non-API-key user U_self calling a user-scoped endpoint
  routed through RequestHelpers.GetUserId (specifically GET /Items, GET /Items/Filters,
  GET /Items/Filters2, GET /UserItems/{itemId}/UserData, GET /Search/Hints):
  (1) Supplying `userId == U_other` (where `U_other != U_self` and `U_other != Guid.Empty`) MUST
      fail with a security rejection (SecurityException / HTTP 403/401) and MUST NEVER invoke
      downstream query managers with `U_other`;
  (2) Supplying `userId == null`, `Guid.Empty`, or `U_self` MUST resolve strictly to `U_self`.
basis: documented
alternative: >
  API keys intentionally have unrestricted user scoping (including `Guid.Empty` for library-wide
  queries) and are explicitly excluded; administrators may legitimately target any `userId`.
priority_and_reason: >
  Important baseline security invariant (6/6 rubric; placed in Tier 3 because RequestHelpersTests
  already covers the helper directly, while controller-level wiring still warrants differential audit).
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Controller integration/unit harness for enumerated endpoints with non-admin principal U_self,
  distinct user U_other, and admin principal U_admin (control).
generator: >
  Cross-product of {enumerated controllers} x {userId in {null, Guid.Empty, U_self, U_other}} x
  {caller in {U_self (non-admin), U_admin (control)}}.
input_partitions:
  - "Non-admin U_self passes userId = U_other (must reject; downstream manager never receives U_other)"
  - "Non-admin U_self passes userId = null or Guid.Empty (resolves to U_self)"
  - "Admin U_admin passes userId = U_other (control: allowed, downstream receives U_other)"
trigger_evidence: >
  Authenticated non-admin principal entered controller action with requested userId = U_other.
oracle: >
  For U_self + U_other: action throws SecurityException (or returns 401/403) AND spy/mock
  downstream manager records 0 calls containing U_other. For U_self + null/empty/U_self: downstream
  receives exactly U_self.
smallest_plausible_counterexample: >
  (Hypothetical) A controller accepts `[FromQuery] Guid? userId` and passes `userId ?? Guid.Empty`
  directly to `ILibraryManager` instead of `RequestHelpers.GetUserId(User, userId)`, allowing
  non-admin U_self to read U_other's watched items and filters.
positive_control: >
  Bypassing GetUserId in a controller action must be caught when downstream spy receives U_other.
negative_control: >
  Admin requesting U_other succeeds; non-admin requesting own ID succeeds; oracle accepts.
disconfirming_test: >
  Execute the controller matrix for all enumerated endpoints with U_self targeting U_other.
exclusion_criteria: >
  Exclude API-key principals (unrestricted by design) and endpoints intentionally documented as
  public/anonymous (e.g., `/Users/Public`).
reproduction: >
  Controller unit tests + JellyfinApplicationFactory integration test scanning enumerated routes.
results: []
review: pending
```

### `PROP-27` — Parental-Control SQL Query Filter vs Independent Visibility Table Leak-Prevention Agreement

```yaml
id: PROP-27
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Parental-control safety & SQL-vs-domain visibility equivalence
provenance:
  independent_origins:
    - RESEARCHER-01-P06 (Anthropic claude-opus-5-5)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 narrowed per critic-openai-a: elevated a hand-coded independent visibility table over
    reusing production `BaseItem.IsParentalAllowed` (avoiding shared-bug blindness in `GetCleanValue`
    and rating lookups); narrowed primary rule to leak prevention on recursive unpaginated library
    queries without search scoring, treating completeness/over-blocking as a secondary check.
source_evidence:
  - 'Jellyfin.Api/Controllers/ItemsController.cs :: GetItems (L591-629) — fetches via folder.GetItems then converts with `GetBaseItemDtos(skipVisibilityCheck: true)`, relying entirely on SQL filtering'
  - MediaBrowser.Controller/Entities/InternalItemsQuery.cs :: SetUser (L525-550)
  - Jellyfin.Server.Implementations/Item/BaseItemRepository.QueryBuilding.cs :: ApplyParentalRestrictions (L587-646) — filters on persisted InheritedParentalRatingValue / UnratedType and GetCleanValue tags
  - MediaBrowser.Controller/Entities/BaseItem.cs :: IsParentalAllowed, IsVisibleViaTags (L1898-2031)
  - src/Jellyfin.Extensions/StringExtensions.cs :: GetCleanValue (L159-176)
expectation: >
  Given a restricted non-admin user U (with MaxParentalRating, BlockedTags, AllowedTags, and/or
  BlockUnratedItems) querying `GET /Items?recursive=true` (unpaginated, no searchTerm) over a
  seeded library of media items:
  (1) Zero Restricted Leaks (Primary): Every returned non-folder, non-Person media item MUST be
  permitted by an independent hand-coded parental visibility table for U's policy — including
  immediately after an item's OfficialRating/CustomRating or tags are edited via the API
  (testing stale `InheritedParentalRatingValue` leaks) and across punctuation/diacritic tag
  variants (`"Horror!"`, `"Gewalt-ä"`).
  (2) Differential Agreement (Secondary): Flag any disagreement between SQL `GetItems` and
  in-memory `BaseItem.IsParentalAllowed(U, false)` outside documented exceptions.
basis: inferred
alternative: >
  Persisted `InheritedParentalRatingValue` may legitimately lag behind raw DB edits until a
  refresh, though API metadata updates (`POST /Items/{itemId}`) are expected by parents to restrict
  newly-rated content promptly. People exempt from AllowedTags and plain folders exempt from
  BlockUnratedItems are explicitly excluded.
priority_and_reason: >
  High user-safety stakes (4/6 due to complex fixture setup and Staleness product nuance). Because
  `ItemsController.GetItems` explicitly sets `skipVisibilityCheck: true`, any SQL/domain mismatch
  or stale inherited rating leaks restricted content directly to child accounts.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [hegel]
preconditions: >
  Seeded library of 8-12 distinct media items with known ratings (PG, PG-13, R, TV-MA, sub-scores,
  unknown rating), tags (ASCII + punctuation + diacritics), and series/episode hierarchy, plus an
  independent hand-coded visibility table for each generated policy.
generator: >
  Generate user policies over {MaxParentalRating (with sub-scores), BlockedTags, AllowedTags,
  BlockUnratedItems} x query shapes (recursive library listing, IDs lookup) + an API metadata-edit
  partition updating an episode's rating from TV-PG to TV-MA without running a full library scan.
input_partitions:
  - "Blocked tag with punctuation/diacritics variant vs GetCleanValue normalization"
  - "Series-level tag inherited by child Episode"
  - "Rating equal to MaxParentalRating with sub-score above vs below limit"
  - "Unrecognized rating string with BlockUnratedItems enabled"
  - "Metadata edit raising item rating TV-PG -> TV-MA via API followed by immediate GET /Items?recursive=true"
trigger_evidence: >
  Independent table hides >= 1 fixture item for U (non-trivial restriction) and admin listing of
  the same query returns those hidden items.
oracle: >
  For every non-Person, non-Folder item returned to U, independent hand-coded table MUST classify
  item as visible. Any restricted item appearing in U's response is a VIOLATION (leak).
smallest_plausible_counterexample: >
  (Hypothetical) U has MaxParentalRating = PG-13. Admin edits episode rating from TV-PG to TV-MA
  via API without full library scan. `GET /Items?recursive=true` for U still returns the episode
  because `InheritedParentalRatingValue` in SQL was not recomputed and `skipVisibilityCheck: true`
  bypassed in-memory `IsParentalAllowed`.
positive_control: >
  Mutant omitting `ApplyParentalRestrictions` leaks a fixture item tagged with U's exact blocked tag.
negative_control: >
  Unrestricted user receives all fixture media items; oracle accepts.
disconfirming_test: >
  Edit an item's rating via API from PG to TV-MA and immediately query `GET /Items?recursive=true`
  as a PG-13-restricted child user.
exclusion_criteria: >
  Exclude Person / item-by-name types under AllowedTags, plain folders under BlockUnratedItems,
  and trials where policy hides 0 items.
reproduction: >
  JellyfinApplicationFactory integration test with small deterministic 10-item library and
  independent Python/C# visibility oracle table.
results: []
review: pending
```

### `PROP-28` — Live Stream Consumer Reference-Count Conservation Across Idle Reap, Logout & Shared Close

```yaml
id: PROP-28
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Scarce hardware/tuner resource conservation across session lifecycle & Live TV stream sharing
provenance:
  independent_origins:
    - RESEARCHER-04-P03 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 split per critic-openai-a: elevated the deterministic session-exit leak bug
    (`CheckForIdlePlayback` omitting `LiveStreamId` and `ReportSessionEnded` not closing
    `session.PlayState.LiveStreamId`) as the primary rule, while marking `POST /LiveStreams/Close`
    + `OnPlaybackStopped` double-decrement idempotency as a secondary check/product decision, and
    required asserting exact fake `ILiveStream.Close()` identity and count.
source_evidence:
  - Emby.Server.Implementations/Session/SessionManager.cs :: CloseIfNeededAsync (L308-322), CloseLiveStreamIfNeededAsync (L325-362), ReportSessionEnded (L365-378 — does not close live stream), CheckForIdlePlayback (L639-676 — constructs PlaybackStopInfo WITHOUT LiveStreamId), OnPlaybackStart (L794-800), OnPlaybackStopped (L1073-1085, L1151-1154)
  - Emby.Server.Implementations/Library/MediaSourceManager.cs :: OpenLiveStreamInternal (L645-708), CloseLiveStream (L1007-1029)
  - Jellyfin.Api/Controllers/MediaInfoController.cs :: CloseLiveStream (L315-321)
expectation: >
  Given one or more sessions consuming a MediaSourceManager live stream L (tracked by fake
  `ILiveStream` with exact stream identity and Close() call counter):
  (1) Zero Tuner Leaks on Session Exit (Primary): Whenever every playback session playing L exits
  via normal `OnPlaybackStopped`, negative-PositionTicks `OnPlaybackStopped`, WebSocket disconnect
  (`CloseIfNeededAsync`), explicit Logout (`ReportSessionEnded`), or idle playback reaping
  (`CheckForIdlePlayback`), L's `ConsumerCount` MUST drop to 0, `L.Close()` MUST be invoked
  exactly once, and `MediaSourceManager.GetLiveStreamInfo(L)` MUST become null.
  (2) No Premature Over-Decrement on Shared Streams (Secondary): When N >= 2 consumers share L
  (`EnableStreamSharing == true`), one consumer ending via `POST /LiveStreams/Close` followed by
  `POST /Sessions/Playing/Stopped` MUST NOT decrement `ConsumerCount` twice or close L while
  another consumer remains active.
basis: inferred
alternative: >
  `POST /LiveStreams/Close` may be intended as an unconditional low-level close primitive rather
  than idempotent with `OnPlaybackStopped` (Part 2). However, leaking tuners forever on idle
  timeout or user logout (Part 1) contradicts SessionManager's explicit comment at L1076
  ("Ensure live stream is cleaned up before throwing, to prevent tuner resource leaks").
priority_and_reason: >
  High operational impact (4/6 due to multi-component LiveTV/Session harness setup). Hardware/IPTV
  tuners typically have 1–4 slots; leaking ConsumerCount on idle timeout exhausts all tuners until
  server restart.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  MediaSourceManager wired to SessionManager and fake `IMediaSourceProvider` returning trackable
  `ILiveStream` instances (both exclusive and `EnableStreamSharing=true`) recording identity,
  `ConsumerCount`, and `Close()` invocation count.
generator: >
  Generate 1..3 consumer histories opening L, calling `OnPlaybackStart(LiveStreamId=L)`, and
  terminating via {NormalStop, NegTicksStop, IdleReap(CheckForIdlePlayback), WebSocketDisconnect,
  Logout(ReportSessionEnded), DirectCloseThenStop}.
input_partitions:
  - "Single session opens L -> goes idle > 5 min -> CheckForIdlePlayback reaps session"
  - "Single session opens L -> POST /Sessions/Logout -> ReportSessionEnded fires"
  - "Two shared consumers on L (ConsumerCount=2) -> Consumer 1 calls DirectClose + OnPlaybackStopped (secondary)"
  - "Control: single session disconnects WebSocket via CloseIfNeededAsync (must close once)"
trigger_evidence: >
  `MediaSourceManager.GetLiveStreamInfo(L)` existed with expected `ConsumerCount` before
  termination, and the target exit path executed on the session.
oracle: >
  Let `A(t)` be active non-terminated consumers of L in the reference model:
  - While `A(t) > 0`: `GetLiveStreamInfo(L) != null`, `ConsumerCount == A(t)`, `L.CloseCount == 0`.
  - When `A(t) == 0`: `GetLiveStreamInfo(L) == null` and `L.CloseCount == 1` on the exact stream L.
smallest_plausible_counterexample: >
  (Hypothetical) Session A opens L (`ConsumerCount=1`), reports `OnPlaybackStart(LiveStreamId=L)`,
  then stalls > 5 min. `CheckForIdlePlayback` creates `PlaybackStopInfo` omitting `LiveStreamId` ->
  `OnPlaybackStopped` clears PlayState without closing L -> `A(t) == 0` yet `L.CloseCount == 0`
  and `ConsumerCount == 1` forever.
positive_control: >
  Current `CheckForIdlePlayback` and `ReportSessionEnded` leaving `GetLiveStreamInfo(L) != null`
  must be flagged.
negative_control: >
  Two shared sessions terminating via `OnPlaybackStopped` and `CloseIfNeededAsync` respectively
  yield `ConsumerCount 2 -> 1 -> 0` and `CloseCount == 1`; oracle accepts.
disconfirming_test: >
  Compare all four exit paths (`OnPlaybackStopped`, `CloseIfNeededAsync`, `ReportSessionEnded`,
  `CheckForIdlePlayback`) on identical single-consumer fake `ILiveStream` fixtures.
exclusion_criteria: >
  Exclude upstream tuner/origin EOF crashes unrelated to consumer teardown.
reproduction: >
  In-process MediaSourceManager + SessionManager harness invoking `CheckForIdlePlayback` and
  `ReportSessionEnded` deterministically.
bounded_progress:
  clock: "Server UTC clock (accelerated or direct CheckForIdlePlayback invocation)."
  start: "LastPlaybackCheckIn timestamp."
  deadline: "Idle threshold (5 min) + one sweep (5 min) = 10 min live (immediate in deterministic harness)."
  cancellation: "Fresh non-automated playback progress or explicit OnPlaybackStopped."
  timeout_verdict: "If session reaped (NowPlayingItem == null) yet L remains open with CloseCount == 0, classify as VIOLATION."
results: []
review: pending
```

### `PROP-29` — HTTP vs WebSocket Admin Authorization Parity for `ScheduledTasksWebSocketListener`

```yaml
id: PROP-29
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Cross-transport authorization parity between HTTP REST controllers and WebSocket listeners
provenance:
  independent_origins:
    - RESEARCHER-04-P05 (Part 1, Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 split out cleanly from PROP-04 (non-mutating TranscodingInfo redaction) per
    critic-openai-a so this authorization parity check has a single clean oracle with a mandatory
    paired admin control connection proving the task event actually broadcast.
source_evidence:
  - Jellyfin.Api/Controllers/ScheduledTasksController.cs (L15-16) — class-level `[Authorize(Policy = Policies.RequiresElevation)]` restricts even read-only `GET /ScheduledTasks` to administrators
  - Jellyfin.Api/WebSocketListeners/ScheduledTasksWebSocketListener.cs (L15-89) — inherits BasePeriodicWebSocketListener with NO `Start` override checking `PermissionKind.IsAdministrator`
  - Jellyfin.Api/WebSocketListeners/ActivityLogWebSocketListener.cs (L70-81) — overrides `Start` to reject non-admin, non-API-key users with `AuthenticationException`
expectation: >
  Because `GET /ScheduledTasks` is restricted to administrators (`Policies.RequiresElevation`) and
  `TaskInfo` exposes internal server schedules and `LastExecutionResult.LongErrorMessage` stack
  traces, a WebSocket authenticated as a non-administrator user `U_std` sending
  `ScheduledTasksInfoStart` MUST be rejected (or receive 0 `ScheduledTasksInfo` frames) when
  scheduled tasks run or complete — matching `ActivityLogWebSocketListener`'s admin enforcement.
basis: inferred
alternative: >
  Exposing scheduled-task progress over WebSocket to non-admins might have been an intentional
  legacy convenience for showing library-scan progress bars; if so, the product should explicitly
  document why WebSocket bypasses `ScheduledTasksController`'s `RequiresElevation` policy and
  strip internal `LongErrorMessage` stack traces.
priority_and_reason: >
  High (5/6). Simple WebSocket authorization bypass exposing admin-only schedules and server
  exception stack traces to any standard user account.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 2, total: 5 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  Running Jellyfin test server (JellyfinApplicationFactory) with U_admin (admin token) and U_std
  (non-admin token) both connected to `/socket`.
generator: >
  Connect U_std and U_admin simultaneously; both send `{"MessageType":"ScheduledTasksInfoStart","Data":"0,100"}`;
  trigger a scheduled task execution (including one that fails and populates `LongErrorMessage`).
input_partitions:
  - "Non-admin U_std subscribes to ScheduledTasksInfoStart while task executes/completes"
  - "Admin U_admin control subscribes simultaneously (must receive >= 1 ScheduledTasksInfo frame)"
  - "Control comparison: U_std sends ActivityLogEntryStart (must receive 0 frames / auth error)"
trigger_evidence: >
  U_std's WebSocket upgrade succeeded, `ScheduledTasksInfoStart` was processed, AND paired U_admin
  WebSocket received >= 1 `ScheduledTasksInfo` frame for the triggered task event (proving the
  listener actively broadcast).
oracle: >
  - U_admin control MUST receive >= 1 `ScheduledTasksInfo` frame (otherwise inconclusive / missed trigger).
  - U_std MUST receive 0 `ScheduledTasksInfo` frames (or subscription rejected with error). Receiving
    any `ScheduledTasksInfo` payload on U_std's socket is a VIOLATION.
smallest_plausible_counterexample: >
  (Hypothetical) Non-admin U_std gets HTTP 403 on `GET /ScheduledTasks`, then opens `/socket` and
  sends `ScheduledTasksInfoStart ("0,100")` -> immediately receives `ScheduledTasksInfo` frames
  listing all non-hidden tasks, triggers, and `LongErrorMessage` stack traces.
positive_control: >
  Current `ScheduledTasksWebSocketListener` lacking an `IsAdministrator` override delivers frames
  to U_std; oracle must flag VIOLATION.
negative_control: >
  `ActivityLogWebSocketListener` rejects U_std (0 frames) while delivering to U_admin; oracle accepts.
disconfirming_test: >
  Run paired U_std + U_admin WebSocket clients against `/socket`, send `ScheduledTasksInfoStart`,
  trigger any scheduled task, and count received `ScheduledTasksInfo` frames per client.
exclusion_criteria: >
  Exclude trials where U_admin control also received 0 frames (event did not fire).
reproduction: >
  Integration test modeled on `tests/Jellyfin.Server.Integration.Tests/Controllers/WebSocketTests.cs`.
results: []
review: pending
```

### `PROP-30` — Crash-Safe & Atomic Configuration Persistence (`system.xml` & Named Configs) Under ENOSPC/SIGKILL

```yaml
id: PROP-30
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Storage fault tolerance (ENOSPC / EIO / SIGKILL) & memory-vs-disk configuration consistency
provenance:
  independent_origins:
    - RESEARCHER-06-P01 (Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 incorporated critic-openai-b's key finding separating `system.xml` from named configs:
    `ConfigurationHelper.GetXmlConfiguration` silently REWRITES corrupted `system.xml` with factory
    defaults (`IsStartupWizardCompleted=false`), whereas `BaseConfigurationManager.LoadConfiguration`
    only logs and returns default in-memory for named configs without overwriting disk. Both share
    in-place `FileMode.Create` truncation and premature in-memory mutation before `SerializeToFile`.
source_evidence:
  - Emby.Server.Implementations/Serialization/MyXmlSerializer.cs :: SerializeToFile (L71-77) — opens target directly with `FileMode.Create` (truncating existing XML in place before writing)
  - Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs :: ReplaceConfiguration (L195-213), SaveConfiguration(string, object) (L336-365) — mutates `CommonConfiguration` / `_configurations` in memory BEFORE calling `SerializeToFile`; `LoadConfiguration` (L304-320) catches parse errors and returns transient defaults without rewriting
  - Emby.Server.Implementations/AppBase/ConfigurationHelper.cs :: GetXmlConfiguration (L20-59) — catches deserialization exceptions, creates factory-default `ServerConfiguration` (`IsStartupWizardCompleted=false`), and OVERWRITES `system.xml`
  - Jellyfin.Api/Controllers/ConfigurationController.cs :: UpdateConfiguration, UpdateNamedConfiguration
expectation: >
  Given an initialized Jellyfin server (`IsStartupWizardCompleted=true`) with committed config
  `C_prev` persisted in `system.xml` (Partition A) or a named config like `encoding.xml` (Partition B),
  when an admin posts valid `C_next` and either (a) `write()` fails with ENOSPC/EIO or (b) SIGKILL
  hits mid-write:
  (1) After an I/O write error (HTTP 5xx), live `GET /System/Configuration*` MUST still return
      `C_prev` (never uncommitted `C_next` diverged from disk), and the on-disk XML MUST remain
      well-formed `C_prev`.
  (2) After SIGKILL + clean restart, `system.xml` MUST deserialize cleanly to either `C_prev` or
      `C_next` (all-or-nothing), NEVER truncated XML and NEVER silently overwritten with factory
      defaults (`IsStartupWizardCompleted=false`).
basis: inferred
alternative: >
  Operators are expected to maintain free disk space (assisted by startup checks in `StorageHelper`),
  so crash-atomic rename on XML configs is not formally specified; however, mutating in-memory
  configuration BEFORE disk write succeeds causes silent live-vs-disk divergence even on ordinary
  handled 500 I/O errors.
priority_and_reason: >
  High durability impact (4/6 due to loopback/ENOSPC/SIGKILL fault-injection harness required).
  Truncating `system.xml` under ENOSPC destroys server settings and resets `IsStartupWizardCompleted`.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [fault-injection, nixos-chaos-lab]
preconditions: >
  Initialized Jellyfin server inside disposable NixOS guest with ConfigurationDirectoryPath mounted
  on a small constrained loopback ext4 filesystem (non-default ServerName, IsStartupWizardCompleted=true).
generator: >
  Separate campaigns for Partition A (`POST /System/Configuration` -> `system.xml`) and Partition B
  (`POST /System/Configuration/encoding` -> `encoding.xml`):
  (i) loopback sized to leave ~50% of serialized XML free (partial-write ENOSPC);
  (ii) SIGKILL injected between `open(O_TRUNC)` and `close()`;
  (iii) matched clean control with ample space.
input_partitions:
  - "Partition A: system.xml partial-write ENOSPC (~50% free space)"
  - "Partition A: system.xml SIGKILL mid-write + restart"
  - "Partition B: named config (encoding.xml) partial-write ENOSPC (verify live GET vs disk)"
  - "Matched clean control: ample space -> C_next persists before and after restart"
trigger_evidence: >
  ENOSPC: HTTP 5xx response AND fault counter/strace confirming failed `write()` on target XML.
  SIGKILL: strace/fault window proving `open(O_TRUNC)` ran before SIGKILL terminated PID.
oracle: >
  Independent XML parser inspecting raw file on disk + HTTP `GET /System/Configuration*`:
  - After HTTP 5xx: live GET == `C_prev` AND disk XML parses cleanly to `C_prev`.
  - After SIGKILL + restart: server boots cleanly AND disk/GET == `C_prev` OR `C_next` (never
    corrupt XML, never default `IsStartupWizardCompleted=false`).
smallest_plausible_counterexample: >
  (Hypothetical) Config mount has 512 bytes free; admin updates `ServerName="Prod-2"` (4 KB XML).
  `SerializeToFile` truncates `system.xml` to 0, writes 512 bytes, throws ENOSPC -> HTTP 500, yet
  `GET /System/Configuration` returns `"Prod-2"` (in-memory mutation already occurred), and on
  restart `GetXmlConfiguration` overwrites truncated `system.xml` with factory defaults
  (`IsStartupWizardCompleted=false`).
positive_control: >
  Current `FileMode.Create` + pre-write memory mutation under 512-byte free-space loopback must fail
  both live GET consistency and post-restart XML integrity.
negative_control: >
  Write-temp-fsync-rename + post-rename memory swap under identical ENOSPC/SIGKILL preserves `C_prev`
  (or full `C_next`); oracle accepts.
intervention: >
  Loopback filesystem ENOSPC sizing / FUSE write fault / SIGKILL injection inside NixOS guest,
  paired with matched unconstrained clean run.
disconfirming_test: >
  Run identical update on unconstrained mount + restart to rule out serialization bugs.
exclusion_criteria: >
  Exclude trials where SIGKILL lands outside `[open, close]` (classify as missed trigger, not pass).
reproduction: >
  Disposable NixOS guest (`$nixos-chaos-lab` + `$fault-injection`) with dedicated small ext4 loopback
  mounted on `/config`.
results: []
review: pending
```

### `PROP-31` — HLS Partial-File Deletion Retry Resilience (`AggregateException` Bypass) & Mid-Start Transcode Cleanup

```yaml
id: PROP-31
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Fault recovery & resource cleanup in FFmpeg transcoding / dynamic HLS pipelines
provenance:
  independent_origins:
    - RESEARCHER-06-P07 (Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 refocused per critic-openai-b onto the sharpest, most source-certain defect first:
    `DeleteHlsPartialStreamFiles` wraps transient `IOException`s in `AggregateException`, bypassing
    `DeletePartialStreamFiles`'s `catch (IOException)` retry loop and leaking segment files on disk;
    kept mid-start cancellation/Stop-Dispose race cleanup as a secondary bounded check.
source_evidence:
  - MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs :: DeletePartialStreamFiles, DeleteHlsPartialStreamFiles (L301-319) — wraps IOExceptions into AggregateException, bypassing the outer IOException retry loop
  - MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs :: StartFfMpeg (L438-514) — registers job via OnTranscodeBeginning BEFORE log creation/process start; file-wait loop cancellation path
  - MediaBrowser.MediaEncoding/Transcoding/TranscodingJob.cs :: Stop (L296-323), Dispose (L330-341) — Dispose nulls `Process` without taking `_processLock` held by Stop
expectation: >
  (1) HLS Partial-File Deletion Retry (Primary): When `TranscodeManager.DeletePartialStreamFiles`
  deletes HLS segment artifacts and one or more segment files transiently fail deletion with
  `IOException` (e.g., brief antivirus/reader lock) on attempt 1..k (k < retry limit) before
  becoming deletable, the retry loop MUST retry and delete ALL partial HLS segment files — NEVER
  aborting retries early because `DeleteHlsPartialStreamFiles` wrapped `IOException` inside
  `AggregateException`.
  (2) Mid-Start Failure / Cancellation Cleanup (Secondary): If `StartFfMpeg` fails during log
  creation (e.g., ENOSPC on `LogDirectoryPath`) or is cancelled during startup wait, no orphan
  `ffmpeg` process or phantom `_activeTranscodingJobs` entry may remain after teardown settles,
  and concurrent `Stop()` vs `Exited`/`Dispose()` MUST NOT throw `NullReferenceException`.
basis: inferred
alternative: >
  For Part (2), active HLS transcode jobs intentionally stay alive for a kill-timer grace period
  during normal playback; therefore Part (2) applies strictly to failed/cancelled startup paths.
  For Part (1), `DeletePartialStreamFiles` explicitly implements a retry loop for `IOException`,
  so bypassing that retry loop via `AggregateException` is unambiguously unintended.
priority_and_reason: >
  High operational impact (4/6 due to I/O fault injection / process harness). Leaked HLS segments
  silently fill transcode temp disks (often small RAM/tmpfs mounts), crashing all server playback.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [fault-injection, rewindvm]
preconditions: >
  TranscodeManager with controllable filesystem/deletion fault hook (or temporary file lock on one
  HLS `.ts`/`.mp4` segment) and disposable transcode directory.
generator: >
  (1) Seed 3..10 HLS segment files; inject transient `IOException` on attempt 1 (and attempt 1..2)
      for 1 or 2 files, succeeding on next attempt; invoke `DeletePartialStreamFiles` with HLS path;
  (2) Inject log-creation failure or cancellation token during `StartFfMpeg` and concurrent
      `Stop()`/`Dispose()` bursts.
input_partitions:
  - "Single HLS segment throws transient IOException on attempt 1, succeeds on attempt 2"
  - "Multiple HLS segments throw transient IOException on attempt 1, succeed on attempt 2"
  - "Control: progressive single-file stream throws transient IOException on attempt 1 (retries & deletes)"
  - "StartFfMpeg fails on log stream creation (ENOSPC) or cancels mid-wait"
trigger_evidence: >
  Attempt 1 deletion threw `IOException` on target segment file (logged/counted by fault hook),
  and fault cleared before retry budget expired.
oracle: >
  - Primary: After `DeletePartialStreamFiles` completes, 0 target HLS segment files remain on disk
    AND retry count >= 2 was observed on the transiently locked file.
  - Secondary: 0 orphan ffmpeg processes, 0 leaked active jobs for the failed PlaySessionId, and
    0 `NullReferenceException` from concurrent `Stop()`/`Dispose()`.
smallest_plausible_counterexample: >
  (Hypothetical) HLS job stops with segments `[s0.ts, s1.ts]`. `s1.ts` throws transient `IOException`
  on attempt 1. `DeleteHlsPartialStreamFiles` wraps it in `AggregateException`; `DeletePartialStreamFiles`
  catches only `IOException`, logs error, does NOT retry, and leaves `s1.ts` leaked on disk forever.
positive_control: >
  Current `DeleteHlsPartialStreamFiles` wrapping `IOException` in `AggregateException` fails the
  single-transient-IOException HLS partition while the progressive control passes.
negative_control: >
  Unwrapping/retrying `IOException` (or retrying per-file inside `DeleteHlsPartialStreamFiles`)
  deletes all segments on attempt 2; oracle accepts.
intervention: >
  Deterministic transient `IOException` injection on segment file deletion (or FUSE/mock IFileSystem)
  paired with matched clean deletion control.
disconfirming_test: >
  Invoke `DeletePartialStreamFiles` on a 2-segment HLS directory where segment 2 throws `IOException`
  once, and check whether segment 2 is deleted on retry.
exclusion_criteria: >
  Exclude persistent unrecoverable I/O errors exceeding the retry count; exclude active non-failed
  HLS playback jobs within their kill-timer grace window.
reproduction: >
  Unit/fault-injection harness targeting `TranscodeManager.DeletePartialStreamFiles` + `TranscodingJob`.
results: []
review: pending
```

### `PROP-32` — DVR Recording Pre-Start Cancellation, Timer Non-Resurrection & `KeepUpTo` Failure-Retention Floor

```yaml
id: PROP-32
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time DVR timer lifecycle integrity & failure-safe recording retention
provenance:
  independent_origins:
    - RESEARCHER-04-P07 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 refined per critic-openai-a: removed hard-coded `.ts` extension assumption (uses actual
    pre-existing non-empty recording paths from timers/library), elevated pre-start cancellation
    (`CancellationToken.None` in `RecordStream`) and standalone timer non-resurrection as the
    strongest claims, and marked `KeepUpTo` eager-deletion tradeoff as a product decision.
source_evidence:
  - src/Jellyfin.LiveTv/DefaultLiveTvService.cs :: CancelSeriesTimerAsync (L147-165), CancelTimerInternal (L168-188)
  - src/Jellyfin.LiveTv/Recordings/RecordingsManager.cs :: CancelRecording (L294-300), RecordStream (L309-330 uses CancellationToken.None in pre-start metadata/media open; L349-362 OnStarted invokes EnforceKeepUpTo; L375-379 maps OperationCanceledException to Completed; L414-423 re-inserts timer via AddOrUpdate if file exists), EnforceKeepUpTo (L653-727)
  - src/Jellyfin.LiveTv/Recordings/DirectRecorder.cs (L49-60, L91-95) — calls `onStarted()` immediately after creating empty output file before copying media bytes
expectation: >
  Given a DVR recording managed by `DefaultLiveTvService`, `TimerManager`, and `RecordingsManager`:
  (1) Pre-Start Cancellation Responsiveness: Cancelling a timer via `CancelTimerAsync` BEFORE
  `OnStarted` executes MUST abort recording startup rather than ignoring cancellation via
  `CancellationToken.None` during metadata/media-open calls and launching a recording anyway.
  (2) Cancelled Standalone Timer Non-Resurrection: When a user explicitly cancels an active
  standalone timer T (which `CancelTimerInternal` deletes from `TimerManager`), the unwinding
  `RecordStream` cleanup MUST NOT silently re-insert T back into `TimerManager` as `Completed`
  contrary to user cancellation (unless partial-recording retention is explicitly modeled distinctly
  from active/resurrected timers).
  (3) `KeepUpTo` Failure-Retention Floor (Product-Protective): When a series timer has `KeepUpTo = K >= 1`
  and K valid non-empty prior recordings exist, if a new recording fails with 0 valid bytes written
  (e.g., tuner/stream failure immediately after file creation), `EnforceKeepUpTo` MUST NOT have
  already permanently deleted one of the K prior valid recordings, leaving `< K` valid recordings.
basis: inferred
alternative: >
  For (2), keeping a partial recording playable as a completed entry may be intentional UX, though
  re-inserting a deleted standalone timer as `Completed` contradicts `CancelTimerInternal`'s
  deletion. For (3), eager deletion in `OnStarted` may be an intentional low-disk-space strategy
  (tracked in Open Product Questions). Part (1) (`CancellationToken.None` ignoring cancellation)
  has no legitimate defense.
priority_and_reason: >
  High user-data impact (4/6 due to DVR recorder/timer fixture complexity and product-decision
  nuance on Parts 2–3). Failing DVR recordings silently delete older good episodes under `KeepUpTo=1`.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [hegel, fault-injection]
preconditions: >
  DefaultLiveTvService + TimerManager + RecordingsManager wired to a controllable fake recorder /
  media source (allowing deterministic pre-start stall, partial-bytes write + cancel, or
  0-byte-file-then-fail).
generator: >
  Three targeted scenarios:
  (1) Stall media-open pre-start -> call CancelTimerAsync -> release media-open;
  (2) Start standalone recording writing >0 bytes -> call CancelTimerAsync -> await RecordStream;
  (3) Series with `KeepUpTo = K in {1, 2}` and K valid non-empty recordings on disk -> trigger new
      recording that creates output file, invokes `onStarted()`, then throws stream error (0 bytes).
input_partitions:
  - "Pre-start cancel during RecordStream metadata/stream open"
  - "Mid-recording cancel of standalone timer after >0 bytes written"
  - "KeepUpTo=1 with 1 valid old recording -> new recording fails immediately after onStarted (0 bytes)"
  - "Control: KeepUpTo=1 with 1 valid old recording -> new recording succeeds with valid bytes (old pruned, count stays 1)"
trigger_evidence: >
  (1) CancelTimerAsync returned before OnStarted; (2) CancelTimerInternal deleted timer while
  RecordStream was in-flight; (3) Fake recorder invoked `onStarted()` then threw with 0 bytes copied.
oracle: >
  - (1) No output media recording starts / `OnStarted` call count == 0 after pre-start cancel.
  - (2) Cancelled standalone timer T is NOT resurrected as an unexpected `Completed` timer contradicting deletion.
  - (3) After failed 0-byte recording, count of pre-existing valid non-empty recording files (any
        extension tracked by timers/library) MUST still be `>= K`.
smallest_plausible_counterexample: >
  (Hypothetical) Series has `KeepUpTo=1` and valid `Ep01.ts` (500 MB). `Ep02` starts: `DirectRecorder`
  creates 0-byte `Ep02.ts`, calls `onStarted()` -> `EnforceKeepUpTo` immediately deletes `Ep01.ts` ->
  tuner stream fails with 0 bytes copied -> user now has 0 valid episodes instead of 1.
positive_control: >
  Current `DirectRecorder` calling `onStarted()` before copying bytes + `EnforceKeepUpTo` deleting
  prior recording on startup must fail Part (3) when stream errors immediately.
negative_control: >
  Deferring `EnforceKeepUpTo` until recording completes with >0 bytes preserves `Ep01` on failure
  and prunes `Ep01` on success; oracle accepts.
intervention: >
  Inject deterministic stream-copy exception right after `onStarted()` in fake recorder, paired
  with clean successful recording control.
disconfirming_test: >
  Run the 3 deterministic scenarios in a RecordingsManager unit harness using a fake IRecorder.
exclusion_criteria: >
  Exclude recordings that legitimately complete with valid media bytes (where `KeepUpTo` pruning
  of the oldest recording IS expected).
reproduction: >
  Unit/fault harness over `RecordingsManager`, `TimerManager`, and fake `IRecorder`.
results: []
review: pending
```

---

## 6. Deferred, Merged & Subsumed Proposals Ledger (Full 42/42 Traceability)

Every single one of the 42 sealed Round 1a proposals is accounted for below so no independent idea is silently lost:

| Sealed Proposal ID | Author (Model) | Disposition | Target / Rationale |
|---|---|---|---|
| `RESEARCHER-01-P01` | Anthropic `claude-opus-5-5` | **Merged -> `PROP-19`** | Combined with `01-P02` into QuickConnect redemption & authorization atomicity (`rev 2`). |
| `RESEARCHER-01-P02` | Anthropic `claude-opus-5-5` | **Merged -> `PROP-19`** | Narrowed Device row oracle to per-`(UserId, DeviceId)` per `critic-openai-a`. |
| `RESEARCHER-01-P03` | Anthropic `claude-opus-5-5` | **Active -> `PROP-20`** | Narrowed primary claim to disabled-user + parental-schedule token issuance (`rev 2`). |
| `RESEARCHER-01-P04` | Anthropic `claude-opus-5-5` | **Merged -> `PROP-01`** | Independently converged with `04-P02`; Top-6 Shortlist Rank #1 (`rev 2`). |
| `RESEARCHER-01-P05` | Anthropic `claude-opus-5-5` | **Merged -> `PROP-21`** | Unified with `06-P05` (Part 2) under Administrator Survival + lockout counter check (`rev 2`). |
| `RESEARCHER-01-P06` | Anthropic `claude-opus-5-5` | **Active -> `PROP-27`** | Narrowed to leak-prevention against independent hand-coded visibility table (`rev 2`). |
| `RESEARCHER-01-P07` | Anthropic `claude-opus-5-5` | **Active -> `PROP-22`** | Narrowed to non-admin resets; added Devices-table check (`rev 2`). |
| `RESEARCHER-02-P01` | OpenAI `gpt-5.5` | **Active -> `PROP-05`** | Top-6 Shortlist Rank #5; added metadata-reversion & cached-key check (`rev 2`). |
| `RESEARCHER-02-P02` | OpenAI `gpt-5.5` | **Active -> `PROP-07`** | Added end-to-end DTO batch propagation & frozen version-order rule (`rev 2`). |
| `RESEARCHER-02-P03` | OpenAI `gpt-5.5` | **Merged -> `PROP-24`** | Combined with `02-P04`; added SQLite `SortOrder` reload check & container exclusion (`rev 2`). |
| `RESEARCHER-02-P04` | OpenAI `gpt-5.5` | **Merged -> `PROP-24`** | Separated hidden-child preservation from `newIndex` contract ambiguity (`rev 2`). |
| `RESEARCHER-02-P05` | OpenAI `gpt-5.5` | **Active -> `PROP-11`** | Added repository reload verification (`rev 2`). |
| `RESEARCHER-02-P06` | OpenAI `gpt-5.5` | **DEFERRED** | *NFO save/load unknown-tag preservation & user-data round-trip*: Score 4/6 (`critic-deepseek`). Deferred until concrete per-type NFO savers/parsers (`MovieNfoSaver`, `EpisodeNfoSaver`, etc.) are traced and multiplicity-preserving XML subtree fingerprinting is specified. |
| `RESEARCHER-02-P07` | OpenAI `gpt-5.5` | **DEFERRED** | *Playlist file import path resolution, encoding & library-root containment*: Score 4/6 (`critic-deepseek`). Deferred pending direct trace of `PlaylistItemsProvider.TryResolvePlaylistItem` (`StartsWith` sibling-prefix escape vs product intent) and platform-independent codepage setup. High security follow-up candidate! |
| `RESEARCHER-03-P01` | DeepSeek `deepseek-v4-pro` | **Active -> `PROP-08`** | Excluded `#EXT-X-MAP` init URI; added `#EXTINF` duration consistency (`rev 2`). |
| `RESEARCHER-03-P02` | DeepSeek `deepseek-v4-pro` | **Merged -> `PROP-25`** | Narrowed to strictly increasing unique keyframes; fixed clamp formula (`rev 2`). |
| `RESEARCHER-03-P03` | DeepSeek `deepseek-v4-pro` | **DEFERRED** | *HLS burn-in subtitle (`Encode`) suppresses `#EXT-X-MEDIA:TYPE=SUBTITLES`*: Score 5/6 (Impact 1, Strength 2, Feasibility 2; `critic-openai-b`). Deferred below higher-impact data-loss/security/concurrency rules because scope is manifest-only (does not prove video-packet burn-in) and user impact is lower (1/2). |
| `RESEARCHER-03-P04` | DeepSeek `deepseek-v4-pro` | **Merged -> `PROP-25`** | Made `-hls_fmp4_init_filename` platform-aware (Unix basename vs Windows full path) (`rev 2`). |
| `RESEARCHER-03-P05` | DeepSeek `deepseek-v4-pro` | **DEFERRED** | *`ProgressiveFileStream.Dispose` idempotency & single `OnTranscodeEndRequest`*: Score 4/6 (Impact 1, Strength 1, Feasibility 2; `critic-openai-b`). Deferred as narrow unit-level stream dispose behavior with subtle exception-path behavior (`_stream.Dispose()` throwing propagates on first call). |
| `RESEARCHER-03-P06` | DeepSeek `deepseek-v4-pro` | **Active -> `PROP-06`** | Top-6 Shortlist Rank #6; tightened oracle to `*.jpg` tile presence (`rev 2`). |
| `RESEARCHER-03-P07` | DeepSeek `deepseek-v4-pro` | **Merged -> `PROP-25`** | Folded into `PROP-25` as the Matroska video-track input source feeding `ComputeSegments` clamp (`critic-openai-b`). |
| `RESEARCHER-04-P01` | Gemini (subagent #1) | **Active -> `PROP-18`** | Relaxed `Unpause` broadcast for already-playing Ready sender (`rev 2`). |
| `RESEARCHER-04-P02` | Gemini (subagent #1) | **Merged -> `PROP-01`** | Independently converged with `01-P04`; Top-6 Shortlist Rank #1 (`rev 2`). |
| `RESEARCHER-04-P03` | Gemini (subagent #1) | **Active -> `PROP-28`** | Split primary idle/logout tuner leak from secondary direct-close double-decrement (`rev 2`). |
| `RESEARCHER-04-P04` | Gemini (subagent #1) | **Merged -> `PROP-02`** | Independently converged with `06-P06`; Top-6 Shortlist Rank #2 (`rev 2`). Trigger-validation atomicity split out to Deferred note below (`ScheduledTaskWorker.Triggers` saves before validating `GetTrigger`). |
| `RESEARCHER-04-P05` | Gemini (subagent #1) | **Split -> `PROP-04` & `PROP-29`** | Part 2 (in-place `TranscodingInfo` read-mutation) elevated to Top-6 Rank #4 (`PROP-04`); Part 1 (`ScheduledTasksWebSocketListener` auth parity) tracked in `PROP-29`. |
| `RESEARCHER-04-P06` | Gemini (subagent #1) | **Active -> `PROP-23`** | Required strict single-concurrent-send fake socket & post-sweep disconnect cleanup (`rev 2`). |
| `RESEARCHER-04-P07` | Gemini (subagent #1) | **Active -> `PROP-32`** | Removed `.ts` extension assumption; elevated pre-start cancellation (`rev 2`). |
| `RESEARCHER-05-P01` | OpenAI `gpt-5.4` | **Active -> `PROP-12`** | Added exact forwarded-argument verification & platform separator notes (`rev 2`). |
| `RESEARCHER-05-P02` | OpenAI `gpt-5.4` | **Active -> `PROP-09`** | Strengthened containment oracle to detect symlink escapes (`ResolveLinkTarget`) (`rev 2`). |
| `RESEARCHER-05-P03` | OpenAI `gpt-5.4` | **Active -> `PROP-13`** | Generalized to all non-DTO `BrandingOptions` fields (`rev 2`). |
| `RESEARCHER-05-P04` | OpenAI `gpt-5.4` | **Active -> `PROP-10`** | Added zero-directory-creation & zero-optimization assertions (`rev 2`). |
| `RESEARCHER-05-P05` | OpenAI `gpt-5.4` | **Active -> `PROP-14`** | Added mandatory `bounded_progress` liveness deadline (`rev 2`). |
| `RESEARCHER-05-P06` | OpenAI `gpt-5.4` | **Active -> `PROP-26`** | Narrowed to non-admin non-API-key users; enumerated controller propagation targets (`rev 2`). |
| `RESEARCHER-05-P07` | OpenAI `gpt-5.4` | **DEFERRED** | *Search-hint pagination prefix-consistency after global score ordering*: Score 4/6 (`critic-deepseek`). Deferred because multi-provider search merging may legitimately truncate per provider; needs a narrower `SearchManager`-level deterministic provider fixture first. |
| `RESEARCHER-06-P01` | Gemini (subagent #2) | **Active -> `PROP-30`** | Separated `system.xml` rewrite-on-error vs named-config default-in-memory semantics (`rev 2`). |
| `RESEARCHER-06-P02` | Gemini (subagent #2) | **Active -> `PROP-15`** | Prioritized deterministic file-before-validation & non-transactional purge/load atomicity (`rev 2`). |
| `RESEARCHER-06-P03` | Gemini (subagent #2) | **Active -> `PROP-16`** | Focused oracle strictly on post-failure logical SQLite dump equality to `D_pre` (`rev 2`). |
| `RESEARCHER-06-P04` | Gemini (subagent #2) | **Active -> `PROP-17`** | Two-phase design: SQLite `InternalId` uniqueness + warm-cache `GetUserDataBatch` isolation (`rev 2`). |
| `RESEARCHER-06-P05` | Gemini (subagent #2) | **Split -> `PROP-03` & `PROP-21`** | Part 1 (deterministic rejected-DELETE side effects) elevated to Top-6 Rank #3 (`PROP-03`); Part 2 (concurrent admin survival) merged into `PROP-21`. |
| `RESEARCHER-06-P06` | Gemini (subagent #2) | **Merged -> `PROP-02`** | Independently converged with `04-P04`; Top-6 Shortlist Rank #2 (`rev 2`). |
| `RESEARCHER-06-P07` | Gemini (subagent #2) | **Active -> `PROP-31`** | Prioritized deterministic HLS `AggregateException` retry-bypass over broader startup races (`rev 2`). |
| *(Split from `04-P04`)* | Gemini (subagent #1) | **DEFERRED** | *Atomic `ScheduledTaskWorker.Triggers` validation before `SaveTriggers`*: `ScheduledTaskWorker.Triggers` setter persists `{Id}.js` before `GetTrigger` throws `ArgumentException` on invalid `DailyTrigger` (missing `TimeOfDayTicks`). Valid narrow persistence defect, deferred behind higher-impact multi-component properties. |

---

## 7. Consolidated Open Product Questions (Developer Adjudication Needed)

These questions emerged directly from source ambiguities and Round 1b peer critiques; resolving them in Round 2 prevents disputing intended behavior as defects:

1. **QuickConnect replay & query-string secret (`PROP-19`)**: Is `POST /Users/AuthenticateWithQuickConnect` meant to be strictly one-time-use, or idempotently redeemable for 10 minutes? Also, should `/QuickConnect/Connect` accept the secret in a URL query parameter where reverse proxies log it?
2. **QuickConnect policy bypass (`PROP-20`)**: Should an admin be permitted to authorize a QuickConnect token for a currently disabled or parental-schedule-blocked user (creating a dormant token that activates once the restriction lifts)?
3. **Admin failed-login lockout (`PROP-21`)**: Is locking out the sole administrator via failed logins intentional brute-force hardening (with a documented CLI/DB recovery path), or must at least one administrator remain unlockable by remote failed passwords?
4. **Admin password reset vs token revocation (`PROP-22`)**: Should `POST /Users/Password` with `ResetPassword=true` revoke existing user tokens like password changes do, or intentionally preserve active sessions?
5. **WebSocket `ScheduledTasksInfo` & `SessionInfo` visibility (`PROP-04`, `PROP-29`)**: Should non-admin users be allowed to subscribe to `ScheduledTasksInfoStart` (and receive `LongErrorMessage` stack traces) despite `GET /ScheduledTasks` requiring `RequiresElevation`? And should non-admin WebSocket `Sessions` pushes redact `HardwareAccelerationType` to match HTTP `GET /Sessions`?
6. **Live stream `POST /LiveStreams/Close` ownership (`PROP-28`)**: Is `POST /LiveStreams/Close` an unconditional low-level decrement or a per-session idempotent close that must coordinate with `SessionManager._activeLiveStreamSessions`?
7. **Shared playlist `MoveItem` indexing & duplicate entry addressing (`PROP-24`)**: Is `newIndex` contractually defined in the caller's visible projection or the full playlist order? And should `PlaylistItemId` be a unique per-entry ID so duplicate playlist entries can be moved/removed individually?
8. **DVR partial recordings & eager `KeepUpTo` deletion (`PROP-32`)**: When a user cancels an active recording after >0 bytes, should the partial recording appear as a `Completed` timer? And should `EnforceKeepUpTo` delete older recordings eagerly on `OnStarted` (disk-space optimization) or only after the new recording succeeds?
9. **Backup nested subdirectories & restore expectations (`PROP-12`, `PROP-15`)**: Should backups stored in subdirectories under `BackupPath` be restorable, or is flat basename-only confinement intentional? And is `RestoreBackupAsync` expected to stage/validate atomically before mutating `Config`/`Data`?
10. **Playlist file import sibling-prefix containment (`02-P07`)**: `PlaylistItemsProvider` currently checks library-root containment using `StartsWith(libraryPath, OrdinalIgnoreCase)` without a directory separator — is resolving sibling directories like `/media/Music Backup` from `/media/Music` a bug to reject?
11. **Branding `SplashscreenEnabled=false` (`PROP-13`)**: When an admin disables `SplashscreenEnabled`, should `SplashscreenLocation` stay preserved (current behavior) or be cleared?
12. **Stale `InheritedParentalRatingValue` (`PROP-27`)**: After an API metadata edit changes an item's rating without a full library refresh, is immediate parental-control visibility update required on `GET /Items`?

---

## 8. Consolidated Coverage Gaps & Future Round-2 Discovery Priorities

Synthesizing blind spots explicitly reported by all 6 independent researchers and all 3 cross-model critics:

1. **Unauthenticated streaming & media-serving routes (High Security Gap)**: `researcher-01` and `critic-openai-a` flagged that streaming routes (`VideosController.GetVideoStream`, `AudioController.GetAudioStream`) lack `[Authorize]` and `StreamingHelpers.GetStreamingState` loads items without a user-visibility check. Needs dedicated auditing against item access, parental controls, remote access, and `AnonymousLanAccessHandler`.
2. **`MaxActiveSessions` quota concurrency race**: `SessionManager.AuthenticateNewSessionInternal` checks `MaxActiveSessions` before registering the new session without apparent synchronization; concurrent logins may exceed the configured cap.
3. **`GET /Users/{userId}` horizontal read authorization**: Guarded by `Policies.IgnoreParentalControl` without an obvious self-or-admin check; cross-user reads of another user's DTO/Policy were not verified in Round 1.
4. **API-key unrestricted bypass semantics**: `DefaultAuthorizationHandler` (L51-55) treats API keys as unrestricted; needs explicit separation between intentional superuser behavior and unintended bypass of parental/remote/user-scope rules.
5. **Symlink & canonical path confinement across all file-serving/import seams**: `PluginsController` (`PROP-09`), `PlaylistItemsProvider` (`02-P07`), `BackupController` (`PROP-12`), image/subtitle/attachment serving, and NFO/external-subtitle discovery should be audited uniformly for symlink traversal and sibling-prefix bypasses.
6. **`BaseItem.UpdateToRepositoryAsync` & `LinkedChildEntity.SortOrder` mapping**: Multiple playlist and collection properties depend on repository persistence of `LinkedChildren`; the exact mapping of duplicate `ChildId` entries to `SortOrder` in `BaseItemRepository` was only partially traced.
7. **Concrete NFO savers/parsers & XML/XXE safety**: Only `BaseNfoSaver` was inspected; per-item-type savers/parsers (`Movie`, `Series`, `Episode`, `MusicAlbum`) and DTD/XXE hardening remain unaudited.
8. **Library scan / filesystem watcher (`LibraryMonitor`) & concurrent refresh races**: Real-time filesystem renames, moves, deletes during active library scans, duplicate item IDs, and metadata-refresh side effects on collections/playlists were not deeply explored.
9. **Media naming & parser fuzzing (`Emby.Naming`, `Emby.Photos`, `MediaBrowser.Providers`)**: Episode/movie filename parsing invariants (multi-episode, multi-version naming, Unicode/diacritics, special folders) and image processing/resizing resource bounds remain open for Round 2 property discovery.
10. **Browser / UI-visible stateful invariants (`$bombadil`)**: Round 1 focused on the Jellyfin 12.4.0 server codebase; client-visible UI invariants (e.g., stale browser cache after `PROP-03` rejected delete, SyncPlay UI desync on `PROP-18`, Continue Watching tile refresh on `PROP-05`/`PROP-07`, and UI permission visibility) should be paired with server tests when executing Round 2 with `$bombadil`.
