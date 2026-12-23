# `FAULT-02` — Full-System Backup Restore Overwrites Live Config Before Validation and Wipes `jellyfin.db` to Zero Users/Items on Corrupt Archive

- **Consolidated Package ID**: `FAULT-02`
- **Original Reports**: Round 2 [`FAULT-02`](../../../../faults/FAULT-02-backup-restore-non-atomic-db-wipe.md), refined by Round 3 disconfirming controls [`CTRL-F02`](../../../03/rejected-hypotheses.md#7-ctrl-f02-refining-round-2-fault-02--zero-pre-write-validation-and-permanentirreversible-wipe--disproved--narrowed)
- **Linked Property**: [`PROP-15`](../../../../properties/PROP-15-backup-restore-atomicity-faults.md) (`rev 2`)
- **Category**: Data integrity / Disaster recovery atomicity
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** (all 3 passing controls + 3 failure arms reproduced locally in disposable Docker)

---

## 1. What Is Wrong (Plain Language)

When restoring a full-system backup via `--restore-archive`, Jellyfin overwrites the live server's configuration files (`system.xml`, `/config/config`, `/config/data`) **before** verifying that the backup archive actually contains a valid database migration history (`Database/HistoryRow.json`) or parseable table files. It then **purges all SQLite entity tables outside a wrapping transaction** before deserializing the backup's JSON table payloads.

As a result:
1. If an archive is missing `Database/HistoryRow.json`, the restore fails **after** already overwriting live `system.xml` — leaving a split-brain server (backup's `system.xml` paired with the old live database).
2. If `Database/BaseItems.json` is truncated or omitted, the restore overwrites `system.xml` (preserving `IsStartupWizardCompleted=true`), runs `PurgeDatabase`, and fails during deserialization/commit — leaving **`0` users and `0` library items** in `jellyfin.db`. On subsequent normal startup, Jellyfin boots `"Healthy"` with `StartupWizardCompleted: true` and zero accounts (no setup wizard recovery).

*(Round 3 precision)*: Pre-write `manifest.json` / version validation **does** exist (`BackupService.cs:101–125`, so a missing manifest leaves the server untouched), and the wiped state **is recoverable** if a separate valid backup archive is subsequently restored (`CTRL-F02-c`).

---

## 2. Why a User or Developer Might Care

Backup restoration is a disaster-recovery workflow where operators expect an invalid or partially transferred `.zip` archive to fail safely without destroying a healthy running server. Destroying live `system.xml` and purging `jellyfin.db` to zero users before validating archive completeness or wrapping database replacement in a transaction turns a single corrupt archive (or a crash/`ENOSPC` between `PurgeDatabase` and `SaveChangesAsync`) into total loss of live server state whenever the operator lacks a second verified backup.

---

## 3. Proposed Property & Justification

- **Property (`PROP-15`, rev 2)**: *Full-System Backup Restore All-or-Nothing Atomicity Under Invalid Archives & Faults*
- **Rule**: When `BackupService.RestoreBackupAsync` fails due to a missing/corrupt `Database/HistoryRow.json`, corrupt/truncated/omitted `Database/*.json`, `ENOSPC`, or `SIGKILL`, on-disk server state must remain all-or-nothing (purely `S_live` or purely `S_backup`), never a hybrid with overwritten config or a purged 0-row database.
- **Justification**: Disaster-recovery operations should validate archive integrity and stage file/database replacement atomically (or within a single SQLite transaction + backup rollback) before mutating live data.

---

## 4. Expected vs. Observed Behaviour

| Scenario / Arm | Expected Behaviour | Observed Behaviour (Jellyfin `12.4.0`, Verified Fresh) |
|---|---|---|
| **Control A — Valid archive (`A_good.zip`)** | Restores `BackupBox`, `backup_admin`, and library items cleanly; login succeeds. | **PASS**: Restored `BackupBox`, `users=['backup_admin']`, `BaseItems=7`, login `200`. |
| **Control B — Missing `manifest.json` (`CTRL-F02-a`)** | Fails pre-write validation leaving `S_live` completely untouched. | **PASS**: `S_live` untouched (`LiveBox`, `users=['live_admin']`, `BaseItems=7`, login `200`). |
| **Violation 1 — Missing `Database/HistoryRow.json`** | Fails without modifying live `system.xml` or `jellyfin.db` (`S_live` stays `LiveBox`). | **VIOLATION (Split-Brain)**: Restore failed, yet `system.xml` was already overwritten to **`BackupBox`** while `jellyfin.db` remained on `users=['live_admin']`. |
| **Violation 2a — Truncated `Database/BaseItems.json`** | Fails without purging live `jellyfin.db` or overwriting `system.xml`. | **VIOLATION (0-Row Wipe)**: Restore failed after `PurgeDatabase`, leaving `system.xml='BackupBox'`, **`users=[]` (0 users)**, **`BaseItems=0`**, and normal restart booted `"Healthy"` with **`StartupWizardCompleted=true`**. |
| **Violation 2b — Omitted `Database/BaseItems.json` (`CTRL-F02-b`)** | Fails atomically without purging live database. | **VIOLATION (0-Row Wipe)**: `BackupService` logged and skipped missing `BaseItems.json`, then `SaveChangesAsync()` rolled back on FK constraints after `PurgeDatabase` had already committed → **`users=[]`, `BaseItems=0`**. |
| **Control C — Valid restore after wipe (`CTRL-F02-c`)** | Tests whether wipe is permanently irreversible. | **PASS (Recovery)**: Running `--restore-archive A_good.zip` on the wiped state recovered `users=['backup_admin']`, `BaseItems=7`, `login_ok=True` (disproves "irreversible" when a good backup exists). |

---

## 5. Minimal Reproduction Steps

Run the single self-contained command from the repository root:

```bash
./rounds/04/faults/FAULT-02-backup-restore-non-atomic-wipe/reproduce
```

Optional JSON export:
```bash
./rounds/04/faults/FAULT-02-backup-restore-non-atomic-wipe/reproduce \
  --out-json /tmp/fault02-summary.json
```

What the command does automatically:
1. Boots a disposable `S_backup` container (`BackupBox` / `backup_admin`), generates a legitimate archive `A_good.zip` via `POST /Backup/Create`, and derives `A_no_manifest.zip`, `A_no_history.zip`, `A_trunc_items.zip`, and `A_omit_items.zip`.
2. Builds a clean stopped `S_live` template (`LiveBox` / `live_admin`, `BaseItems=7`, `PRAGMA integrity_check=ok`).
3. Clones `S_live` per arm, runs `--restore-archive`, inspects `system.xml` and SQLite read-only snapshots directly, attempts a normal restart, runs the post-wipe recovery control, prints Expected vs Actual, and cleans up all containers and temporary directories.

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771` (config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`)
- **Prerequisites**: Local Linux/macOS host with `docker`, `python3` (stdlib only), `ffmpeg`, and `sqlite3`. No sudo, no network access after image pull, and no remote VM required.

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs`:
  - `RestoreBackupAsync` **L88–252**:
    - **L101–125**: Pre-write `manifest.json` and version compatibility checks (why `A_no_manifest.zip` is rejected safely).
    - **L126–151** (`CopyDirectory`, `ExtractToFile(..., overwrite: true)` at **L149**) & **L153–157**: Overwrites `Config` and `Data` directories **before** checking `Database/HistoryRow.json`.
    - **L166–179**: Checks `Database/HistoryRow.json` and throws `InvalidOperationException` at **L170** after config files were already overwritten.
    - **L184–194**: Deletes and re-inserts `__EFMigrationsHistory`.
    - **L204**: Calls `_jellyfinDatabaseProvider.PurgeDatabase(dbContext, tableNames)` **outside** any wrapping transaction.
    - **L210–215**: Logs warning and continues if a table JSON entry is absent from the archive.
    - **L222–239**: Deserializes JSON table streams and stages entities.
    - **L246**: Final `await dbContext.SaveChangesAsync()` (fails on corrupt JSON or FK constraints after `PurgeDatabase` has already committed).
- `src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs`:
  - `PurgeDatabase` **L394–412**: Executes `PRAGMA foreign_keys = OFF; DELETE FROM ...; PRAGMA foreign_keys = ON;` via `ExecuteSqlRawAsync` without a transaction covering restoration.
- `Jellyfin.Server/Program.cs`:
  - `StartServer` **L205–212**: Invokes `RestoreBackupAsync` without taking a pre-restore snapshot.

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: Overwriting `system.xml` prior to checking `HistoryRow.json` and leaving `Users = 0, BaseItems = 0` with `StartupWizardCompleted = true` after truncated or omitted `BaseItems.json` are directly observed in SQLite, XML, and HTTP readback.
- **Inferred root cause**: Non-transactional `PurgeDatabase` before `SaveChangesAsync` and pre-validation `CopyDirectory` order directly explain the observed outputs.
- **Alternative interpretation ("operator passed a corrupt archive")**: Operators are expected to supply valid archives. However, (1) `CopyDirectory` overwrites live state before even verifying the archive contains `Database/HistoryRow.json`, and (2) the exact same non-transactional `PurgeDatabase` → `SaveChangesAsync` window leaves the live DB wiped if `SIGKILL` or `ENOSPC` interrupts restoration of a **completely valid** archive (the `SIGKILL`/`ENOSPC` mid-valid-restore variant was noted in Round 3 audits but not executed separately in Round 4).
- **Omitted-table nuance**: In a fixture with zero FK rows referencing `BaseItems`, omitting `BaseItems.json` (`BackupService.cs:210–215`) could allow `SaveChangesAsync()` to *succeed* with an empty library rather than throwing; this fixture had FK references that caused `SaveChangesAsync()` to roll back all tables.

---

## 9. Links to Evidence & Original Reports

- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) — Machine-readable summary across all 6 arms (3 controls + 3 failure modes)
  - [evidence/stdout.txt](evidence/stdout.txt) — Full terminal transcript from fresh verification run
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-15`](../../../../properties/PROP-15-backup-restore-atomicity-faults.md)
  - Round 2 Report: [`FAULT-02`](../../../../faults/FAULT-02-backup-restore-non-atomic-db-wipe.md) (KVM boot `eabf859f-1610-411d-9db7-05dce390c623`)
  - Round 3 Controls & Audits: [`CTRL-F02` in rejected-hypotheses.md](../../../03/rejected-hypotheses.md#7-ctrl-f02-refining-round-2-fault-02--zero-pre-write-validation-and-permanentirreversible-wipe--disproved--narrowed) (KVM boot `4b09b94d-3add-4b69-8311-d5ee689eda17`), [openai-sol-r2-audit.md](../../../03/reviews/openai-sol-r2-audit.md), [deepseek-pro-r2-audit.md](../../../03/reviews/deepseek-pro-r2-audit.md), [gemini-auditor-r2-audit.md](../../../03/reviews/gemini-auditor-r2-audit.md), [gemini-reviewer-r3-verdict.md](../../../03/reviews/gemini-reviewer-r3-verdict.md)
