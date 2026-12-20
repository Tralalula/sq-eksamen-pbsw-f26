# `FAULT-02` — Full-System Backup Restore Destroys Live Config and Wipes `jellyfin.db` to Zero Users/Items on Corrupt Archive

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-02`
- **Linked property**: [`PROP-15`](../properties/PROP-15-backup-restore-atomicity-faults.md) (`rev 2`)
- **Severity / User Impact**: **Critical** — Catastrophic data loss on disaster-recovery path. A failed `--restore-archive` overwrites live `system.xml` before archive validation, purges all SQLite tables outside a transaction, and leaves a live server permanently wiped (`0` users, `0` library items, `StartupWizardCompleted: true`).
- **Expected behaviour**: If `BackupService.RestoreBackupAsync` fails due to a missing `Database/HistoryRow.json` or corrupt/truncated `Database/*.json` entry, on-disk server state must remain purely the prior working state `S_live` (all-or-nothing), never a split-brain config or a purged 0-row database.
- **Basis**: Inferred disaster-recovery atomicity contract. Verified in `Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs` (`RestoreBackupAsync` calls `CopyDirectory` with `overwrite: true` before checking `Database/HistoryRow.json`, then calls `PurgeDatabase` outside a wrapping SQLite transaction).
- **Competing interpretation**: Operators might be expected to pass only verified archives. However, overwriting `system.xml` before even checking whether `Database/HistoryRow.json` exists in the zip—and purging `jellyfin.db` outside a transaction—turns a single corrupt backup zip into irreversible destruction of a healthy server.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `eabf859f-1610-411d-9db7-05dce390c623`, `/nix/store/mgsyj3f29anfxc6d447py3y0svm8z6wi-sq-guest`)
- **Fixtures**:
  - Source archive `A_good.zip` generated legitimately by `POST /Backup/Create` (`Database=true, Metadata=true`) from state `S_backup` (`ServerName="BackupBox"`, user `backup_admin`, 10 `BaseItems`).
  - Live target state `S_live` (`ServerName="LiveBox"`, user `live_admin`, 10 `BaseItems`, 105 migrations), cleanly recreated per arm.

## Minimal Reproduction

1. Produce a valid backup `A_good.zip` from `S_backup` (`ServerName="BackupBox"`, user `backup_admin`) via `POST /Backup/Create`.
2. Derive two minimal corrupt archives from `A_good.zip`:
   - `A_no_history.zip`: identical to `A_good.zip` with `Database/HistoryRow.json` removed.
   - `A_trunc_items.zip`: identical to `A_good.zip` with `Database/BaseItems.json` truncated to its first 50% of bytes.
3. On a fresh `S_live` container (`ServerName="LiveBox"`, user `live_admin`, 10 `BaseItems`), stop the server, copy the archive into `/config/data/backups/`, and run `docker run ... <image> --restore-archive /config/data/backups/<archive>`.
4. After restore fails (`StartupCheck ... Unhealthy`), stop the container, inspect `/config/config/system.xml` and `sqlite3 /config/data/jellyfin.db`, and attempt a normal restart.

## Trigger Evidence, Observations & Independent Oracle

- **Independent oracle**: Direct offline XML parsing of `system.xml` + direct read-only `sqlite3` queries (`PRAGMA integrity_check`, `SELECT Username FROM Users`, `SELECT COUNT(*) FROM BaseItems`, `SELECT COUNT(*) FROM __EFMigrationsHistory`) + post-reboot `GET /System/Info/Public`.
- **Clean Control (`A_good.zip`)**: Restored cleanly and booted `Healthy` with `ServerName: "BackupBox"`, `users: ["backup_admin"]`, `baseitems_count: 10`, `integrity_check: ok`.
- **Violation 1 — `A_no_history.zip` (Split-Brain Server)**:
  - `RestoreBackupAsync` threw (`Health check StartupCheck with status Unhealthy`).
  - `system.xml` was **already overwritten** from `"LiveBox"` to **`"BackupBox"`**, while `jellyfin.db` remained on `users: ["live_admin"]`. Reboot served hybrid `ServerName: "BackupBox"` with `live_admin`'s database.
- **Violation 2 — `A_trunc_items.zip` (Total Database Wipe + Zombie Server)**:
  - `RestoreBackupAsync` overwrote `system.xml` to `"BackupBox"`, executed `PurgeDatabase`, threw mid-JSON on `Database/BaseItems.json`, and failed startup.
  - Post-failure SQLite inspection showed **`users: []` (0 users)** and **`baseitems_count: 0` (0 library items)** (wiped from `["live_admin"]` and `10` items!).
  - On subsequent normal restart, Jellyfin booted `"Healthy"` with `ServerName: "BackupBox"`, **`StartupWizardCompleted: true`**, **0 users**, and **0 library items** — permanently locking out every account with no setup wizard recovery.

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `eabf859f-1610-411d-9db7-05dce390c623` | Clean control (`A_good.zip`) | Valid backup (`BackupBox`, `backup_admin`) | Yes (`booted_from_restore: true`) | `system.xml="BackupBox"`, `users=["backup_admin"]`, `BaseItems=10` | **Qualified Pass** | `campaign5_backup_ws_tasks.json` (`exp_5a.clean_control`) |
| `eabf859f-1610-411d-9db7-05dce390c623` | Corrupt archive (`A_no_history.zip`) | Missing `Database/HistoryRow.json` | Yes (`RestoreBackupAsync` threw, `StartupCheck Unhealthy`) | Hybrid state: `system.xml="BackupBox"` + `users=["live_admin"]` | **VIOLATION** | `campaign5_backup_ws_tasks.json` (`exp_5a.missing_historyrow`) |
| `eabf859f-1610-411d-9db7-05dce390c623` | Corrupt archive (`A_trunc_items.zip`) | Truncated `Database/BaseItems.json` | Yes (`RestoreBackupAsync` threw after `PurgeDatabase`) | `system.xml="BackupBox"`, **`users=[]`**, **`BaseItems=0`**, `StartupWizardCompleted=true` | **VIOLATION** | `campaign5_backup_ws_tasks.json` (`exp_5a.truncated_baseitems`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
