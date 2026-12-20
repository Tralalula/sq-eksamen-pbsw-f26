[← Property Catalogue Index](../property-catalog.md) · [← PROP-15](PROP-15-backup-restore-atomicity-faults.md) · [PROP-17 →](PROP-17-concurrent-user-creation-internal-id-cache-isolation.md)

# `PROP-16` — Failed Migration Rollback Completeness in SQLite WAL Mode

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `2`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$fault-injection`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-06-P03 (Google Gemini research subagent #2)](../discovery/submissions/researcher-06.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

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
