[← Property Catalogue Index](../property-catalog.md) · [← PROP-14](PROP-14-backup-creation-bounded-progress-corrupt-row.md) · [PROP-16 →](PROP-16-failed-migration-rollback-sqlite-wal.md)

# `PROP-15` — Full-System Backup Restore All-or-Nothing Atomicity Under Invalid Archives & Faults

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `2`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$fault-injection`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-06-P02 (Google Gemini research subagent #2)](../discovery/submissions/researcher-06.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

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
