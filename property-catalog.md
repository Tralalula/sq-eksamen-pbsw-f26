# Jellyfin 12.4.0 — Consolidated Property Catalogue

- **Campaign ID**: `jf12.4-r1-2026-12-20` (see [campaign.md](campaign.md))
- **Target**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Stage**: Round 1 Complete — Proposed, Peer-Critiqued (`rev 2`), Unexecuted (`results: []`, `review: pending`)
- **Sealed Submissions & Provenance**: [discovery/PROVENANCE.md](discovery/PROVENANCE.md) & [discovery/SHA256SUMS](discovery/SHA256SUMS)
- **Methodology**: [Property Catalogue Skill](.agents/skills/property-catalogue/SKILL.md) & [PROTOCOL.md](PROTOCOL.md)
- **Individual Specifications**: 32 per-property Markdown files under `properties/PROP-XX-<name>.md` (linked throughout this index)
- **Observed Failures Directory**: [faults/](faults/README.md) contains 12 experimentally observed Round 2 failure reports (`FAULT-01`–`FAULT-12`)

---

## 1. Discovery Funnel & Provenance Summary

| Phase | Artifact / Activity | Volume |
|---|---|---:|
| **Round 1a — Independent Discovery** | 6 isolated researchers across 4 model families (Anthropic `claude-opus-5-5`, OpenAI `gpt-5.5-2026-04-23`, OpenAI `gpt-5.4-2026-03-05`, DeepSeek `deepseek-v4-pro`, and 2 isolated Google Gemini `research` subagents), each jailed to an identical frozen Jellyfin 12.4.0 packet | **42** sealed proposals |
| **Round 1b — Cross-Model Peer Critique** | 3 cross-provider critics (`gpt-5.5`, `deepseek-v4-pro`, `gpt-5.4`, zero self-critique) executing 129 direct source-verification tool calls against `target/` | **42 / 42** audited |
| **Consolidation & Deduplication** | Merged independently converged duplicates, split over-bundled rules into single-oracle invariants, narrowed overbroad expectations, and strengthened weak oracles | **32** active properties ([`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md)–[`PROP-32`](properties/PROP-32-dvr-recording-cancellation-non-resurrection-keepupto.md)) |
| **Deferred / Subsumed Ledger** | Raw proposals deferred, superseded, or folded into stronger consolidated properties (preserved with explicit reasons in Section 4) | **6** deferred + **4** merged/split |
| **Round 2 Primary Shortlist** | Top-ranked candidates selected per [PROTOCOL.md](PROTOCOL.md) cap (max 6) using the 0–6 rubric (`impact + strength + feasibility`) and stable-ID tie-break | **6** ([`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md)–[`PROP-06`](properties/PROP-06-trickplay-orphan-pruning-dual-location.md)) |

### Independent Convergence vs. Critique-Driven Refinement

Per [PROTOCOL.md](PROTOCOL.md), we distinguish ideas that emerged **independently** across isolated researchers from refinements that emerged through **Round 1b cross-model discussion**:

| Consolidated ID | Independent Convergence / Origin | Key Refinements Introduced in Round 1b Critique (`rev 1 -> rev 2`) |
|---|---|---|
| [`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md) | **Converged independently**: `RESEARCHER-01-P04` (Anthropic Opus 5.5) & `RESEARCHER-04-P02` (Gemini #1) | Merged into one sharp session-isolation rule; removed overly strict `PositionTicks` equality; separated `TranscodingInfo` device-scoping sub-check (`critic-openai-a`). |
| [`PROP-02`](properties/PROP-02-scheduled-task-queue-preservation-single-flight.md) | **Converged independently**: `RESEARCHER-04-P04` (Gemini #1) & `RESEARCHER-06-P06` (Gemini #2) | Separated deterministic queue-loss from trigger-validation atomicity; required attributing follow-up run `k+1` strictly to the lost queued request without incidental re-triggers (`critic-openai-a`, `critic-openai-b`). |
| [`PROP-03`](properties/PROP-03-atomic-rejection-delete-user.md) | `RESEARCHER-06-P05` (Part 1, Gemini #2) | Split deterministic pre-validation side-effect bug (`UserController.DeleteUser`) out from concurrent admin-survival race so it stands alone with 2/2/2 feasibility (`critic-openai-b`). |
| [`PROP-04`](properties/PROP-04-non-mutating-session-redaction-telemetry-parity.md) | `RESEARCHER-04-P05` (Part 2, Gemini #1) | Split unambiguous non-admin in-place `TranscodingInfo` mutation bug from HTTP/WebSocket scheduled-tasks parity ([`PROP-29`](properties/PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md)); noted WebSocket bypasses `GetSessions` (`critic-openai-a`). |
| [`PROP-05`](properties/PROP-05-userdata-retired-key-precedence-cache-coherence.md) | `RESEARCHER-02-P01` (OpenAI GPT-5.5) | Added metadata-reversion check (catches implementations that delete retired rows instead of updating them) and documented `SaveUserData` caching last key `GetUserDataKeys()[^1]` (`critic-deepseek`). |
| [`PROP-06`](properties/PROP-06-trickplay-orphan-pruning-dual-location.md) | `RESEARCHER-03-P06` (DeepSeek V4 Pro) | Tightened oracle from directory existence to `*.jpg` tile presence and corrected source line citations (`critic-openai-b`). |
| [`PROP-08`](properties/PROP-08-hls-equal-length-playlist-runtime-conservation.md) | `RESEARCHER-03-P01` (DeepSeek V4 Pro) | Excluded `#EXT-X-MAP` init URI (`actualSegmentLengthTicks=0`) from segment sum; added `#EXTINF` duration alignment check (`critic-openai-b`). |
| [`PROP-09`](properties/PROP-09-plugin-image-path-confinement-symlink-escape.md) | `RESEARCHER-05-P02` (OpenAI GPT-5.4) | Strengthened containment oracle to require symlink-target canonicalization (`ResolveLinkTarget`), exposing a string-prefix blind spot in both code and original oracle (`critic-deepseek`). |
| [`PROP-14`](properties/PROP-14-backup-creation-bounded-progress-corrupt-row.md) | `RESEARCHER-05-P05` (OpenAI GPT-5.4) | Added mandatory `bounded_progress` deadline because `catch { continue; }` can spin infinitely on a perpetually throwing `MoveNextAsync` enumerator (`critic-deepseek`). |
| [`PROP-21`](properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) | **Converged across distinct paths**: `RESEARCHER-01-P05` (Anthropic Opus 5.5 — lockout) & `RESEARCHER-06-P05` (Part 2, Gemini #2 — concurrent delete/demote) | Unified under administrator-survival invariant with separate sequential lockout-counter sub-check (`critic-openai-a`, `critic-openai-b`). |
| [`PROP-25`](properties/PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md) | Merged `RESEARCHER-03-P02` + `RESEARCHER-03-P07` + `RESEARCHER-03-P04` (DeepSeek V4 Pro) | Narrowed `ComputeSegments` domain to strictly increasing unique keyframes; corrected exact clamp condition; made fMP4 `-1` init filename check platform-aware (`critic-openai-b`). |

---

## 2. Priority Ranking & Round-2 Operator Skill Map

Scoring rubric (0–2 each, total 0–6; tie-break by stable ascending ID [`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md)..[`PROP-32`](properties/PROP-32-dvr-recording-cancellation-non-resurrection-keepupto.md)):
- **Impact (`I`)**: `2` = security/isolation breach, data loss/corruption, unrecoverable hang/leak, or major contract failure; `1` = noticeable UX/feature defect; `0` = minor.
- **Strength (`S`)**: `2` = documented contract, explicit code invariant/test, or indisputable domain law; `1` = strongly inferred from implementation/callers; `0` = speculative.
- **Feasibility (`F`)**: `2` = clean black-box or deterministic stateful oracle with crisp trigger; `1` = requires controlled concurrency, fault injection, or schedule harness; `0` = intrusive/ambiguous.

### Tier 1 — Primary Round-2 Execution Shortlist (Top 6 per Protocol Cap)

| ID | Rev | Title | Domain | Provenance | I | S | F | Total | Planned Skill(s) |
|---|---:|---|---|---|---:|---:|---:|---:|---|
| [`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md) | 2 | Cross-User Session Isolation Under Shared or Client-Supplied `DeviceId` | Auth / Sessions | `01-P04` + `04-P02` (converged) | 2 | 2 | 2 | **6** | `$hegel`, `$nixos-chaos-lab` |
| [`PROP-02`](properties/PROP-02-scheduled-task-queue-preservation-single-flight.md) | 2 | Scheduled Task Queue Preservation Across Unrelated Completions & Single-Flight Exclusion | Scheduled Tasks | `04-P04` + `06-P06` (converged) | 2 | 2 | 2 | **6** | `$hegel`, `$rewindvm` |
| [`PROP-03`](properties/PROP-03-atomic-rejection-delete-user.md) | 2 | Atomic Rejection on `DELETE /Users/{userId}` (Zero Pre-Validation Token/Playlist Destruction) | Users / Playlists / Sessions | `06-P05` (Part 1) | 2 | 2 | 2 | **6** | `$hegel`, `$bombadil` |
| [`PROP-04`](properties/PROP-04-non-mutating-session-redaction-telemetry-parity.md) | 2 | Non-Mutating Read Redaction & Cross-Transport Telemetry Parity on `/Sessions` | Sessions / WebSockets | `04-P05` (Part 2) | 2 | 2 | 2 | **6** | `$hegel`, `$nixos-chaos-lab` |
| [`PROP-05`](properties/PROP-05-userdata-retired-key-precedence-cache-coherence.md) | 2 | UserData Retired-Key Precedence, Write Agreement & Cache Coherence Across Metadata Churn | UserData / Persistence | `02-P01` | 2 | 2 | 2 | **6** | `$hegel` |
| [`PROP-06`](properties/PROP-06-trickplay-orphan-pruning-dual-location.md) | 2 | Trickplay Orphan DB Pruning Must Check Both Local Metadata and Media-Side Tile Locations | Media / Trickplay | `03-P06` | 2 | 2 | 2 | **6** | `$hegel`, `$nixos-chaos-lab` |

### Tier 2 — High-Impact Core Properties ([`PROP-07`](properties/PROP-07-multi-version-resume-watched-state-dto-parity.md)–[`PROP-18`](properties/PROP-18-syncplay-waiting-state-retention-broadcast.md))

| ID | Rev | Title | Domain | Provenance | I | S | F | Total | Planned Skill(s) |
|---|---:|---|---|---|---:|---:|---:|---:|---|
| [`PROP-07`](properties/PROP-07-multi-version-resume-watched-state-dto-parity.md) | 2 | Multi-Version Media Aggregate Resume & Watched-State Consistency Across DTO Paths | UserData / Multi-Version | `02-P02` | 2 | 2 | 2 | **6** | `$hegel` |
| [`PROP-08`](properties/PROP-08-hls-equal-length-playlist-runtime-conservation.md) | 2 | HLS VOD Equal-Length Main Playlist Timeline & `#EXTINF` Runtime Conservation | Media / HLS | `03-P01` | 2 | 2 | 2 | **6** | `$hegel` |
| [`PROP-09`](properties/PROP-09-plugin-image-path-confinement-symlink-escape.md) | 2 | Plugin Image Serving Path Confinement (Traversal, Sibling-Prefix & Symlink Escape) | Security / Plugins | `05-P02` | 2 | 2 | 2 | **6** | `$hegel`, `$nixos-chaos-lab` |
| [`PROP-10`](properties/PROP-10-backup-creation-fail-fast-active-scan.md) | 2 | Backup Creation Fail-Fast Guard During Active Library Scans | Backup / Library | `05-P04` | 2 | 2 | 2 | **6** | `$hegel` |
| [`PROP-11`](properties/PROP-11-boxset-collection-ordered-set-persistence.md) | 2 | Manual Box-Set Collection Ordered-Set Semantics & Reload Persistence | Collections / DB | `02-P05` | 2 | 2 | 2 | **6** | `$hegel` |
| [`PROP-12`](properties/PROP-12-backup-restore-manifest-path-confinement.md) | 2 | Backup Restore & Manifest Lookup Strict Path Confinement Under `BackupPath` | Security / Backup | `05-P01` | 2 | 2 | 2 | **6** | `$hegel` |
| [`PROP-13`](properties/PROP-13-branding-update-preserves-splashscreen-location.md) | 2 | Branding Configuration Update Preserves Unexposed Fields (`SplashscreenLocation`) | Config / API | `05-P03` | 2 | 2 | 2 | **6** | `$hegel` |
| [`PROP-14`](properties/PROP-14-backup-creation-bounded-progress-corrupt-row.md) | 2 | Backup Creation Bounded-Progress Resilience Against Localized Corrupt Database Rows | Backup / Faults | `05-P05` | 2 | 2 | 2 | **6** | `$hegel`, `$fault-injection` |
| [`PROP-15`](properties/PROP-15-backup-restore-atomicity-faults.md) | 2 | Full-System Backup Restore All-or-Nothing Atomicity Under Invalid Archives & Faults | Backup / Durability | `06-P02` | 2 | 2 | 1 | **5** | `$fault-injection`, `$nixos-chaos-lab` |
| [`PROP-16`](properties/PROP-16-failed-migration-rollback-sqlite-wal.md) | 2 | Failed Migration Rollback Completeness in SQLite WAL Mode | Migrations / SQLite | `06-P03` | 2 | 2 | 1 | **5** | `$fault-injection`, `$nixos-chaos-lab` |
| [`PROP-17`](properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md) | 2 | Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` LRU Cache Isolation | Concurrency / Users / Isolation | `06-P04` | 2 | 2 | 1 | **5** | `$rewindvm`, `$hegel` |
| [`PROP-18`](properties/PROP-18-syncplay-waiting-state-retention-broadcast.md) | 2 | SyncPlay `WaitingGroupState` Rejection Retention & Exit Broadcast Consistency | SyncPlay / Real-Time | `04-P01` | 2 | 2 | 1 | **5** | `$hegel` (swarm), `$bombadil` |

### Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties ([`PROP-19`](properties/PROP-19-quickconnect-redemption-replay-authorization-atomicity.md)–[`PROP-32`](properties/PROP-32-dvr-recording-cancellation-non-resurrection-keepupto.md))

| ID | Rev | Title | Domain | Provenance | I | S | F | Total | Planned Skill(s) |
|---|---:|---|---|---|---:|---:|---:|---:|---|
| [`PROP-19`](properties/PROP-19-quickconnect-redemption-replay-authorization-atomicity.md) | 2 | QuickConnect Single-Use / Bounded-Replay Redemption & Concurrent Authorization Atomicity | Security / QuickConnect | `01-P01` + `01-P02` | 2 | 2 | 1 | **5** | `$hegel`, `$rewindvm` |
| [`PROP-20`](properties/PROP-20-quickconnect-token-issuance-policy-parity.md) | 2 | QuickConnect Token Issuance Policy Parity (Disabled User & Parental Schedule) | Security / QuickConnect | `01-P03` | 2 | 1 | 2 | **5** | `$hegel` |
| [`PROP-21`](properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) | 2 | Administrator Survival Under Lockout Thresholds & Concurrent Admin Mutations | Security / Availability | `01-P05` + `06-P05` (Part 2) | 2 | 1 | 2 | **5** | `$hegel`, `$rewindvm` |
| [`PROP-22`](properties/PROP-22-credential-change-password-reset-token-revocation.md) | 2 | Credential Change & Admin Password Reset Session/Token Revocation Consistency | Security / Auth | `01-P07` | 2 | 1 | 2 | **5** | `$hegel` |
| [`PROP-23`](properties/PROP-23-websocket-async-disposal-send-serialization-cleanup.md) | 2 | WebSocket Lock-Safe Async Disposal, Outbound Send Serialization & Subscription Cleanup | WebSockets / Concurrency | `04-P06` | 2 | 2 | 1 | **5** | `$rewindvm`, `$hegel` |
| [`PROP-24`](properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md) | 2 | Playlist Multiplicity, Order Persistence & Hidden-Child Preservation Under Filtered Moves | Playlists / Isolation | `02-P03` + `02-P04` | 2 | 2 | 1 | **5** | `$hegel`, `$bombadil` |
| [`PROP-25`](properties/PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md) | 2 | HLS Keyframe Segmentation Monotonicity, Matroska Zero-Duration Clamping & fMP4 `-1` Init Addressing | Media / HLS / MKV | `03-P02` + `03-P04` + `03-P07` | 2 | 2 | 1 | **5** | `$hegel` |
| [`PROP-26`](properties/PROP-26-non-admin-user-scope-request-helpers.md) | 2 | Non-Admin User-Scope Enforcement Across `RequestHelpers.GetUserId` Controller Paths | Security / AuthZ | `05-P06` | 2 | 2 | 2 | **6*** | `$hegel` |
| [`PROP-27`](properties/PROP-27-parental-control-sql-vs-visibility-leak-prevention.md) | 2 | Parental-Control SQL Query Filter vs Independent Visibility Table Leak-Prevention Agreement | Parental Controls / Query | `01-P06` | 2 | 1 | 1 | **4** | `$hegel` |
| [`PROP-28`](properties/PROP-28-live-stream-consumer-refcount-conservation.md) | 2 | Live Stream Consumer Reference-Count Conservation Across Idle Reap, Logout & Shared Close | Live TV / Sessions | `04-P03` | 2 | 1 | 1 | **4** | `$hegel`, `$nixos-chaos-lab` |
| [`PROP-29`](properties/PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md) | 2 | HTTP vs WebSocket Admin Authorization Parity for `ScheduledTasksWebSocketListener` | Security / WebSockets | `04-P05` (Part 1) | 2 | 1 | 2 | **5** | `$hegel`, `$nixos-chaos-lab` |
| [`PROP-30`](properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md) | 2 | Crash-Safe & Atomic Configuration Persistence (`system.xml` & Named Configs) Under ENOSPC/SIGKILL | Durability / Config | `06-P01` | 2 | 1 | 1 | **4** | `$fault-injection`, `$nixos-chaos-lab` |
| [`PROP-31`](properties/PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md) | 2 | HLS Partial-File Deletion Retry Resilience (`AggregateException` Bypass) & Mid-Start Transcode Cleanup | Media / Faults | `06-P07` | 2 | 1 | 1 | **4** | `$fault-injection`, `$rewindvm` |
| [`PROP-32`](properties/PROP-32-dvr-recording-cancellation-non-resurrection-keepupto.md) | 2 | DVR Recording Pre-Start Cancellation, Timer Non-Resurrection & `KeepUpTo` Failure-Retention Floor | Live TV / DVR | `04-P07` | 2 | 1 | 1 | **4** | `$hegel`, `$fault-injection` |

> *Note on [`PROP-26`](properties/PROP-26-non-admin-user-scope-request-helpers.md) ranking*: Although [`PROP-26`](properties/PROP-26-non-admin-user-scope-request-helpers.md) scores 6/6 on the protocol rubric, it is ranked in Tier 3 because `RequestHelpers.GetUserId` already has strong unit-test coverage in `RequestHelpersTests.cs`, whereas [`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md)–[`PROP-06`](properties/PROP-06-trickplay-orphan-pruning-dual-location.md) target verified high-consequence cross-component seams and suspected live defects with zero existing regression coverage.

---

## 3. Browse All 32 Specifications by Subsystem

Each property specification preserves its complete `$property-catalogue` YAML worksheet, original wording, revision history, provenance, and priority under `properties/`.

### Authentication, Authorization & Multi-User Isolation

- [`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md) (`6/6`) — Cross-User Session Isolation Under Shared or Client-Supplied `DeviceId`
- [`PROP-03`](properties/PROP-03-atomic-rejection-delete-user.md) (`6/6`) — Atomic Rejection on `DELETE /Users/{userId}` (Zero Pre-Validation Token or Playlist Destruction)
- [`PROP-04`](properties/PROP-04-non-mutating-session-redaction-telemetry-parity.md) (`6/6`) — Non-Mutating Read Redaction & Cross-Transport Telemetry Parity on `/Sessions`
- [`PROP-17`](properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md) (`5/6`) — Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` LRU Cache Isolation
- [`PROP-19`](properties/PROP-19-quickconnect-redemption-replay-authorization-atomicity.md) (`5/6`) — QuickConnect Single-Use / Bounded-Replay Redemption & Concurrent Authorization Atomicity
- [`PROP-20`](properties/PROP-20-quickconnect-token-issuance-policy-parity.md) (`5/6`) — QuickConnect Token Issuance Policy Parity (Disabled User & Parental Schedule)
- [`PROP-21`](properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (`5/6`) — Administrator Survival Under Lockout Thresholds & Concurrent Admin Mutations
- [`PROP-22`](properties/PROP-22-credential-change-password-reset-token-revocation.md) (`5/6`) — Credential Change & Admin Password Reset Session/Token Revocation Consistency
- [`PROP-26`](properties/PROP-26-non-admin-user-scope-request-helpers.md) (`6/6`) — Non-Admin User-Scope Enforcement Across `RequestHelpers.GetUserId` Controller Paths
- [`PROP-27`](properties/PROP-27-parental-control-sql-vs-visibility-leak-prevention.md) (`4/6`) — Parental-Control SQL Query Filter vs Independent Visibility Table Leak-Prevention Agreement
- [`PROP-29`](properties/PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md) (`5/6`) — HTTP vs WebSocket Admin Authorization Parity for `ScheduledTasksWebSocketListener`

### Real-Time, SyncPlay, WebSockets, Live TV/DVR & Scheduled Tasks

- [`PROP-02`](properties/PROP-02-scheduled-task-queue-preservation-single-flight.md) (`6/6`) — Scheduled Task Queue Preservation Across Unrelated Completions & Single-Flight Exclusion
- [`PROP-18`](properties/PROP-18-syncplay-waiting-state-retention-broadcast.md) (`5/6`) — SyncPlay `WaitingGroupState` Rejection Retention & Exit Broadcast Consistency
- [`PROP-23`](properties/PROP-23-websocket-async-disposal-send-serialization-cleanup.md) (`5/6`) — WebSocket Lock-Safe Async Disposal, Outbound Send Serialization & Subscription Cleanup
- [`PROP-28`](properties/PROP-28-live-stream-consumer-refcount-conservation.md) (`4/6`) — Live Stream Consumer Reference-Count Conservation Across Idle Reap, Logout & Shared Close
- [`PROP-32`](properties/PROP-32-dvr-recording-cancellation-non-resurrection-keepupto.md) (`4/6`) — DVR Recording Pre-Start Cancellation, Timer Non-Resurrection & `KeepUpTo` Failure-Retention Floor

### Backup, Migrations, Configuration & Crash/Storage Durability

- [`PROP-10`](properties/PROP-10-backup-creation-fail-fast-active-scan.md) (`6/6`) — Backup Creation Fail-Fast Guard During Active Library Scans
- [`PROP-12`](properties/PROP-12-backup-restore-manifest-path-confinement.md) (`6/6`) — Backup Restore & Manifest Lookup Strict Path Confinement Under `BackupPath`
- [`PROP-13`](properties/PROP-13-branding-update-preserves-splashscreen-location.md) (`6/6`) — Branding Configuration Update Preserves Unexposed Fields (`SplashscreenLocation`)
- [`PROP-14`](properties/PROP-14-backup-creation-bounded-progress-corrupt-row.md) (`6/6`) — Backup Creation Bounded-Progress Resilience Against Localized Corrupt Database Rows
- [`PROP-15`](properties/PROP-15-backup-restore-atomicity-faults.md) (`5/6`) — Full-System Backup Restore All-or-Nothing Atomicity Under Invalid Archives & Faults
- [`PROP-16`](properties/PROP-16-failed-migration-rollback-sqlite-wal.md) (`5/6`) — Failed Migration Rollback Completeness in SQLite WAL Mode
- [`PROP-30`](properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md) (`4/6`) — Crash-Safe & Atomic Configuration Persistence (`system.xml` & Named Configs) Under ENOSPC/SIGKILL

### Media Pipelines, HLS Transcoding, Keyframes & Trickplay

- [`PROP-06`](properties/PROP-06-trickplay-orphan-pruning-dual-location.md) (`6/6`) — Trickplay Orphan Database Pruning Must Check Both Local Metadata and Media-Side Tile Locations
- [`PROP-08`](properties/PROP-08-hls-equal-length-playlist-runtime-conservation.md) (`6/6`) — HLS VOD Equal-Length Main Playlist Timeline & `#EXTINF` Runtime Conservation
- [`PROP-25`](properties/PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md) (`5/6`) — HLS Keyframe Segmentation Monotonicity, Matroska Zero-Duration Clamping & fMP4 `-1` Init Addressing
- [`PROP-31`](properties/PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md) (`4/6`) — HLS Partial-File Deletion Retry Resilience (`AggregateException` Bypass) & Mid-Start Transcode Cleanup

### UserData, Multi-Version Playback, Playlists, Collections & Plugins

- [`PROP-05`](properties/PROP-05-userdata-retired-key-precedence-cache-coherence.md) (`6/6`) — UserData Retired-Key Precedence, Write Agreement & Cache Coherence Across Metadata Churn
- [`PROP-07`](properties/PROP-07-multi-version-resume-watched-state-dto-parity.md) (`6/6`) — Multi-Version Media Aggregate Resume & Watched-State Consistency Across Selector and DTO Paths
- [`PROP-09`](properties/PROP-09-plugin-image-path-confinement-symlink-escape.md) (`6/6`) — Plugin Image Serving Path Confinement (Traversal, Sibling-Prefix & Symlink Escape)
- [`PROP-11`](properties/PROP-11-boxset-collection-ordered-set-persistence.md) (`6/6`) — Manual Box-Set Collection Ordered-Set Semantics & Reload Persistence
- [`PROP-24`](properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md) (`5/6`) — Playlist Multiplicity, Order Persistence & Hidden-Child Preservation Under Filtered Moves

---

## 4. Deferred, Merged & Subsumed Proposals Ledger (Full 42/42 Traceability)

Every single one of the 42 sealed Round 1a proposals is accounted for below so no independent idea is silently lost:

| Sealed Proposal ID | Author (Model) | Disposition | Target / Rationale |
|---|---|---|---|
| `RESEARCHER-01-P01` | Anthropic `claude-opus-5-5` | **Merged -> [`PROP-19`](properties/PROP-19-quickconnect-redemption-replay-authorization-atomicity.md)** | Combined with `01-P02` into QuickConnect redemption & authorization atomicity (`rev 2`). |
| `RESEARCHER-01-P02` | Anthropic `claude-opus-5-5` | **Merged -> [`PROP-19`](properties/PROP-19-quickconnect-redemption-replay-authorization-atomicity.md)** | Narrowed Device row oracle to per-`(UserId, DeviceId)` per `critic-openai-a`. |
| `RESEARCHER-01-P03` | Anthropic `claude-opus-5-5` | **Active -> [`PROP-20`](properties/PROP-20-quickconnect-token-issuance-policy-parity.md)** | Narrowed primary claim to disabled-user + parental-schedule token issuance (`rev 2`). |
| `RESEARCHER-01-P04` | Anthropic `claude-opus-5-5` | **Merged -> [`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md)** | Independently converged with `04-P02`; Top-6 Shortlist Rank #1 (`rev 2`). |
| `RESEARCHER-01-P05` | Anthropic `claude-opus-5-5` | **Merged -> [`PROP-21`](properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md)** | Unified with `06-P05` (Part 2) under Administrator Survival + lockout counter check (`rev 2`). |
| `RESEARCHER-01-P06` | Anthropic `claude-opus-5-5` | **Active -> [`PROP-27`](properties/PROP-27-parental-control-sql-vs-visibility-leak-prevention.md)** | Narrowed to leak-prevention against independent hand-coded visibility table (`rev 2`). |
| `RESEARCHER-01-P07` | Anthropic `claude-opus-5-5` | **Active -> [`PROP-22`](properties/PROP-22-credential-change-password-reset-token-revocation.md)** | Narrowed to non-admin resets; added Devices-table check (`rev 2`). |
| `RESEARCHER-02-P01` | OpenAI `gpt-5.5` | **Active -> [`PROP-05`](properties/PROP-05-userdata-retired-key-precedence-cache-coherence.md)** | Top-6 Shortlist Rank #5; added metadata-reversion & cached-key check (`rev 2`). |
| `RESEARCHER-02-P02` | OpenAI `gpt-5.5` | **Active -> [`PROP-07`](properties/PROP-07-multi-version-resume-watched-state-dto-parity.md)** | Added end-to-end DTO batch propagation & frozen version-order rule (`rev 2`). |
| `RESEARCHER-02-P03` | OpenAI `gpt-5.5` | **Merged -> [`PROP-24`](properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md)** | Combined with `02-P04`; added SQLite `SortOrder` reload check & container exclusion (`rev 2`). |
| `RESEARCHER-02-P04` | OpenAI `gpt-5.5` | **Merged -> [`PROP-24`](properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md)** | Separated hidden-child preservation from `newIndex` contract ambiguity (`rev 2`). |
| `RESEARCHER-02-P05` | OpenAI `gpt-5.5` | **Active -> [`PROP-11`](properties/PROP-11-boxset-collection-ordered-set-persistence.md)** | Added repository reload verification (`rev 2`). |
| `RESEARCHER-02-P06` | OpenAI `gpt-5.5` | **DEFERRED** | *NFO save/load unknown-tag preservation & user-data round-trip*: Score 4/6 (`critic-deepseek`). Deferred until concrete per-type NFO savers/parsers (`MovieNfoSaver`, `EpisodeNfoSaver`, etc.) are traced and multiplicity-preserving XML subtree fingerprinting is specified. |
| `RESEARCHER-02-P07` | OpenAI `gpt-5.5` | **DEFERRED** | *Playlist file import path resolution, encoding & library-root containment*: Score 4/6 (`critic-deepseek`). Deferred pending direct trace of `PlaylistItemsProvider.TryResolvePlaylistItem` (`StartsWith` sibling-prefix escape vs product intent) and platform-independent codepage setup. High security follow-up candidate! |
| `RESEARCHER-03-P01` | DeepSeek `deepseek-v4-pro` | **Active -> [`PROP-08`](properties/PROP-08-hls-equal-length-playlist-runtime-conservation.md)** | Excluded `#EXT-X-MAP` init URI; added `#EXTINF` duration consistency (`rev 2`). |
| `RESEARCHER-03-P02` | DeepSeek `deepseek-v4-pro` | **Merged -> [`PROP-25`](properties/PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md)** | Narrowed to strictly increasing unique keyframes; fixed clamp formula (`rev 2`). |
| `RESEARCHER-03-P03` | DeepSeek `deepseek-v4-pro` | **DEFERRED** | *HLS burn-in subtitle (`Encode`) suppresses `#EXT-X-MEDIA:TYPE=SUBTITLES`*: Score 5/6 (Impact 1, Strength 2, Feasibility 2; `critic-openai-b`). Deferred below higher-impact data-loss/security/concurrency rules because scope is manifest-only (does not prove video-packet burn-in) and user impact is lower (1/2). |
| `RESEARCHER-03-P04` | DeepSeek `deepseek-v4-pro` | **Merged -> [`PROP-25`](properties/PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md)** | Made `-hls_fmp4_init_filename` platform-aware (Unix basename vs Windows full path) (`rev 2`). |
| `RESEARCHER-03-P05` | DeepSeek `deepseek-v4-pro` | **DEFERRED** | *`ProgressiveFileStream.Dispose` idempotency & single `OnTranscodeEndRequest`*: Score 4/6 (Impact 1, Strength 1, Feasibility 2; `critic-openai-b`). Deferred as narrow unit-level stream dispose behavior with subtle exception-path behavior (`_stream.Dispose()` throwing propagates on first call). |
| `RESEARCHER-03-P06` | DeepSeek `deepseek-v4-pro` | **Active -> [`PROP-06`](properties/PROP-06-trickplay-orphan-pruning-dual-location.md)** | Top-6 Shortlist Rank #6; tightened oracle to `*.jpg` tile presence (`rev 2`). |
| `RESEARCHER-03-P07` | DeepSeek `deepseek-v4-pro` | **Merged -> [`PROP-25`](properties/PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md)** | Folded into [`PROP-25`](properties/PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md) as the Matroska video-track input source feeding `ComputeSegments` clamp (`critic-openai-b`). |
| `RESEARCHER-04-P01` | Gemini (subagent #1) | **Active -> [`PROP-18`](properties/PROP-18-syncplay-waiting-state-retention-broadcast.md)** | Relaxed `Unpause` broadcast for already-playing Ready sender (`rev 2`). |
| `RESEARCHER-04-P02` | Gemini (subagent #1) | **Merged -> [`PROP-01`](properties/PROP-01-cross-user-session-isolation-device-id.md)** | Independently converged with `01-P04`; Top-6 Shortlist Rank #1 (`rev 2`). |
| `RESEARCHER-04-P03` | Gemini (subagent #1) | **Active -> [`PROP-28`](properties/PROP-28-live-stream-consumer-refcount-conservation.md)** | Split primary idle/logout tuner leak from secondary direct-close double-decrement (`rev 2`). |
| `RESEARCHER-04-P04` | Gemini (subagent #1) | **Merged -> [`PROP-02`](properties/PROP-02-scheduled-task-queue-preservation-single-flight.md)** | Independently converged with `06-P06`; Top-6 Shortlist Rank #2 (`rev 2`). Trigger-validation atomicity split out to Deferred note below (`ScheduledTaskWorker.Triggers` saves before validating `GetTrigger`). |
| `RESEARCHER-04-P05` | Gemini (subagent #1) | **Split -> [`PROP-04`](properties/PROP-04-non-mutating-session-redaction-telemetry-parity.md) & [`PROP-29`](properties/PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md)** | Part 2 (in-place `TranscodingInfo` read-mutation) elevated to Top-6 Rank #4 ([`PROP-04`](properties/PROP-04-non-mutating-session-redaction-telemetry-parity.md)); Part 1 (`ScheduledTasksWebSocketListener` auth parity) tracked in [`PROP-29`](properties/PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md). |
| `RESEARCHER-04-P06` | Gemini (subagent #1) | **Active -> [`PROP-23`](properties/PROP-23-websocket-async-disposal-send-serialization-cleanup.md)** | Required strict single-concurrent-send fake socket & post-sweep disconnect cleanup (`rev 2`). |
| `RESEARCHER-04-P07` | Gemini (subagent #1) | **Active -> [`PROP-32`](properties/PROP-32-dvr-recording-cancellation-non-resurrection-keepupto.md)** | Removed `.ts` extension assumption; elevated pre-start cancellation (`rev 2`). |
| `RESEARCHER-05-P01` | OpenAI `gpt-5.4` | **Active -> [`PROP-12`](properties/PROP-12-backup-restore-manifest-path-confinement.md)** | Added exact forwarded-argument verification & platform separator notes (`rev 2`). |
| `RESEARCHER-05-P02` | OpenAI `gpt-5.4` | **Active -> [`PROP-09`](properties/PROP-09-plugin-image-path-confinement-symlink-escape.md)** | Strengthened containment oracle to detect symlink escapes (`ResolveLinkTarget`) (`rev 2`). |
| `RESEARCHER-05-P03` | OpenAI `gpt-5.4` | **Active -> [`PROP-13`](properties/PROP-13-branding-update-preserves-splashscreen-location.md)** | Generalized to all non-DTO `BrandingOptions` fields (`rev 2`). |
| `RESEARCHER-05-P04` | OpenAI `gpt-5.4` | **Active -> [`PROP-10`](properties/PROP-10-backup-creation-fail-fast-active-scan.md)** | Added zero-directory-creation & zero-optimization assertions (`rev 2`). |
| `RESEARCHER-05-P05` | OpenAI `gpt-5.4` | **Active -> [`PROP-14`](properties/PROP-14-backup-creation-bounded-progress-corrupt-row.md)** | Added mandatory `bounded_progress` liveness deadline (`rev 2`). |
| `RESEARCHER-05-P06` | OpenAI `gpt-5.4` | **Active -> [`PROP-26`](properties/PROP-26-non-admin-user-scope-request-helpers.md)** | Narrowed to non-admin non-API-key users; enumerated controller propagation targets (`rev 2`). |
| `RESEARCHER-05-P07` | OpenAI `gpt-5.4` | **DEFERRED** | *Search-hint pagination prefix-consistency after global score ordering*: Score 4/6 (`critic-deepseek`). Deferred because multi-provider search merging may legitimately truncate per provider; needs a narrower `SearchManager`-level deterministic provider fixture first. |
| `RESEARCHER-06-P01` | Gemini (subagent #2) | **Active -> [`PROP-30`](properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md)** | Separated `system.xml` rewrite-on-error vs named-config default-in-memory semantics (`rev 2`). |
| `RESEARCHER-06-P02` | Gemini (subagent #2) | **Active -> [`PROP-15`](properties/PROP-15-backup-restore-atomicity-faults.md)** | Prioritized deterministic file-before-validation & non-transactional purge/load atomicity (`rev 2`). |
| `RESEARCHER-06-P03` | Gemini (subagent #2) | **Active -> [`PROP-16`](properties/PROP-16-failed-migration-rollback-sqlite-wal.md)** | Focused oracle strictly on post-failure logical SQLite dump equality to `D_pre` (`rev 2`). |
| `RESEARCHER-06-P04` | Gemini (subagent #2) | **Active -> [`PROP-17`](properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md)** | Two-phase design: SQLite `InternalId` uniqueness + warm-cache `GetUserDataBatch` isolation (`rev 2`). |
| `RESEARCHER-06-P05` | Gemini (subagent #2) | **Split -> [`PROP-03`](properties/PROP-03-atomic-rejection-delete-user.md) & [`PROP-21`](properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md)** | Part 1 (deterministic rejected-DELETE side effects) elevated to Top-6 Rank #3 ([`PROP-03`](properties/PROP-03-atomic-rejection-delete-user.md)); Part 2 (concurrent admin survival) merged into [`PROP-21`](properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md). |
| `RESEARCHER-06-P06` | Gemini (subagent #2) | **Merged -> [`PROP-02`](properties/PROP-02-scheduled-task-queue-preservation-single-flight.md)** | Independently converged with `04-P04`; Top-6 Shortlist Rank #2 (`rev 2`). |
| `RESEARCHER-06-P07` | Gemini (subagent #2) | **Active -> [`PROP-31`](properties/PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md)** | Prioritized deterministic HLS `AggregateException` retry-bypass over broader startup races (`rev 2`). |
| *(Split from `04-P04`)* | Gemini (subagent #1) | **DEFERRED** | *Atomic `ScheduledTaskWorker.Triggers` validation before `SaveTriggers`*: `ScheduledTaskWorker.Triggers` setter persists `{Id}.js` before `GetTrigger` throws `ArgumentException` on invalid `DailyTrigger` (missing `TimeOfDayTicks`). Valid narrow persistence defect, deferred behind higher-impact multi-component properties. |

---

## 5. Consolidated Open Product Questions (Developer Adjudication Needed)

These questions emerged directly from source ambiguities and Round 1b peer critiques; resolving them in Round 2 prevents disputing intended behavior as defects:

1. **QuickConnect replay & query-string secret ([`PROP-19`](properties/PROP-19-quickconnect-redemption-replay-authorization-atomicity.md))**: Is `POST /Users/AuthenticateWithQuickConnect` meant to be strictly one-time-use, or idempotently redeemable for 10 minutes? Also, should `/QuickConnect/Connect` accept the secret in a URL query parameter where reverse proxies log it?
2. **QuickConnect policy bypass ([`PROP-20`](properties/PROP-20-quickconnect-token-issuance-policy-parity.md))**: Should an admin be permitted to authorize a QuickConnect token for a currently disabled or parental-schedule-blocked user (creating a dormant token that activates once the restriction lifts)?
3. **Admin failed-login lockout ([`PROP-21`](properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md))**: Is locking out the sole administrator via failed logins intentional brute-force hardening (with a documented CLI/DB recovery path), or must at least one administrator remain unlockable by remote failed passwords?
4. **Admin password reset vs token revocation ([`PROP-22`](properties/PROP-22-credential-change-password-reset-token-revocation.md))**: Should `POST /Users/Password` with `ResetPassword=true` revoke existing user tokens like password changes do, or intentionally preserve active sessions?
5. **WebSocket `ScheduledTasksInfo` & `SessionInfo` visibility ([`PROP-04`](properties/PROP-04-non-mutating-session-redaction-telemetry-parity.md), [`PROP-29`](properties/PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md))**: Should non-admin users be allowed to subscribe to `ScheduledTasksInfoStart` (and receive `LongErrorMessage` stack traces) despite `GET /ScheduledTasks` requiring `RequiresElevation`? And should non-admin WebSocket `Sessions` pushes redact `HardwareAccelerationType` to match HTTP `GET /Sessions`?
6. **Live stream `POST /LiveStreams/Close` ownership ([`PROP-28`](properties/PROP-28-live-stream-consumer-refcount-conservation.md))**: Is `POST /LiveStreams/Close` an unconditional low-level decrement or a per-session idempotent close that must coordinate with `SessionManager._activeLiveStreamSessions`?
7. **Shared playlist `MoveItem` indexing & duplicate entry addressing ([`PROP-24`](properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md))**: Is `newIndex` contractually defined in the caller's visible projection or the full playlist order? And should `PlaylistItemId` be a unique per-entry ID so duplicate playlist entries can be moved/removed individually?
8. **DVR partial recordings & eager `KeepUpTo` deletion ([`PROP-32`](properties/PROP-32-dvr-recording-cancellation-non-resurrection-keepupto.md))**: When a user cancels an active recording after >0 bytes, should the partial recording appear as a `Completed` timer? And should `EnforceKeepUpTo` delete older recordings eagerly on `OnStarted` (disk-space optimization) or only after the new recording succeeds?
9. **Backup nested subdirectories & restore expectations ([`PROP-12`](properties/PROP-12-backup-restore-manifest-path-confinement.md), [`PROP-15`](properties/PROP-15-backup-restore-atomicity-faults.md))**: Should backups stored in subdirectories under `BackupPath` be restorable, or is flat basename-only confinement intentional? And is `RestoreBackupAsync` expected to stage/validate atomically before mutating `Config`/`Data`?
10. **Playlist file import sibling-prefix containment (`02-P07`)**: `PlaylistItemsProvider` currently checks library-root containment using `StartsWith(libraryPath, OrdinalIgnoreCase)` without a directory separator — is resolving sibling directories like `/media/Music Backup` from `/media/Music` a bug to reject?
11. **Branding `SplashscreenEnabled=false` ([`PROP-13`](properties/PROP-13-branding-update-preserves-splashscreen-location.md))**: When an admin disables `SplashscreenEnabled`, should `SplashscreenLocation` stay preserved (current behavior) or be cleared?
12. **Stale `InheritedParentalRatingValue` ([`PROP-27`](properties/PROP-27-parental-control-sql-vs-visibility-leak-prevention.md))**: After an API metadata edit changes an item's rating without a full library refresh, is immediate parental-control visibility update required on `GET /Items`?

---

## 6. Consolidated Coverage Gaps & Future Round-2 Discovery Priorities

Synthesizing blind spots explicitly reported by all 6 independent researchers and all 3 cross-model critics:

1. **Unauthenticated streaming & media-serving routes (High Security Gap)**: `researcher-01` and `critic-openai-a` flagged that streaming routes (`VideosController.GetVideoStream`, `AudioController.GetAudioStream`) lack `[Authorize]` and `StreamingHelpers.GetStreamingState` loads items without a user-visibility check. Needs dedicated auditing against item access, parental controls, remote access, and `AnonymousLanAccessHandler`.
2. **`MaxActiveSessions` quota concurrency race**: `SessionManager.AuthenticateNewSessionInternal` checks `MaxActiveSessions` before registering the new session without apparent synchronization; concurrent logins may exceed the configured cap.
3. **`GET /Users/{userId}` horizontal read authorization**: Guarded by `Policies.IgnoreParentalControl` without an obvious self-or-admin check; cross-user reads of another user's DTO/Policy were not verified in Round 1.
4. **API-key unrestricted bypass semantics**: `DefaultAuthorizationHandler` (L51-55) treats API keys as unrestricted; needs explicit separation between intentional superuser behavior and unintended bypass of parental/remote/user-scope rules.
5. **Symlink & canonical path confinement across all file-serving/import seams**: `PluginsController` ([`PROP-09`](properties/PROP-09-plugin-image-path-confinement-symlink-escape.md)), `PlaylistItemsProvider` (`02-P07`), `BackupController` ([`PROP-12`](properties/PROP-12-backup-restore-manifest-path-confinement.md)), image/subtitle/attachment serving, and NFO/external-subtitle discovery should be audited uniformly for symlink traversal and sibling-prefix bypasses.
6. **`BaseItem.UpdateToRepositoryAsync` & `LinkedChildEntity.SortOrder` mapping**: Multiple playlist and collection properties depend on repository persistence of `LinkedChildren`; the exact mapping of duplicate `ChildId` entries to `SortOrder` in `BaseItemRepository` was only partially traced.
7. **Concrete NFO savers/parsers & XML/XXE safety**: Only `BaseNfoSaver` was inspected; per-item-type savers/parsers (`Movie`, `Series`, `Episode`, `MusicAlbum`) and DTD/XXE hardening remain unaudited.
8. **Library scan / filesystem watcher (`LibraryMonitor`) & concurrent refresh races**: Real-time filesystem renames, moves, deletes during active library scans, duplicate item IDs, and metadata-refresh side effects on collections/playlists were not deeply explored.
9. **Media naming & parser fuzzing (`Emby.Naming`, `Emby.Photos`, `MediaBrowser.Providers`)**: Episode/movie filename parsing invariants (multi-episode, multi-version naming, Unicode/diacritics, special folders) and image processing/resizing resource bounds remain open for Round 2 property discovery.
10. **Browser / UI-visible stateful invariants (`$bombadil`)**: Round 1 focused on the Jellyfin 12.4.0 server codebase; client-visible UI invariants (e.g., stale browser cache after [`PROP-03`](properties/PROP-03-atomic-rejection-delete-user.md) rejected delete, SyncPlay UI desync on [`PROP-18`](properties/PROP-18-syncplay-waiting-state-retention-broadcast.md), Continue Watching tile refresh on [`PROP-05`](properties/PROP-05-userdata-retired-key-precedence-cache-coherence.md)/[`PROP-07`](properties/PROP-07-multi-version-resume-watched-state-dto-parity.md), and UI permission visibility) should be paired with server tests when executing Round 2 with `$bombadil`.
