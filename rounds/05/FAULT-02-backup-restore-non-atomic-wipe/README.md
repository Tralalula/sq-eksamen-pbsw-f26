# Round 5 — `FAULT-02` (`PROP-15`) Regression Tests & Local Proposed Fix

- **Status**: **Local proposed fix** *(verified against the vendored Jellyfin `12.4.0` baseline at commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`; distinct from an upstream merged fix)*.
- **Consolidated Round 4 Finding**: [`FAULT-02`](../../04/faults/FAULT-02-backup-restore-non-atomic-wipe/README.md)
- **Original Round 2 / Round 3 Reports**: [`FAULT-02`](../../../faults/FAULT-02-backup-restore-non-atomic-db-wipe.md), [`CTRL-F02` narrowing](../../03/rejected-hypotheses.md#7-ctrl-f02-refining-round-2-fault-02--zero-pre-write-validation-and-permanentirreversible-wipe--disproved--narrowed)
- **Linked Property**: [`PROP-15` (`rev 2`)](../../../properties/PROP-15-backup-restore-atomicity-faults.md) — *Full-System Backup Restore All-or-Nothing Atomicity Under Invalid Archives & Faults*
- **Human Review Verdict**: [Round 4 Developer Review](../../04/faults/FAULT-02-backup-restore-non-atomic-wipe/review.md) — **Accepted** by both developers independently:
  - **Developer 1**: Reproduced (`Not attempted`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`High`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).
  - **Developer 2**: Reproduced (`Yes — independently`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`High`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).

---

## 1. Root Cause & Summary of Local Proposed Fix

### Root Cause
In [`jellyfin/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs`](../../../jellyfin/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs#L88-L252) (`RestoreBackupAsync`) and [`jellyfin/src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs`](../../../jellyfin/src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs#L394-L412) (`PurgeDatabase`):
1. `CopyDirectory` overwrote live `Config` (`system.xml`), `Data`, `Root`, and metadata directories **before** checking whether `Database/HistoryRow.json` existed or whether the database table JSON files were valid — causing split-brain state when `HistoryRow.json` was missing or database restore failed.
2. `PurgeDatabase` executed `PRAGMA foreign_keys = OFF; DELETE FROM ...; PRAGMA foreign_keys = ON;` **outside** any transaction, before deserializing table JSON entries and before `SaveChangesAsync()`. Any JSON parse failure (e.g., truncated `BaseItems.json`), foreign-key failure on commit (e.g., omitted `BaseItems.json`), or mid-restore crash left `jellyfin.db` wiped to `0` users and `0` items while `system.xml` retained `IsStartupWizardCompleted=true`.
3. In SQLite, `PRAGMA foreign_keys = OFF` is a no-op inside an active transaction; deferring foreign-key enforcement until `COMMIT` inside a wrapping transaction requires `PRAGMA defer_foreign_keys = ON`.

### Local Proposed Fix
Two minimal, targeted changes were applied in `jellyfin/`:
1. **[`jellyfin/src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs`](../../../jellyfin/src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs#L401-L410)** (`PurgeDatabase`):
   Added `PRAGMA defer_foreign_keys = ON;` alongside `PRAGMA foreign_keys = OFF;` so `PurgeDatabase` can safely delete all tables in arbitrary order inside a wrapping SQLite transaction while enforcing all foreign-key constraints atomically at `COMMIT` (and automatically rolling back the entire purge + restore if any constraint fails).
2. **[`jellyfin/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs`](../../../jellyfin/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs#L155-L266)** (`RestoreBackupAsync`):
   - Validates and deserializes `Database/HistoryRow.json` and all present `Database/<Table>.json` entries **before** modifying the database or overwriting any files on disk.
   - Wraps `__EFMigrationsHistory` replacement, `PurgeDatabase`, entity staging (`dbContext.Add`), and `SaveChangesAsync()` inside a single database transaction (`BeginTransactionAsync` / `CommitAsync`).
   - Moves `CopyDirectory` (`Config`, `Data`, `Root`, `Data/metadata`, `Data/metadata-default`) to execute **only after** the database transaction commits cleanly.

---

## 2. Permanent Regression Tests Added

- **[`jellyfin/tests/Jellyfin.Server.Implementations.Tests/FullSystemBackup/BackupServiceTests.cs`](../../../jellyfin/tests/Jellyfin.Server.Implementations.Tests/FullSystemBackup/BackupServiceTests.cs#L123-L250)**:
  - `RestoreBackupAsync_WhenHistoryRowMissing_LeavesConfigAndDatabaseUntouched` — verifies missing `Database/HistoryRow.json` throws `InvalidOperationException` without overwriting `system.xml` or modifying SQLite `Users`/`BaseItems`.
  - `RestoreBackupAsync_WhenBaseItemsTruncated_PreservesLiveConfigAndDatabase` — verifies truncated `Database/BaseItems.json` throws `JsonException` while preserving live `system.xml`, `Users`, and `BaseItems`.
  - `RestoreBackupAsync_WhenBaseItemsOmittedWithDependentRows_RollsBackDatabaseAndPreservesLiveConfig` — verifies omitted `Database/BaseItems.json` (with dependent `KeyframeData` rows) rolls back the entire SQLite transaction and preserves live `system.xml`, `Users`, and `BaseItems`.
  - `RestoreBackupAsync_WhenArchiveValid_ReplacesConfigAndDatabaseAtomically` — positive control verifying valid archive restore replaces `system.xml`, `Users`, `BaseItems`, and `KeyframeData` cleanly.

### Exact `dotnet test` Commands
```bash
# Red (unpatched) targeted regression tests:
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj \
  -c Release --no-restore -p:UseArtifactsOutput=true -p:ArtifactsPath=/tmp/jf-artifacts \
  --filter "FullyQualifiedName~BackupServiceTests.RestoreBackupAsync_" \
  --logger "console;verbosity=detailed"

# Green (patched) full test project:
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj \
  -c Release --no-restore -p:UseArtifactsOutput=true -p:ArtifactsPath=/tmp/jf-artifacts \
  --logger "console;verbosity=normal"
```

---

## 3. Before vs. After Verification Results

### A. `dotnet test` Regression Suite

| Suite / Test | Before Fix (Red) | After Fix (Green) | Raw Evidence |
|---|---|---|---|
| `RestoreBackupAsync_WhenHistoryRowMissing_LeavesConfigAndDatabaseUntouched` | **FAIL** (`system.xml` overwritten to `BackupBox`) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `RestoreBackupAsync_WhenBaseItemsTruncated_PreservesLiveConfigAndDatabase` | **FAIL** (`Expected: ["live_admin"]`, `Actual: []` — 0-row wipe) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `RestoreBackupAsync_WhenBaseItemsOmittedWithDependentRows_RollsBackDatabaseAndPreservesLiveConfig` | **FAIL** (`Expected: ["live_admin"]`, `Actual: []` — 0-row wipe) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `RestoreBackupAsync_WhenArchiveValid_ReplacesConfigAndDatabaseAtomically` | **PASS** (positive control) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| Full `Jellyfin.Server.Implementations.Tests` project | — | **PASS** (`1087` passed, `0` failed, `12` pre-existing skipped) | [dotnet-test-green.txt](evidence/dotnet-test-green.txt) |

### B. End-to-End Verification (Round 4 Reproduction + Controls + Fresh Boundary Case)

A disposable local Docker image (`jellyfin-sq-patched:FAULT-02`) was built by overlaying the Release-published `Jellyfin.Server` assemblies onto the pinned Jellyfin `12.4.0` container base (`jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`) and exercised via [`verify.py`](verify.py) (reusing unmodified Round 4 helpers; all temporary build directories, containers, and the disposable image were cleaned up afterwards).

| Scenario | Before Fix (Round 4 Baseline) | After Fix (Round 5 Patched Image) | Verdict |
|---|---|---|---|
| **Control A** (`A_good.zip`, valid archive) | Restored `BackupBox`, `users=['backup_admin']`, `BaseItems=7`, `login_ok=True` | Restored `BackupBox`, `users=['backup_admin']`, `BaseItems=7`, `login_ok=True` | **PASS** |
| **Control B** (`A_no_manifest.zip`, missing `manifest.json`) | `LiveBox` untouched (`users=['live_admin']`, `BaseItems=7`, `login_ok=True`) | `LiveBox` untouched (`users=['live_admin']`, `BaseItems=7`, `login_ok=True`) | **PASS** |
| **Violation 1** (`A_no_history.zip`, missing `Database/HistoryRow.json`) | Split-brain: `system.xml='BackupBox'` + `users=['live_admin']` | **`LiveBox` untouched** (`system.xml='LiveBox'`, `users=['live_admin']`, `BaseItems=7`, `login_ok=True`) | **FIXED** |
| **Violation 2a** (`A_trunc_items.zip`, truncated `Database/BaseItems.json`) | 0-row wipe: `system.xml='BackupBox'`, `users=[]`, `BaseItems=0`, `login_ok=False` | **`LiveBox` untouched** (`system.xml='LiveBox'`, `users=['live_admin']`, `BaseItems=7`, `login_ok=True`) | **FIXED** |
| **Violation 2b** (`A_omit_items.zip`, omitted `Database/BaseItems.json`) | 0-row wipe: `users=[]`, `BaseItems=0`, `login_ok=False` | **Transaction rolled back; `LiveBox` untouched** (`system.xml='LiveBox'`, `users=['live_admin']`, `BaseItems=7`, `login_ok=True`) | **FIXED** |
| **Fresh Boundary** (`A_trunc_users.zip` → follow-up `A_good.zip` on same dir) | *(New boundary check)* | Truncated `Users.json` left `LiveBox` intact (`login_ok=True`); follow-up `A_good.zip` cleanly restored `BackupBox` (`users=['backup_admin']`, `login_ok=True`) | **PASS** |

Raw E2E verification artifacts:
- [evidence/e2e-verify-stdout.txt](evidence/e2e-verify-stdout.txt)
- [evidence/e2e-verify-summary.json](evidence/e2e-verify-summary.json)

---

## 4. Remaining Limitations & Edge Cases

- **Post-DB file-extraction crash window**: Database restoration now runs first inside a single SQLite transaction, so any database/manifest/JSON/FK error leaves both SQLite and `Config`/`Data`/`Root` untouched. However, `CopyDirectory` still extracts individual files directly after the database transaction commits; a hard `SIGKILL` or `ENOSPC` specifically *during* post-DB file extraction could leave partially extracted config/metadata files paired with the already-committed new database (full cross-subsystem directory staging + atomic directory swap was deferred to keep the fix minimal).
- **Large-database memory footprint**: Pre-deserializing all table entities into memory before opening the write transaction matches EF Core's existing change-tracker memory model (`dbContext.Add` already held all entities in memory prior to `SaveChangesAsync`), though very large databases still consume RAM proportional to total row count during restore.
- **Omitted non-referenced table**: As noted in Round 4, omitting a table that has zero foreign-key dependents in the archive (for forward/backward version compatibility with tables added in newer schemas) still logs a warning and continues; any omitted table with active foreign-key references now fails atomically at `CommitAsync()` and rolls back cleanly.
