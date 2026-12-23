# Round 4 — Consolidated Findings, Deduplication & Traceability Ledger

This ledger accounts for **all 16 candidate fault reports** produced across Round 2 (`faults/FAULT-01`–`FAULT-12`) and Round 3 (`rounds/03/faults/FAULT-R3-01`–`FAULT-R3-04`), plus all Round 3 disconfirming controls, disproved hypotheses, and deferred/inconclusive items. **Nothing is silently discarded.**

- **Target Software**: Jellyfin Server `12.4.0` (Git tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Container Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771` (Docker config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`)
- **Prior Rounds Integrity**: All Round 1, Round 2, and Round 3 files remain byte-for-byte unchanged. No Jellyfin source code has been modified and no fixes have been implemented.

---

## 1. Accounting Summary (16 Reports → 10 In-Scope Packages + 5 Separate Security Reports + 1 Merged Duplicate)

| Disposition | Count | Reports |
|---|---:|---|
| **In-Scope Functional / Data-Integrity / Reliability Packages (`rounds/04/faults/`)** | **10** | `FAULT-01`, `FAULT-02`, `FAULT-03`, `FAULT-04`, `FAULT-05`, `FAULT-07` *(merged with `FAULT-R3-04`)*, `FAULT-08`, `FAULT-R3-01`, `FAULT-R3-02`, `FAULT-R3-03` |
| **Duplicate / Merged Expansion** | **1** | `FAULT-R3-04` merged into [`FAULT-07`](faults/FAULT-07-rejected-admin-delete-side-effects/README.md) (same backend defect in `UserController.DeleteUser`, expanded with shipped Web UI reachability and `500`/`400`/`204` stratification) |
| **Security-Sensitive — Separated for Manual Review** | **5** | `FAULT-06`, `FAULT-09`, `FAULT-10`, `FAULT-11`, `FAULT-12` — documented separately in [security-manual-review.md](security-manual-review.md) |
| **Total Original Reports Accounted For** | **16** | `12` Round 2 + `4` Round 3 = **`16 / 16`** |

---

## 2. In-Scope Consolidated Packages (`rounds/04/faults/`)

Original report IDs are preserved without renumbering so developers can cross-reference Rounds 1–3 directly without ID collision (e.g., `FAULT-07` is never renumbered to `F06`, avoiding confusion with security-excluded `FAULT-06`).

| Package ID | Merged Sources | Linked Property | Category | UI-Visible Media? | Key Round 3 Corrections / Refinements Incorporated |
|---|---|---|---|---|---|
| [`FAULT-01`](faults/FAULT-01-config-enospc-eio-divergence/README.md) | R2 `FAULT-01` + R3 `CTRL-F01` | [`PROP-30`](../../properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md) (`rev 2`) | Data integrity / Reliability | Backend (XML + API) | Separated Vector A (`ENOSPC`: `500`, live divergence, mid-tag truncation, `EnsureStartupWizardIntegrity` keeping wizard complete while resetting settings) from Vector B (`dm-flakey error_writes` without prior EROFS confound → buffered `HTTP 204` silent write loss). |
| [`FAULT-02`](faults/FAULT-02-backup-restore-non-atomic-wipe/README.md) | R2 `FAULT-02` + R3 `CTRL-F02` | [`PROP-15`](../../properties/PROP-15-backup-restore-atomicity-faults.md) (`rev 2`) | Data integrity / Recovery | Backend (CLI + SQLite + XML) | Disproved "zero pre-write validation" (`missing manifest.json` leaves server untouched) and "irreversible wipe" (subsequent valid `--restore-archive` recovers 100%). Upheld split-brain config overwrite (`HistoryRow.json`) and non-transactional `PurgeDatabase` 0-row wipe (both truncated and omitted `BaseItems.json`). |
| [`FAULT-03`](faults/FAULT-03-concurrent-user-internal-id-cache/README.md) | R2 `FAULT-03` + R3 `CTRL-F03` | [`PROP-17`](../../properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md) (`rev 2`) | Data integrity / Concurrency | **Yes** (Chrome MP4 + PNGs) | Narrowed R2 "permanent cross-user leak": `Users.InternalId` collision in SQLite is durable across restarts, whereas cross-user `UserData` leakage is process-local warm batch-LRU only (`GetUserDataBatch`); SQLite `UserData` rows and single-item reads are GUID-scoped; cold B-first read is clean while A-first re-contaminates B. |
| [`FAULT-04`](faults/FAULT-04-concurrent-admin-demotion-zero-admins/README.md) | R2 `FAULT-04` | [`PROP-21`](../../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (`rev 2`, Part 1) | Data integrity / Concurrency | Backend (RewindVM + SQLite) | Added direct SQLite `Permissions (Kind=0 AND Value=1)` count = `0` and demoted-admin `HTTP 403` self-re-promotion check demanded by Round 3 audits; verified fresh deterministic RewindVM record + fork + replay alongside native Docker cgroup test. |
| [`FAULT-05`](faults/FAULT-05-hls-enospc-zero-byte-poisoning/README.md) | R2 `FAULT-05` + R3 `CTRL-F05` | [`PROP-31`](../../properties/PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md) (`rev 2`) | Reliability / Streaming | Backend (`ffprobe` + HTTP) | Disproved "indefinite poisoning" when explicit `DELETE /Videos/ActiveEncodings` runs (recovers cleanly to valid MPEG-TS). Confirmed passive `70s` non-recovery caused by `PingTimer` short-circuiting on `job.HasExited` (`TranscodeManager.cs:147–151`), plus `36 KiB` partial non-zero truncation served as `HTTP 200`. |
| [`FAULT-07`](faults/FAULT-07-rejected-admin-delete-side-effects/README.md) | R2 `FAULT-07` **+ R3 `FAULT-R3-04`** + `CTRL-F07` | [`PROP-03`](../../properties/PROP-03-atomic-rejection-delete-user.md) (`rev 2`) | Functional correctness / Data integrity | **Yes** (Chrome MP4 + PNGs) | Merged R2 backend report with R3 shipped Web UI (`#/dashboard/users`) reachability + `#/login` ejection + stratified `userCount==1` (`500`) vs `adminCount==1,userCount==2` (`400`) vs `adminCount==2` (`204`) controls + direct SQLite private playlist deletion proof. Explicitly notes shared-playlist ownership measurement gap. |
| [`FAULT-08`](faults/FAULT-08-login-lockout-counter-and-admin-disable/README.md) | R2 `FAULT-08` | [`PROP-21`](../../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (`rev 2`, Part 2) | Functional correctness / Reliability *(partially disputed policy)* | **Yes** (Chrome MP4 + PNGs) | Separated unambiguous accounting bug (`InvalidLoginAttemptCount` double-increments `2 → 4` on attempt 3) from disputed security policy (lockout disabling sole admin). Added default-install control (`LoginAttemptsBeforeLockout=null` survives 5 failures), `0 → 3` mapping test, attempt #4 check, and pre-existing token status check. |
| [`FAULT-R3-01`](faults/FAULT-R3-01-shared-playlist-visibility-reorder/README.md) | R3 `FAULT-R3-01` | [`PROP-24`](../../properties/PROP-24-playlist-multiplicity-order-hidden-child-preservation.md) (`rev 2`) | Functional correctness | **Yes** (Chrome MP4 + PNGs) | Scoped explicitly as order-only (no item loss; multiset & hidden subsequence preserved), requiring `BaseItem.IsVisible(user)` (`BlockedTags` / parental visibility), covering both `0 → 1` snapback (`PlaylistManager.cs:333–336`) and `0 → 2` move-to-end (`:349`), paired with all-visible and reverse controls. |
| [`FAULT-R3-02`](faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/README.md) | R3 `FAULT-R3-02` | [`PROP-07`](../../properties/PROP-07-multi-version-resume-watched-state-dto-parity.md) (`rev 2`) | Functional correctness | **Yes** (Chrome MP4 + PNGs) | Explicitly separates **disproved** single-vs-batch DTO parity mismatch from **confirmed** Continue Watching SQL defect (`BaseItemRepository.TranslateQuery.cs:560–606`), bounded by single-version and direct-primary-completion controls. Notes fix-policy choice honestly. |
| [`FAULT-R3-03`](faults/FAULT-R3-03-boxset-displayorder-silent-reset/README.md) | R3 `FAULT-R3-03` | [`PROP-11`](../../properties/PROP-11-boxset-collection-ordered-set-persistence.md) (`rev 2`, emergent) | Functional correctness / Metadata | **Yes** (Chrome MP4 + PNGs) | Incorporates cross-provider root-cause correction: `BaseXmlSaver.cs:271–274` *does* write `<DisplayOrder>`; true cause is `BoxSet()` constructor default `"PremiereDate"` colliding with `MetadataService.RefreshWithProviders` + `MergeDisplayOrder`. Notes original SQLite duplicate-row hypothesis disproved (`ItemPersistenceService.cs:604–613`). |

---

## 3. Security-Sensitive Findings (Kept Separate for Manual Review)

All 5 security-focused Round 2 findings are excluded from the functional reproduction queue and catalogued separately in [security-manual-review.md](security-manual-review.md) with their original report links, verified source line references, and triage considerations:

- `FAULT-06` (`PROP-01`): Cross-user session termination via shared/forged `DeviceId` header (`SessionManager.Logout`)
- `FAULT-09` (`PROP-29`): WebSocket `ScheduledTasksInfoStart` admin-authorization bypass (`RequiresElevation` parity gap)
- `FAULT-10` (`PROP-19`): QuickConnect secret replay across devices and concurrent multi-user `AuthorizeRequest` race *(note: Part B also has a concurrency dimension)*
- `FAULT-11` (`PROP-20`): QuickConnect mints dormant `AccessToken` for disabled user that activates on re-enablement
- `FAULT-12` (`PROP-22`): Admin password reset (`ResetPassword: true`) leaves pre-existing user access tokens live

---

## 4. Disproved Hypotheses, Disputed Aspects & Inconclusive / Deferred Items (Preserved Transparently)

Per `PROTOCOL.md`, disproved expectations, disputed policies, and measurement gaps are preserved rather than omitted:

1. **Disproved Round 3 Hypotheses** (see [rounds/03/rejected-hypotheses.md](../03/rejected-hypotheses.md)):
   - **`PROP-07` Single-vs-Batch DTO Omission**: Disproved (both single and batch DTOs apply `VersionResumeData.ApplyTo` consistently; verified again inside `FAULT-R3-02/reproduce`).
   - **`PROP-11` BoxSet Single-Request Duplicate SQLite Rows**: Disproved at SQLite persistence layer (`ItemPersistenceService.cs:604–613` deduplicates non-`Playlist` containers; verified again inside `FAULT-R3-03/reproduce`), though `CollectionManager.cs:240–254` still constructs duplicate in-memory/event entries.
   - **`PROP-06` Trickplay Mid-Migration Dual-Location Orphan Pruning**: Disproved across 5 enabled arms under `SaveTrickplayWithMedia = false` (`TrickplayManager.cs:141–176`).
   - **`PROP-10` Backup Creation Active-Scan Partial-ZIP Race**: Disproved for entry-time active scan (`BackupService.cs:270–276` fails fast with HTTP `500` and zero partial ZIP; post-entry TOCTOU untested).
   - **`PROP-13` Branding `SplashscreenLocation` Overwrite**: Disproved on disk (`branding.xml`) for both `/System/Configuration/Branding` and lowercase `/branding`.
2. **Disputed / Policy-Dependent Aspects Inside Confirmed Packages**:
   - **`FAULT-08` (`PROP-21` Part 2)**: Whether failed-login lockout *should* disable an administrator is a product/security policy decision (whereas double-incrementing `InvalidLoginAttemptCount` from `2 → 4` on attempt 3 is an unambiguous accounting bug).
   - **`FAULT-01` (`PROP-30`)**: Whether `MyXmlSerializer.SerializeToFile` must be crash-atomic (`temp + fsync + rename`) vs whether mutating live `CommonConfiguration` before disk write succeeds is the core bug.
   - **`FAULT-R3-02` (`PROP-07`)**: Whether the fix should exclude completed-alternate groups from Continue Watching SQL or change DTO Played aggregation is a product policy decision.
3. **Inconclusive / Measurement Gaps & Deferred Properties**:
   - **`CTRL-F07-2` Shared-Playlist Ownership Transfer**: `PlaylistManager.RemovePlaylistsAsync` (`PlaylistManager.cs:572–578`) transfers shared playlist ownership to the top-ranked share in source code; Round 3's `BaseItems.Data` JSON probe returned `"None"` because `OwnerUserId` is stored in playlist XML/typed metadata rather than top-level `BaseItems.Data` JSON. Empirical claims in `FAULT-07` are scoped strictly to private playlist deletion and token revocation.
   - **Deferred Round 1 Properties**: `PROP-02` (requires in-process .NET `TaskManager` harness), `PROP-16`, `PROP-28`, `PROP-32` (source-audited in Round 3, unexecuted within the Round 3 VM budget; no new fault discovery performed in Round 4).
   - **Round 2 Resilient Chaos Controls**: `dm-flakey` `drop_writes` + `SIGKILL` (SQLite WAL survived `PRAGMA integrity_check: ok`), `CLOCK_REALTIME` skew (`+7200s` expired QuickConnect; `+10800s` enforced parental schedules), `tc netem` + `Toxiproxy` network torture (server recovered `/health -> 200`), cgroup OOM kill (`ExitCode=137`, SQLite WAL survived), and `PROP-12` backup path traversal (`404`).
