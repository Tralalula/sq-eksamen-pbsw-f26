# Round 1 Property Discovery Submission — `researcher-06`

- **Campaign ID**: `jf12.4-r1-2026-12-20`
- **Target**: Jellyfin Server 12.4.0 (`v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Perspective**: Adverse conditions, concurrency/thread interleavings, crash/restart recovery, storage/I/O/disk-full faults, cancellation & timeouts, partial-failure atomicity, and cross-component durability/consistency invariants.
- **Status**: `stage: proposed`, `results: []`, `review: pending`.

---

## Summary of Proposed Properties

| ID | Title | Primary Subsystem(s) | Failure Class |
|---|---|---|---|
| `RESEARCHER-06-P01` | Atomic & Crash-Safe Configuration Persistence under Disk-Full / Mid-Write Crash | Configuration (`BaseConfigurationManager`, `MyXmlSerializer`, `ConfigurationHelper`) | Storage/ENOSPC fault, crash durability, in-memory/on-disk divergence |
| `RESEARCHER-06-P02` | Full-System Backup Restore Atomicity & Pool Hygiene under Faults | FullSystemBackup (`BackupService`, `SqliteDatabaseProvider`, `Program`) | Partial-failure atomicity, crash/ENOSPC recovery, connection pool state |
| `RESEARCHER-06-P03` | Failed Migration Rollback Completeness in SQLite WAL Mode | Migrations & SQLite (`JellyfinMigrationService`, `SqliteDatabaseProvider`, `Program`) | Upgrade rollback durability, WAL lifecycle & shutdown checkpointing |
| `RESEARCHER-06-P04` | Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` Cache Isolation | Users & UserData (`UserManager`, `UserConfiguration`, `UserDataManager`) | Concurrency race causing cross-user data leakage / cache poisoning |
| `RESEARCHER-06-P05` | Administrator Survival under Concurrent Mutations & Atomic Rejection on User Deletion | Users, Sessions & Playlists (`UserController`, `UserManager`, `PlaylistManager`) | Rejected-request partial side effects & concurrent last-admin elimination |
| `RESEARCHER-06-P06` | Scheduled Task Queue Retention & Single-Instance Exclusion under Overlapping Triggers | ScheduledTasks (`TaskManager`, `ScheduledTaskWorker`, `LibraryManager`) | Lost queued work on unrelated completion, launch/cancel races |
| `RESEARCHER-06-P07` | Transcoding Process & HLS Artifact Teardown under Cancellation, Exit Races & Lock Faults | Transcoding & Dynamic HLS (`TranscodeManager`, `TranscodingJob`, `DynamicHlsController`) | Mid-start cancellation leak, Stop/Exit disposal race, broken HLS retry |

---

## Property Worksheets

### `RESEARCHER-06-P01` — Atomic & Crash-Safe Configuration Persistence under Disk-Full / Mid-Write Crash

```yaml
id: RESEARCHER-06-P01
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Storage/I/O/disk-full faults, crash/restart durability, and in-memory vs. on-disk consistency
source_evidence:
  - "Emby.Server.Implementations/Serialization/MyXmlSerializer.cs:MyXmlSerializer.SerializeToFile (lines 71-77) opens target directly with FileMode.Create, truncating existing XML in place before writing"
  - "Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs:BaseConfigurationManager.ReplaceConfiguration (lines 204-213) sets CommonConfiguration before calling SaveConfiguration()"
  - "Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs:BaseConfigurationManager.SaveConfiguration(string, object) (lines 336-365) updates _configurations cache before calling XmlSerializer.SerializeToFile"
  - "Emby.Server.Implementations/Configuration/ServerConfigurationManager.cs:ServerConfigurationManager.ReplaceConfiguration (lines 90-100)"
  - "Emby.Server.Implementations/AppBase/ConfigurationHelper.cs:ConfigurationHelper.GetXmlConfiguration (lines 20-59) catches all deserialization errors, instantiates default ServerConfiguration (IsStartupWizardCompleted=false), and overwrites system.xml"
  - "Jellyfin.Server/Migrations/JellyfinMigrationService.cs:JellyfinMigrationService.CheckFirstTimeRunOrMigration (lines 90-137) branches setup vs existing-server check on system.xml deserialization"
  - "Jellyfin.Api/Controllers/ConfigurationController.cs:UpdateConfiguration (POST /System/Configuration), GetConfiguration (GET /System/Configuration), UpdateNamedConfiguration (POST /System/Configuration/{key}), GetNamedConfiguration (GET /System/Configuration/{key})"
expectation: >-
  Given a running initialized Jellyfin server with a valid persisted configuration file
  (system.xml or a named configuration such as encoding.xml / network.xml) holding committed
  state C_prev, when an administrator invokes POST /System/Configuration or
  POST /System/Configuration/{key} with a valid new configuration C_next and either
  (a) the underlying write fails with ENOSPC / I/O error or (b) the server process is killed
  with SIGKILL mid-write, then:
  (1) After an I/O write error returned to the caller, GET /System/Configuration (or
  GET /System/Configuration/{key}) must continue to observe C_prev (never uncommitted C_next),
  and the on-disk XML file must remain well-formed and deserialize to C_prev;
  (2) After a SIGKILL crash and clean restart, the server must start cleanly and observe
  either C_prev or C_next (all-or-nothing), never a truncated/corrupt XML file and never a
  silently reset factory-default ServerConfiguration with IsStartupWizardCompleted=false.
basis: inferred (expected durability contract for server configuration updates; no explicit atomic-write spec exists, while JellyfinMigrationService.EnsureExistingDatabaseAsync explicitly depends on system.xml integrity and IsStartupWizardCompleted surviving restarts)
alternative: >-
  A developer might argue that Jellyfin relies on operators keeping free disk space and
  relies on StorageHelper.TestCommonPathsForStorageCapacity at startup rather than atomic
  write-temp-fsync-rename for XML files, or that an ungraceful SIGKILL during a config save
  is out of scope for non-transactional XML config files. Even under that narrower view,
  mutating CommonConfiguration / _configurations in memory before SaveConfiguration succeeds
  still causes live API state to diverge silently from disk after a returned 500 I/O error.
priority_and_reason: >-
  Critical — system.xml holds IsStartupWizardCompleted, metadata/cache paths, network
  bindings, and plugin repositories. Truncating system.xml in place under ENOSPC or crash
  either crashes startup (XmlException in CheckFirstTimeRunOrMigration) or causes
  ConfigurationHelper.GetXmlConfiguration to silently overwrite system.xml with defaults,
  destroying server settings and re-entering setup-wizard semantics on an existing database.
preconditions: >-
  Initialized server (IsStartupWizardCompleted=true) with non-default ServerConfiguration
  fields (e.g., ServerName, CachePath, QuickConnectAvailable, PluginRepositories) and named
  config (e.g., encoding.xml) persisted on a dedicated small loopback/tmpfs or fault-injectable
  filesystem mounted at ConfigurationDirectoryPath.
generator: >-
  Generate pairs (C_prev, C_next) of valid ServerConfiguration and named configuration
  payloads (varying payload size from ~2 KB to ~64 KB via PluginRepositories / Branding /
  EncodingOptions to widen the write window across write syscalls), paired with fault points:
  (i) ENOSPC on the configuration mount leaving 0 bytes or partial (< len(C_next)) free bytes;
  (ii) write()/close() EIO fault injection on target XML file;
  (iii) SIGKILL delivered after open(O_TRUNC) and partial write().
input_partitions:
  - "system.xml update (POST /System/Configuration) with 0 free bytes on config mount (open/write ENOSPC)"
  - "system.xml update where free space holds ~50% of serialized XML (partial-write ENOSPC mid-stream)"
  - "Named config update (POST /System/Configuration/encoding or network) with partial-write ENOSPC"
  - "system.xml update with SIGKILL injected between open(O_CREAT|O_TRUNC) and final close()"
  - "Matched clean control: identical C_prev -> C_next update with ample free space and clean restart"
trigger_evidence: >-
  (1) For ENOSPC/EIO: HTTP 5xx error response from POST /System/Configuration* AND kernel/fault-injector
  counter showing >=1 failed write() syscall targeting system.xml or <key>.xml with ENOSPC/EIO.
  (2) For SIGKILL: trace/interceptor evidence that open(O_TRUNC) or write() on the config path
  executed before process exit (non-zero PID termination by signal 9 within the write window).
  Trials where the fault fires before open() or after close() are recorded as missed windows, not passes.
oracle: >-
  Independent external XML parser (Python xml.etree.ElementTree + schema field extractor)
  inspecting the raw file on disk AND independent HTTP client querying GET /System/Configuration
  (or GET /System/Configuration/{key}) before and after restart.
  Rule:
  - On failed POST (HTTP 5xx): raw file on disk must parse as valid XML matching C_prev on all
    tracked fields, AND live GET must equal C_prev (zero divergence between memory and disk).
  - On SIGKILL + restart: server must reach healthy startup without XmlException, raw XML on
    disk must parse cleanly, and all tracked fields (including IsStartupWizardCompleted=true)
    must equal either C_prev or C_next in full (never default ServerConfiguration, never mixed).
  Tolerance: XML formatting/whitespace differences allowed; semantic field values must match exactly.
smallest_plausible_counterexample: >-
  [Hypothetical] Server has system.xml with ServerName="ProdBox", IsStartupWizardCompleted=true
  (4 KB). Config filesystem has 512 bytes free. Admin calls POST /System/Configuration changing
  ServerName="ProdBox-2". MyXmlSerializer.SerializeToFile opens system.xml with FileMode.Create
  (truncating it to 0 bytes), writes 512 bytes, and throws IOException (ENOSPC).
  (1) HTTP returns 500, yet GET /System/Configuration returns ServerName="ProdBox-2" because
  BaseConfigurationManager.ReplaceConfiguration already replaced CommonConfiguration in memory.
  (2) system.xml on disk is 512 bytes of truncated XML. On restart, CheckFirstTimeRunOrMigration
  throws XmlException, or ConfigurationHelper.GetXmlConfiguration catches it and overwrites
  system.xml with a default ServerConfiguration (ServerName="", IsStartupWizardCompleted=false).
positive_control: >-
  Truncate system.xml to 200 bytes manually (or run against unpatched FileMode.Create under
  512-byte free-space quota): oracle must catch both the invalid XML / factory-default reset
  and the live GET returning C_next after a 500 response.
negative_control: >-
  Simulate atomic persistence (write to system.xml.tmp, fsync, rename over system.xml; swap
  in-memory reference only after rename succeeds) under identical ENOSPC / SIGKILL fault:
  oracle must accept C_prev intact on disk and in live GET, or full C_next if kill occurred
  after rename.
intervention: >-
  Controlled fault injection on the config directory mount (quota/loopback ENOSPC sized to
  50% of serialized XML, or FUSE/dm-flakey/ptrace fault on write() / SIGKILL mid-write).
  Measure exact fault hit count and bytes written before fault; pair every faulted trial with
  a matched clean trial on an unconstrained mount verifying C_next persists across restart.
disconfirming_test: >-
  Run identical POST /System/Configuration C_prev -> C_next with ample disk space and graceful
  shutdown/restart; confirm C_next is served before and after restart with zero errors, ruling
  out serialization or validation bugs unrelated to I/O faults.
exclusion_criteria: >-
  Exclude trials where the config mount is already full during initial server boot before
  C_prev is persisted, or where SIGKILL lands outside the [open, close] window of the config
  file (mark as missed trigger / inconclusive).
reproduction: >-
  Disposable Linux VM/container with a dedicated small ext4 loopback image mounted on
  /config; pre-fill loopback with a dummy filler file leaving ~512 bytes free after initial
  boot; issue POST /System/Configuration via curl; capture HTTP status, GET /System/Configuration,
  raw /config/system.xml bytes, and restart logs.
stateful_sequence:
  initial_model: "Committed config = C_prev; IsStartupWizardCompleted = true; disk == memory == C_prev."
  guarded_transitions:
    - "UpdateConfig(C_next) [fault=none]: expects 204; model becomes Committed = C_next."
    - "UpdateConfig(C_next) [fault=ENOSPC/EIO]: expects 5xx; model Committed stays C_prev."
    - "UpdateConfig(C_next) [fault=SIGKILL mid-write] + Restart: model Committed in {C_prev, C_next}."
    - "ReadConfig(): observes live API state; must match model Committed."
  reset: "Restore clean snapshot of config loopback and data directory between trials."
  first_observation_point: "Immediately after POST response (or after server restart following SIGKILL)."
results: []
review: pending
```

---

### `RESEARCHER-06-P02` — Full-System Backup Restore Atomicity & Pool Hygiene under Faults

```yaml
id: RESEARCHER-06-P02
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Partial-failure atomicity, crash/restart recovery, storage faults, and cross-component durability
source_evidence:
  - "Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs:BackupService.RestoreBackupAsync (lines 89-243) extracts Config, Data, Root, metadata, metadata-default with overwrite: true (lines 146-150) BEFORE checking Database/HistoryRow.json (lines 159-164), BEFORE checking extracted size against free space, and BEFORE deserializing/saving database entities"
  - "Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs:BackupService.RestoreBackupAsync (lines 172-238) deletes and reinserts __EFMigrationsHistory, calls PurgeDatabase, and executes SaveChangesAsync without a wrapping database transaction, and swallows exceptions in dbContext.Add(entity) (lines 226-229)"
  - "src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs:SqliteDatabaseProvider.PurgeDatabase (lines 405-420) runs 'PRAGMA foreign_keys = OFF; DELETE FROM ...; PRAGMA foreign_keys = ON;' outside a transaction"
  - "Jellyfin.Server/Program.cs:Program.StartServer (lines 199-206) invokes RestoreBackupAsync during startup before migrations, then loops without re-running ApplyStartupMigrationAsync (PreInitialisation stage)"
  - "Jellyfin.Api/Controllers/BackupController.cs:StartRestoreBackup (POST /Backup/Restore, lines 56-68)"
  - "Jellyfin.Server.Implementations/StorageHelpers/StorageHelper.cs:TestCommonPathsForStorageCapacity (lines 23-28) only checks a fixed 2 GiB threshold regardless of archive uncompressed size"
expectation: >-
  Given a healthy initialized Jellyfin server with live state S_live (Config XML files,
  playlists/collections/metadata under Data, and populated SQLite jellyfin.db with users,
  items, user data, and __EFMigrationsHistory), when a full-system restore is attempted via
  POST /Backup/Restore or --restore-archive with an archive A that fails during restore due to
  (a) missing or corrupt Database/HistoryRow.json, (b) corrupt JSON or constraint violation in
  a Database/*.json table, (c) ENOSPC during archive extraction or SQLite write, or
  (d) SIGKILL mid-restore, then:
  (1) The server must NOT end up in an unrecoverable mixed state where live Config/Data files
  contain files from A while jellyfin.db has been purged empty or retains old/half-written rows;
  either the entire restore (files + database + migration history) commits atomically, or
  S_live (or an automatic pre-restore snapshot) remains intact and bootable;
  (2) If a database error occurs inside PurgeDatabase or RestoreBackupAsync, no pooled SQLite
  connection may be left with PRAGMA foreign_keys = 0 (OFF).
basis: inferred (restore is a destructive system-recovery operation whose documented API promise in BackupController is to restore the system to a backup; partial destructive overwrite before validating archive integrity violates basic crash/error atomicity)
alternative: >-
  A developer may treat RestoreBackupAsync as a best-effort operator tool that assumes a
  verified archive produced by CreateBackupAsync and sufficient disk space, leaving manual
  recovery to the operator if a corrupt archive or disk-full error interrupts restore.
  Even then, silently overwriting live Config/Data before verifying required archive entries
  (Database/HistoryRow.json) and purging jellyfin.db outside a transaction makes even simple
  bad-archive errors unrecoverable without a second external backup.
priority_and_reason: >-
  Critical — a failed restore currently destroys the working production installation:
  CopyDirectory overwrites system.xml and Data first, PurgeDatabase empties every table
  outside a transaction, and any error in HistoryRow/table deserialization/SaveChangesAsync
  or ENOSPC leaves a wiped database paired with overwritten config files.
preconditions: >-
  Healthy Jellyfin server holding distinct live state S_live (unique user "live_admin",
  unique ServerName="LiveServer", seeded library items and playlists) and a valid backup
  archive A_good captured from a distinct state S_backup ("backup_admin", "BackupServer"),
  plus derived faulty archives or constrained disk mounts.
generator: >-
  Mutate A_good into structurally plausible failure inputs and combine with fault injection:
  (1) Valid manifest.json (Options.Database=true) + valid Config/Data entries, but delete
  Database/HistoryRow.json;
  (2) Valid manifest + HistoryRow + Users.json, but truncate BaseItems.json mid-array or inject
  a duplicate primary key / FK violation in a later table;
  (3) Valid A_good where uncompressed Config+Data+DB exceeds available disk space even though
  initial free space > 2 GiB (passes StorageHelper.TestCommonPathsForStorageCapacity) OR
  fault-injected ENOSPC during SaveChangesAsync;
  (4) Valid A_good with SIGKILL injected after Config extraction completes and before
  SaveChangesAsync commits.
input_partitions:
  - "Archive with valid Config/Data and manifest.json (Database=true) but missing Database/HistoryRow.json"
  - "Archive with valid early tables (Users) and corrupt JSON or FK/PK constraint error in later table (BaseItems / UserData)"
  - "Valid archive whose uncompressed size exceeds free space (ENOSPC mid-extraction or during SaveChangesAsync)"
  - "Valid archive interrupted by SIGKILL between PurgeDatabase and SaveChangesAsync commit"
  - "Matched clean control: unmodified A_good on ample disk space with no fault"
trigger_evidence: >-
  Logs/exit status showing RestoreBackupAsync began execution on the target archive AND hit the
  injected failure condition (InvalidOperationException/JsonException/DbUpdateException/IOException
  or SIGKILL observed after CopyDirectory / PurgeDatabase began). For clean control: log line
  "Restored Jellyfin system from ..." and successful restart serving S_backup.
oracle: >-
  Independent offline inspector reading raw files (system.xml, playlists/collections) and
  querying jellyfin.db directly via sqlite3 (Users, BaseItems, UserData, __EFMigrationsHistory,
  PRAGMA integrity_check, PRAGMA foreign_key_check), plus attempting a subsequent server boot.
  Rule:
  - On failed/interrupted restore: disk state must be purely S_live (all live Config/Data
    hashes and DB table row sets preserved) OR purely S_backup (if failure occurred after commit);
    any hybrid state (e.g., ServerName=="BackupServer" with Users table empty or still holding
    "live_admin", or __EFMigrationsHistory modified while Users/BaseItems are empty) is a VIOLATION.
  - On clean control: disk state and booted API must match S_backup completely with zero
    PRAGMA foreign_key_check violations.
  - After any in-process PurgeDatabase failure: checking PRAGMA foreign_keys on all connections
    drawn from the pool must return 1 (ON).
smallest_plausible_counterexample: >-
  [Hypothetical] Live server has ServerName="LiveServer" and user "live_admin". Admin invokes
  restore with archive A_missing_history (valid manifest.json with Options.Database=true and
  Config/system.xml having ServerName="BackupServer", but Database/HistoryRow.json deleted).
  RestoreBackupAsync calls CopyDirectory("Config", ...) first, overwriting live system.xml with
  ServerName="BackupServer", then throws InvalidOperationException("Cannot restore backup that
  has no History data."). Live config is now permanently mutated to BackupServer while DB is
  still LiveServer (or, if HistoryRow was present and BaseItems.json was truncated, DB has been
  purged to 0 rows via PurgeDatabase before SaveChangesAsync fails).
positive_control: >-
  Run RestoreBackupAsync with A_missing_history or truncated BaseItems.json against current
  implementation: oracle detects ServerName=="BackupServer" paired with un-restored or purged
  0-row Users/BaseItems tables and flags VIOLATION.
negative_control: >-
  Stage restore into temporary directory + temporary SQLite file, validate and commit DB
  transaction first, then atomically swap on success (leaving S_live untouched on error):
  oracle verifies S_live is 100% preserved on faulty archives and S_backup is 100% present on A_good.
intervention: >-
  Two-arm experiment: (a) deterministic archive-corruption faults (missing HistoryRow, corrupt
  table JSON) and (b) runtime ENOSPC / SIGKILL injected during RestoreBackupAsync extraction
  and DB load phases. Record exact phase reached from logs/strace; pair with matched clean
  restore of A_good.
disconfirming_test: >-
  Restore unmodified A_good on an unconstrained filesystem without fault injection; verify
  restart succeeds, S_backup users/items/config match exactly, and PRAGMA foreign_key_check is empty.
exclusion_criteria: >-
  Exclude archives rejected before any disk mutation (e.g., nonexistent file, missing
  manifest.json, or incompatible ServerVersion/BackupEngineVersion — those already fail
  before CopyDirectory and serve as baseline validation checks rather than partial-failure triggers).
reproduction: >-
  Start Jellyfin in disposable directory, complete setup as S_live; create backup from a second
  fixture S_backup (A_good); produce mutated zip removing Database/HistoryRow.json (or truncating
  Database/BaseItems.json); launch `jellyfin --restore-archive <mutated.zip>`; inspect
  system.xml and `sqlite3 jellyfin.db "SELECT Username FROM Users; SELECT COUNT(*) FROM BaseItems;"`.
stateful_sequence:
  initial_model: "State = S_live (Config_live, Data_live, DB_live)."
  guarded_transitions:
    - "Restore(A_good, fault=none) -> Restart: State becomes S_backup."
    - "Restore(A_corrupt | fault=ENOSPC/SIGKILL) -> Restart: State must remain S_live (or atomically S_backup if commit finished)."
  reset: "Recreate fresh S_live filesystem + SQLite snapshot before each trial."
  first_observation_point: "Immediately after RestoreBackupAsync returns/throws or process exits, and again after restart."
results: []
review: pending
```

---

### `RESEARCHER-06-P03` — Failed Migration Rollback Completeness in SQLite WAL Mode

```yaml
id: RESEARCHER-06-P03
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Crash/restart recovery, partial-failure atomicity, and SQLite WAL durability
source_evidence:
  - "Jellyfin.Server/Migrations/JellyfinMigrationService.cs:JellyfinMigrationService.PrepareSystemForMigration (lines 410-496) creates pre-migration SQLite backup via MigrationBackupFast"
  - "Jellyfin.Server/Migrations/JellyfinMigrationService.cs:JellyfinMigrationService.MigrateStepAsync (lines 254-348) holds an active dbContext inside 'await using (dbContext)' across the try/catch and calls _jellyfinDatabaseProvider.RestoreBackupFast(...) inside the catch block BEFORE dbContext is disposed"
  - "src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs:SqliteDatabaseProvider.RestoreBackupFast (lines 324-354) calls SqliteConnection.ClearAllPools() and TryRetireWriteAheadLog(path); if -wal still exists, it logs Critical and returns Task.CompletedTask WITHOUT restoring jellyfin.db and WITHOUT throwing; if -wal is absent, it overwrites jellyfin.db via non-atomic File.Copy(backupFile, path, true)"
  - "src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs:SqliteDatabaseProvider.TryRetireWriteAheadLog (lines 356-384) returns !File.Exists(path + \"-wal\")"
  - "src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs:SqliteDatabaseProvider.RunShutdownTask (lines 140-169) executes PRAGMA wal_checkpoint(TRUNCATE)"
  - "Jellyfin.Server/Program.cs:Program.StartServer (lines 211-277) runs CoreInitialisation migrations, initializes all services via appHost.InitializeServices, runs AppInitialisation migrations, and in finally always runs databaseProvider.RunShutdownTask even after a failed migration"
  - "src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/Migrations/20250714044826_ResetJournalMode.cs (line 14) sets PRAGMA journal_mode = 'WAL'"
  - "Jellyfin.Server/Migrations/Routines/20260113230000_CleanupOrphanedExtras.cs (lines 27-28) runs in Stage = AppInitialisation with [JellyfinMigrationBackup(JellyfinDb = true)]"
expectation: >-
  Given an initialized Jellyfin database in SQLite WAL mode with pre-migration state D_pre
  and one or more pending migrations (in CoreInitialisation or AppInitialisation) that trigger
  PrepareSystemForMigration to take a JellyfinDb backup, when a migration fails after having
  already modified jellyfin.db (e.g., an earlier migration in the batch committed or the failing
  migration wrote rows/DDL before throwing an error), then once StartServer exits after handling
  the failure:
  (1) jellyfin.db (including any WAL replay on open) must match D_pre in schema,
  __EFMigrationsHistory, and table rows — RestoreBackupFast must not silently refuse rollback
  because dbContext or initialized app services still held open connections keeping jellyfin.db-wal
  alive;
  (2) Program.StartServer's finally RunShutdownTask must never checkpoint an un-rolled-back
  failed migration WAL permanently into jellyfin.db;
  (3) Starting the server again (after resolving the fault) must see the clean D_pre state,
  not a half-migrated schema.
basis: documented (JellyfinMigrationService explicitly implements pre-migration backup and automatic catch-block rollback via RestoreBackupFast, and SqliteDatabaseProvider.RestoreBackupFast documents the exact hazard of leaving a live WAL during rollback)
alternative: >-
  SqliteDatabaseProvider.RestoreBackupFast intentionally refuses to overwrite jellyfin.db when
  the WAL cannot be retired so as to avoid silent WAL-replay corruption, instructing the
  operator in a Critical log message to copy the backup file manually. However, during
  Jellyfin's own startup migration rollback, the open connections blocking WAL retirement are
  owned by Jellyfin itself (MigrateStepAsync's undisposed dbContext and services started by
  appHost.InitializeServices before AppInitialisation), and Program.StartServer's finally block
  immediately checkpoints the failed WAL into jellyfin.db anyway.
priority_and_reason: >-
  High — failed version upgrades are one of the highest-stakes durability events for users.
  When automatic rollback silently no-ops while Program.StartServer proceeds to checkpoint the
  failed WAL during shutdown, subsequent upgrade retries fail repeatedly on half-applied
  schema/data state unless the user manually finds SQLiteBackups/.
preconditions: >-
  SQLite jellyfin.db in WAL mode (PRAGMA journal_mode = 'wal') representing an earlier schema
  or pending AppInitialisation migration (e.g. CleanupOrphanedExtras or multi-step pending
  CoreInitialisation + AppInitialisation batch), with IsStartupWizardCompleted=true.
generator: >-
  Generate upgrade scenarios with 1..3 pending migrations across CoreInitialisation and
  AppInitialisation where a later migration fails after earlier writes have dirtied the WAL:
  (1) CoreInitialisation batch: migration 1 commits DDL/DML to WAL, migration 2 fails while
  MigrateStepAsync's dbContext is still undisposed (or while a pooled/open connection exists);
  (2) AppInitialisation failure: CoreInitialisation succeeds (modifying jellyfin.db in WAL),
  appHost.InitializeServices opens active connections, then an AppInitialisation migration
  fails (e.g., injected I/O error or data constraint failure);
  (3) ENOSPC during RestoreBackupFast's File.Copy(backupFile, path, true).
input_partitions:
  - "Single pending CoreInitialisation migration that writes to WAL and throws before completing"
  - "Multi-migration batch where migration 1 commits to WAL and migration 2 throws"
  - "CoreInitialisation commits + appHost.InitializeServices runs + AppInitialisation migration throws"
  - "Rollback attempted while an external/service reader connection keeps jellyfin.db-wal present"
  - "Matched clean control: identical pending migration batch with no injected failure"
trigger_evidence: >-
  Log/filesystem evidence confirming: (a) MigrationBackupFast created a backup file in
  DataPath/SQLiteBackups/; (b) at least one WAL write occurred during migration (non-empty
  jellyfin.db-wal or changed data version before failure); (c) MigrateStepAsync entered its
  catch rollback block and invoked RestoreBackupFast.
oracle: >-
  Independent sqlite3 inspection of jellyfin.db (plus checking presence/size of -wal/-shm and
  SQLiteBackups/) immediately after StartServer terminates.
  Rule:
  - Compare logical SQLite dump (schema DDL + __EFMigrationsHistory + all table rows) of
    post-failure jellyfin.db against D_pre captured before startup.
  - On failed migration: post-failure jellyfin.db MUST equal D_pre, PRAGMA integrity_check
    must return 'ok', and no partially applied migration IDs may remain in __EFMigrationsHistory.
  - Silent rollback refusal ("Refusing to restore jellyfin.db") followed by RunShutdownTask
    checkpointing the failed migration state into jellyfin.db is a VIOLATION.
  - On clean control: all pending migrations are present in __EFMigrationsHistory and
    CleanupSystemAfterMigration removed the temporary backup.
smallest_plausible_counterexample: >-
  [Hypothetical] Server upgrades with a pending CoreInitialisation EF migration M1 and a pending
  AppInitialisation migration M2 (e.g., CleanupOrphanedExtras). PrepareSystemForMigration backs
  up D_pre to SQLiteBackups/<key>_jellyfin.db. M1 applies and commits to jellyfin.db (WAL mode).
  appHost.InitializeServices initializes services that open SQLite connections. M2 throws an
  exception inside MigrateStepAsync while MigrateStepAsync still holds its undisposed dbContext.
  Catch block calls RestoreBackupFast -> TryRetireWriteAheadLog sees jellyfin.db-wal still
  present -> logs Critical and returns Task.CompletedTask without restoring. StartServer's
  finally runs RunShutdownTask -> PRAGMA wal_checkpoint(TRUNCATE) folds M1's changes permanently
  into jellyfin.db. Post-failure jellyfin.db != D_pre.
positive_control: >-
  Inject a deterministic failure in an AppInitialisation migration (or hold a second open
  SqliteConnection during a failing CoreInitialisation migration) on current code: oracle
  observes M1 persisted in __EFMigrationsHistory instead of D_pre and flags VIOLATION.
negative_control: >-
  Dispose dbContext and close/stop all DB connections before RestoreBackupFast (or reject
  checkpointing in RunShutdownTask and perform atomic temp-copy + rename rollback once WAL is
  retired): oracle observes post-failure jellyfin.db identical to D_pre and accepts.
intervention: >-
  Controlled migration failure injection (via test migration routine / DB constraint trigger /
  fault-injected I/O error on second migration step) paired with a clean upgrade control on an
  identical D_pre snapshot. Verify WAL presence at the moment RestoreBackupFast is entered.
disconfirming_test: >-
  Run the same pending migration batch on D_pre without failure injection; verify upgrade
  completes, CleanupSystemAfterMigration removes the backup file, and server boots normally.
exclusion_criteria: >-
  Exclude trials where PrepareSystemForMigration did not trigger a JellyfinDb backup (no
  pending EF migrations and no [JellyfinMigrationBackup(JellyfinDb = true)] attribute), or
  where jellyfin.db was not in WAL mode.
reproduction: >-
  Snapshot a pre-migration WAL-mode jellyfin.db; introduce a failing AppInitialisation
  migration (or corrupt row causing CleanupOrphanedExtras to throw); run Jellyfin startup until
  failure exit; compare `sqlite3 jellyfin.db .dump` before vs after and check logs for
  "Refusing to restore jellyfin.db".
stateful_sequence:
  initial_model: "DB = D_pre (WAL mode), pending migrations = [M1, M2]."
  guarded_transitions:
    - "StartUpgrade(fail_at=none): DB transitions to D_post (M1, M2 applied); backup cleaned."
    - "StartUpgrade(fail_at=M2): Upgrade fails; DB must rollback to D_pre."
  reset: "Copy immutable D_pre fixture into fresh DataPath directory before each trial."
  first_observation_point: "After StartServer process exits following migration exception."
results: []
review: pending
```

---

### `RESEARCHER-06-P04` — Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` Cache Isolation

```yaml
id: RESEARCHER-06-P04
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Concurrency/thread interleavings and cross-component data isolation/consistency
source_evidence:
  - "Jellyfin.Server.Implementations/Users/UserManager.cs:UserManager.CreateUserAsync (lines 380-407) performs no locking around username check, InternalId assignment, and SaveChangesAsync"
  - "Jellyfin.Server.Implementations/Users/UserManager.cs:UserManager.CreateUserInternalAsync (lines 355-377) assigns InternalId = max(Users.InternalId) + 1 in a plain query outside any lock or serializable transaction"
  - "src/Jellyfin.Database/Jellyfin.Database.Implementations/ModelConfiguration/UserConfiguration.cs:UserConfiguration.Configure (lines 13-57) defines unique indexes on Username and NormalizedUsername, but NO unique index on InternalId"
  - "src/Jellyfin.Database/Jellyfin.Database.Implementations/Entities/User.cs:User.InternalId (line 286)"
  - "Emby.Server.Implementations/Library/UserDataManager.cs:UserDataManager.GetCacheKey (lines 369-372) constructs LRU cache key as internalUserId + '-' + itemId"
  - "Emby.Server.Implementations/Library/UserDataManager.cs:UserDataManager.SaveUserData (lines 92-94) and GetUserDataBatch (lines 222-227) write/read FastConcurrentLru _cache keyed exclusively by GetCacheKey(user.InternalId, item.Id)"
  - "Jellyfin.Api/Controllers/UserController.cs:CreateUserByName (POST /Users/New, lines 515-529)"
  - "Jellyfin.Server.Implementations/Extensions/ServiceCollectionExtensions.cs (line 100) defaults LockingBehavior to DatabaseLockingBehaviorTypes.NoLock"
expectation: >-
  Given a running Jellyfin server with at least one library item I and an admin caller,
  when N >= 2 concurrent POST /Users/New requests create users with distinct valid usernames
  (e.g., "alice" and "bob"), then:
  (1) Every user creation that succeeds (HTTP 200) must persist a strictly unique User.InternalId
  in SQLite (no two distinct User.Id rows may share the same InternalId);
  (2) Subsequently mutating user A's UserData on item I (e.g., marking Played=true,
  IsFavorite=true, PlaybackPositionTicks=123456789) must NEVER cause user B's read of item I
  via GetUserDataBatch / library listing endpoints (e.g., GET /Users/{bobId}/Items) to observe
  user A's playback position, played flag, favorite status, or rating.
basis: inferred (per-user watch history, favorites, and resume state isolation is a fundamental multi-user correctness and privacy invariant; UserDataManager.GetCacheKey relies implicitly on User.InternalId being a bijection with User.Id)
alternative: >-
  No legitimate alternative exists for cross-user data leakage. A possible alternative for the
  creation step itself is that one of two concurrent CreateUserAsync calls could fail with a
  transient contention error (HTTP 409/500) and require client retry — that is acceptable ONLY
  if no duplicate InternalId is ever committed. Silently succeeding for both users with
  identical InternalId is unambiguously invalid.
priority_and_reason: >-
  High — silent data corruption and cross-user privacy/state leakage. Once two users are
  persisted with the same InternalId, the corruption is permanent in jellyfin.db and causes
  UserDataManager's in-memory LRU cache to return User A's watch progress/favorites/played
  state to User B across restarts forever (until manual DB repair).
preconditions: >-
  Running Jellyfin server with default NoLockBehavior SQLite DB, an admin token, and at least
  one seeded media item I (e.g., a Movie).
generator: >-
  Generate batches of k in {2, 4, 8} concurrent POST /Users/New requests with distinct valid
  usernames ("u_{trial}_{i}"), released simultaneously at a barrier; followed by a state-isolation
  probe where user u_0 marks item I favorite + played + non-zero PlaybackPositionTicks and every
  other created user u_j (j != 0) queries GET /Users/{u_j}/Items (exercising GetUserDataBatch).
input_partitions:
  - "k = 2 concurrent distinct user creations on an existing 1-user DB (smallest trigger)"
  - "k = 4..8 concurrent distinct user creations under concurrent read/write background traffic"
  - "k = 2 concurrent user creations after a prior user deletion (testing max+1 with gaps)"
  - "Sequential baseline: k = 2 distinct user creations executed strictly one after another"
trigger_evidence: >-
  (1) Overlap witness: request interval [t_start_i, t_end_i] for at least two successful
  POST /Users/New calls overlap in wall-clock time (max(t_start) < min(t_end)), AND at least
  2 distinct users are created (HTTP 200).
  (2) Probe witness: SaveUserData for u_0 succeeded (HTTP 200) and GET /Users/{u_j}/Items
  returned item I for u_j while server stayed up (cache warm, no restart between save and read).
oracle: >-
  Two independent observation points:
  (1) Direct SQLite query on jellyfin.db:
      SELECT InternalId, COUNT(*) FROM Users GROUP BY InternalId HAVING COUNT(*) > 1;
      Must return 0 rows.
  (2) API isolation check: for every created user u_j (j != 0) who never played/favorited item I,
      item I's UserData in GET /Users/{u_j}/Items must have Played == false, IsFavorite == false,
      PlaybackPositionTicks == 0.
  Any duplicate InternalId OR any non-zero/true leaked field on u_j is a VIOLATION.
smallest_plausible_counterexample: >-
  [Hypothetical] Server starts with 1 admin (InternalId=1) and 1 movie M. Two concurrent calls
  POST /Users/New {"Name":"alice"} and POST /Users/New {"Name":"bob"} both execute
  CreateUserInternalAsync before either commits: both read max(InternalId)=1, both set
  InternalId=2, and both commit HTTP 200 because Users.InternalId has no UNIQUE constraint.
  Alice marks movie M as Favorite=true and PlaybackPositionTicks=600000000; UserDataManager
  caches it under key "2-<M.Id>". Bob calls GET /Users/{bobId}/Items; GetUserDataBatch looks
  up "2-<M.Id>" and returns Alice's Favorite=true and resume position 600000000 to Bob.
positive_control: >-
  Seed two users with identical InternalId=2 (or execute concurrent CreateUserAsync under
  controlled thread scheduling / deterministic replay): oracle catches both the SQLite
  duplicate-InternalId query and Bob observing Alice's favorite/playback position on M.
negative_control: >-
  Execute sequential CreateUserAsync("alice") then CreateUserAsync("bob") (or synchronize
  CreateUserAsync / key _cache by User.Id GUID): SQLite has distinct InternalIds (2, 3) and
  Bob observes default unplayed UserData for M; oracle accepts.
disconfirming_test: >-
  Verify that when alice and bob have distinct InternalIds (sequential creation), Alice marking
  M favorite/played never alters GET /Users/{bobId}/Items, confirming no shared-item semantics
  exist for UserData.
exclusion_criteria: >-
  Exclude trials where all concurrent POST /Users/New requests failed or fewer than 2 distinct
  users succeeded, or where client request intervals did not overlap (mark as unexercised).
reproduction: >-
  Disposable Jellyfin instance with 1 admin and 1 video item; launch 4-8 concurrent HTTP POST
  /Users/New requests (or use deterministic thread-schedule exploration / RewindVM to interleave
  CreateUserInternalAsync's MaxAsync before SaveChangesAsync); check sqlite3 Users.InternalId
  and run the Alice-write / Bob-read probe.
schedule_variation:
  permitted_outcomes: >-
    Any subset of >=1 concurrent requests may succeed with strictly distinct InternalId values;
    remaining requests (if any) may fail cleanly with contention error and leave no DB row.
    Two distinct users persisted with the same InternalId is never permitted.
  overlap_witness: >-
    Client request intervals overlap (max(start_i) < min(end_i)); stronger internal witness via
    deterministic replay or instrumentation showing two CreateUserInternalAsync calls reading
    MaxAsync before either SaveChangesAsync commits.
  replay_conditions: >-
    Fresh DB fixture per run; record barrier timing / thread schedule (or RewindVM recording)
    and report successes as well as violations across repeat budget.
stateful_sequence:
  initial_model: "Users = {admin}; UserData(u, M) = default for all u."
  guarded_transitions:
    - "ConcurrentCreateUsers([name_1..name_k]): adds distinct users with unique InternalIds."
    - "SetUserData(u_0, M, fav=true, pos=P): updates model only for (u_0, M)."
    - "ReadItemsBatch(u_j, M) [j != 0]: must observe default UserData for (u_j, M)."
  reset: "Reset jellyfin.db and restart server (clearing UserDataManager._cache) between trials."
  first_observation_point: "After concurrent user creation (DB check) and after u_0 write + u_j batch read (API check)."
results: []
review: pending
```

---

### `RESEARCHER-06-P05` — Administrator Survival under Concurrent Mutations & Atomic Rejection on User Deletion

```yaml
id: RESEARCHER-06-P05
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Partial-failure atomicity on rejected requests and concurrency/thread interleavings across user, session, and playlist subsystems
source_evidence:
  - "Jellyfin.Api/Controllers/UserController.cs:UserController.DeleteUser (DELETE /Users/{userId}, lines 150-165) calls _sessionManager.RevokeUserTokens(user.Id, null) and _playlistManager.RemovePlaylistsAsync(userId) BEFORE calling _userManager.DeleteUserAsync(userId)"
  - "Jellyfin.Server.Implementations/Users/UserManager.cs:UserManager.DeleteUserAsync (lines 410-465) locks only per-user _userLock.LockAsync(userId), then checks userCount == 1 and adminCount == 1 via CountAsync without cross-user serialization or transaction"
  - "Jellyfin.Api/Controllers/UserController.cs:UserController.UpdateUserPolicy (POST /Users/{userId}/Policy, lines 417-452) checks _userManager.GetUsers().Count(IsAdministrator) == 1 and enabled-user count == 1 OUTSIDE any lock, then calls _userManager.UpdatePolicyAsync(userId, newPolicy)"
  - "Jellyfin.Server.Implementations/Users/UserManager.cs:UserManager.UpdatePolicyAsync (lines 848-928) locks only per-user _userLock.LockAsync(userId) and performs NO last-admin or last-enabled-user check"
  - "Emby.Server.Implementations/Playlists/PlaylistManager.cs:PlaylistManager.RemovePlaylistsAsync (lines 586-615) deletes private playlists and reassigns shared playlists immediately"
expectation: >-
  Given a running Jellyfin server with a valid set of users containing at least one enabled
  administrator:
  (1) Atomic rejection (sequential): When DELETE /Users/{targetId} is rejected because deleting
  targetId would violate the last-user or last-administrator rule, the server must return an
  error AND leave targetId's active access tokens valid and all of targetId's owned/shared
  playlists intact (zero destructive side effects from a rejected delete);
  (2) Admin-survival under concurrency: For any concurrent combination of DELETE /Users/{id}
  and POST /Users/{id}/Policy (setting IsAdministrator=false or IsDisabled=true) targeting the
  last two administrators (or last two enabled users), at least one request must fail so that
  the committed database ALWAYS retains >= 1 enabled administrator user (and >= 1 enabled user).
basis: documented (UserManager.DeleteUserAsync explicitly throws "there must be at least one user / admin user in the system", and UserController.UpdateUserPolicy explicitly returns 403 "There must be at least one user in the system with administrative access." / "Administrators cannot be disabled." / "There must be at least one enabled user in the system.")
alternative: >-
  For (1), one might argue that revoking tokens and removing playlists before deleting a user
  is a cleanup ordering convenience, except when DeleteUserAsync rejects the request the caller
  is actively logged out (their own admin token is revoked!) and their playlists are permanently
  deleted despite the delete failing — there is no legitimate product rationale for a rejected
  DELETE to destroy the user's session and playlists.
  For (2), under concurrent admin mutations either request A or request B may legitimately win;
  only the outcome where BOTH succeed (leaving 0 admins) is forbidden.
priority_and_reason: >-
  Critical — (1) deterministically locks out an admin's session and deletes their playlists on
  a single rejected API call without any concurrency; (2) under concurrent admin deletions or
  demotions, permanently leaves the server with 0 administrators, requiring direct SQLite edits
  to regain administrative access.
preconditions: >-
  Running Jellyfin server with:
  - For (1): 1 admin user A (with active auth token T_A and >=1 private playlist P_A and >=1
    shared playlist P_S owned by A), optionally alongside non-admin user U.
  - For (2): 2 enabled admin users A and B (each with valid admin tokens T_A, T_B) and 0 other
    admin users.
generator: >-
  Generate two campaign suites:
  (A) Sequential rejected-delete suite: target = sole admin A (with 0 or 1 non-admin users),
  with 0..3 private playlists and 0..2 shared playlists owned by A; invoke DELETE /Users/{A}.
  (B) Concurrent last-two-admin suite: release simultaneous pairs of requests at a barrier:
    - DELETE /Users/{A} || DELETE /Users/{B}
    - POST /Users/{A}/Policy (IsAdministrator=false) || POST /Users/{B}/Policy (IsAdministrator=false)
    - DELETE /Users/{A} || POST /Users/{B}/Policy (IsAdministrator=false)
input_partitions:
  - "Sequential DELETE /Users/{A} when A is the only user in the system (with active token + private playlist)"
  - "Sequential DELETE /Users/{A} when A is the sole admin alongside a non-admin user (with shared playlist)"
  - "Concurrent DELETE /Users/{A} || DELETE /Users/{B} when A and B are the only two admins"
  - "Concurrent POST /Users/{A}/Policy(IsAdmin=false) || POST /Users/{B}/Policy(IsAdmin=false)"
  - "Concurrent DELETE /Users/{A} || POST /Users/{B}/Policy(IsAdmin=false)"
  - "Control: sequential DELETE /Users/{A} followed by DELETE /Users/{B} (second must be rejected, B stays admin)"
trigger_evidence: >-
  (1) For sequential rejection: DELETE /Users/{A} returns non-2xx (4xx/5xx) and user A still
  exists in SQLite Users table.
  (2) For concurrent suite: wall-clock request intervals of the two admin-removing requests
  overlap (max(start) < min(end)), and at least one of the two requests completed with 204.
oracle: >-
  Independent SQLite query on jellyfin.db (Users, Permissions, Devices/tokens, BaseItems
  playlists) PLUS authenticated API probe using token T_A (GET /Users/Me) and playlist listing.
  Rules:
  - Sequential rejection: after rejected DELETE /Users/{A}, GET /Users/Me with T_A must still
    return HTTP 200 (token NOT revoked), and every playlist owned by A before the call must
    still exist with identical OwnerUserId == A and identical Shares.
  - Concurrent suite: after both concurrent requests complete, SQLite query
    COUNT(*) of Users having Permission(IsAdministrator=true) AND NOT Permission(IsDisabled=true)
    MUST be >= 1, AND total Users count MUST be >= 1. If count == 0, VIOLATION.
smallest_plausible_counterexample: >-
  [Hypothetical - Part 1] Server has sole admin A with token T_A and private playlist "Favorites".
  Admin calls DELETE /Users/{A}. UserController.DeleteUser revokes T_A in DB, deletes playlist
  "Favorites" via PlaylistManager.RemovePlaylistsAsync, then DeleteUserAsync throws
  InvalidOperationException ("there must be at least one user in the system"). Request fails,
  yet T_A now receives HTTP 401 Unauthorized and playlist "Favorites" is gone forever.
  [Hypothetical - Part 2] Server has two admins A and B. Concurrent DELETE /Users/{A} and
  DELETE /Users/{B} acquire distinct per-user locks _userLock(A) and _userLock(B), both query
  adminCount == 2, and both commit Remove + SaveChangesAsync, leaving 0 users and 0 admins.
positive_control: >-
  Execute Part 1 directly on an unpatched Jellyfin 12.4.0 server (100% deterministic): oracle
  observes HTTP 401 on T_A and missing playlist after the failed DELETE and flags VIOLATION.
  Execute Part 2 under barrier/interleaving: oracle detects 0 enabled admins in SQLite.
negative_control: >-
  Validate deletion eligibility (and serialize cross-user admin/count mutations) BEFORE revoking
  tokens or removing playlists: Part 1 keeps T_A valid (HTTP 200) and playlist intact; Part 2
  allows exactly one admin removal and rejects the other, leaving >= 1 enabled admin.
disconfirming_test: >-
  With two admins A and B, execute DELETE /Users/{A} sequentially (no overlap), then confirm
  A's tokens are revoked, A's private playlists are removed, A is deleted, and B remains an
  enabled administrator; then attempt DELETE /Users/{B} and confirm B is NOT deleted.
exclusion_criteria: >-
  Exclude concurrent trials where request intervals did not overlap or where neither request
  succeeded due to unrelated auth/network failure.
reproduction: >-
  (Part 1) Fresh server with 1 admin A + 1 private playlist; call DELETE /Users/{A} with T_A;
  verify error status, then call GET /Users/Me with T_A (401) and check playlists in DB.
  (Part 2) Fresh server with 2 admins A and B; fire simultaneous DELETE /Users/{A} and
  DELETE /Users/{B} (or concurrent Policy demotions) across repeated trials or deterministic
  RewindVM schedule exploration; inspect Users & Permissions tables in jellyfin.db.
schedule_variation:
  permitted_outcomes: >-
    For two concurrent admin-removing operations op(A) and op(B) on the last two admins:
    {op(A) succeeds & op(B) fails}, {op(B) succeeds & op(A) fails}, or {both fail}.
    {both succeed} is strictly forbidden.
  overlap_witness: >-
    Overlapping HTTP/handler intervals [t_start_A, t_end_A] and [t_start_B, t_end_B] (and
    for RewindVM/instrumented runs, both CountAsync queries executing before either commit).
  replay_conditions: >-
    Fresh 2-admin SQLite snapshot per trial; record HTTP timings, responses, and repeat count
    (and thread schedule if replayed deterministically).
stateful_sequence:
  initial_model: "Admins = {A} (Part 1) or {A, B} (Part 2); Tokens(A) = {T_A}; Playlists(A) = {P_A}."
  guarded_transitions:
    - "DeleteUser(u) [|Admins| == 1 and u in Admins]: must fail; Tokens(u) and Playlists(u) unchanged."
    - "ConcurrentRemoveAdmins(A, B) [Admins == {A, B}]: post-state must satisfy |EnabledAdmins| >= 1."
  reset: "Restore clean SQLite fixture between trials."
  first_observation_point: "Immediately after HTTP response(s) return."
results: []
review: pending
```

---

### `RESEARCHER-06-P06` — Scheduled Task Queue Retention & Single-Instance Exclusion under Overlapping Triggers

```yaml
id: RESEARCHER-06-P06
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Concurrency/thread interleavings, lost queued work, cancellation races, and bounded progress
source_evidence:
  - "Emby.Server.Implementations/ScheduledTasks/TaskManager.cs:TaskManager.QueueScheduledTask (lines 157-172) enqueues (type, options) into _taskQueue when task.State != TaskState.Idle"
  - "Emby.Server.Implementations/ScheduledTasks/TaskManager.cs:TaskManager.ExecuteQueuedTasks (lines 242-261) is called from OnTaskCompleted for ANY completed task, dequeues EVERY entry from _taskQueue, and silently discards any entry whose worker State != TaskState.Idle without re-enqueuing it"
  - "Emby.Server.Implementations/ScheduledTasks/TaskManager.cs:TaskManager.CancelIfRunningAndQueue (lines 52-59) cancels task A and immediately calls QueueScheduledTask<A>, which enqueues A while A is still Cancelling"
  - "Emby.Server.Implementations/ScheduledTasks/TaskManager.cs:TaskManager.Execute<T> (lines 111-135) and QueueScheduledTask check task.State == TaskState.Idle under lock(_taskQueue), then invoke ScheduledTaskWorker.Execute without awaiting or synchronously marking State != Idle"
  - "Emby.Server.Implementations/ScheduledTasks/ScheduledTaskWorker.cs:ScheduledTaskWorker.Execute & ExecuteInternal (lines 285-353) launches Task.Run(() => ExecuteInternal) and sets CurrentCancellationTokenSource only asynchronously on a thread-pool worker (no lock/Interlocked)"
  - "Emby.Server.Implementations/ScheduledTasks/ScheduledTaskWorker.cs:ScheduledTaskWorker.CancelIfRunning (lines 376-383) checks State == TaskState.Running then calls CurrentCancellationTokenSource.Cancel() without synchronization against ExecuteInternal's Dispose()+null assignment (lines 348-349)"
  - "Emby.Server.Implementations/Library/LibraryManager.cs:LibraryManager.ValidateMediaLibrary (lines 1403-1409) relies on _taskManager.CancelIfRunningAndQueue<RefreshMediaLibraryTask>()"
  - "Jellyfin.Api/Controllers/ScheduledTasksController.cs:StartTask (POST /ScheduledTasks/Running/{taskId}) and StopTask (DELETE /ScheduledTasks/Running/{taskId})"
expectation: >-
  Given a TaskManager managing scheduled task workers {A, B, ...}:
  (1) Queue retention (no silent work loss): When task A is in State Running or Cancelling and
  QueueScheduledTask<A> (or CancelIfRunningAndQueue<A>) is called, the completion of any
  unrelated task B while A is still non-Idle MUST NOT drop A from the pending queue; after A's
  in-flight execution finishes, A must begin a new execution within bounded deadline D.
  (2) Single-instance mutual exclusion & cancellation safety: Under any concurrent sequence of
  QueueScheduledTask<A>, Execute<A>, POST /ScheduledTasks/Running/{A}, and CancelIfRunning<A> /
  DELETE /ScheduledTasks/Running/{A}, at most ONE invocation of A.ExecuteAsync may be active
  at any instant, no CancelIfRunning call may throw NullReferenceException / ObjectDisposedException,
  and once all starts/cancels quiesce, A.State must return to TaskState.Idle.
basis: inferred (TaskManager.QueueScheduledTask and CancelIfRunningAndQueue exist specifically to guarantee a follow-up run — e.g. RefreshMediaLibraryTask re-scanning after new files/library changes — and ScheduledTaskWorker.ExecuteInternal explicitly enforces single-instance execution via "Cannot execute a Task that is already running")
alternative: >-
  For (1), deduplicating multiple queued requests for the SAME task A into a single follow-up
  run is legitimate and intended (notice TaskManager.ExecuteQueuedTasks deduplicates by
  item.Item1). However, dropping a queued run of task A solely because an unrelated task B
  finished first has no legitimate interpretation.
  For (2), rejecting a second explicit StartTask HTTP call while task A is Running is
  legitimate; spawning two overlapping ExecuteAsync instances or throwing an unobserved
  exception / NullReferenceException is not.
priority_and_reason: >-
  High — library scans (RefreshMediaLibraryTask) are queued via CancelIfRunningAndQueue and
  QueueScheduledTask when libraries or files change. Any quick unrelated scheduled task
  (e.g., CleanCache, ActivityLog, plugin/chapter task) completing while a scan is running or
  cancelling silently erases the queued rescan, leaving newly added/removed media unindexed
  indefinitely.
preconditions: >-
  TaskManager initialized with at least two controllable scheduled tasks A (long/controllable
  via Gate/TaskCompletionSource or realistic RefreshMediaLibraryTask) and B (short task that
  completes quickly while A is Running or Cancelling), or full Jellyfin server with two
  scheduled tasks triggered via API/internal triggers.
generator: >-
  Generate stateful action histories over tasks {A, B, C} drawn from:
  {Start(t), Queue(t), CancelAndQueue(t), Cancel(t), CompleteRunning(t), Wait(ms)},
  including concurrent burst pairs (Start(A) || Start(A), Queue(A) || Queue(A),
  Cancel(A) || CompleteRunning(A)) and swarm subsets that toggle optional actions (e.g.,
  omitting Cancel or omitting unrelated tasks B/C vs enabling them).
input_partitions:
  - "Deterministic cross-task queue drain: Start(A) -> Queue(A) -> Start(B) -> Complete(B) -> Complete(A)"
  - "CancelIfRunningAndQueue while B finishes: Start(A) -> CancelAndQueue(A) -> Complete(B) -> Complete(A)"
  - "Concurrent launch race: Start(A) || Start(A) (or Queue(A) || Queue(A)) from Idle state"
  - "Cancel vs completion race: CancelIfRunning(A) racing with A.ExecuteAsync returning"
  - "Single-task control (no unrelated task B): Start(A) -> Queue(A) -> Complete(A) (follow-up must run)"
trigger_evidence: >-
  Event trace recording timestamps and execution sequence numbers of:
  (a) Queue/CancelAndQueue invoked while A.State in {Running, Cancelling};
  (b) TaskCompleted observed for unrelated task B BEFORE TaskCompleted for A's first run;
  (c) For launch/cancel races: overlapping client call intervals plus TaskExecuting/TaskCompleted
  events (and atomic in-flight counter max_concurrency inside A.ExecuteAsync).
oracle: >-
  Independent observer subscribed to TaskExecuting / TaskCompleted events plus instrumented
  atomic in-flight counter inside task A (or GET /ScheduledTasks/{id} LastExecutionResult
  StartTimeUtc/EndTimeUtc timestamps at HTTP boundary).
  Rules:
  - Queue retention: if Queue(A) or CancelAndQueue(A) was called at t_q while run #k of A was
    active, then a run #(k+1) of A MUST start (StartTimeUtc >= end of run #k) within deadline
    D = 5s after run #k completes, regardless of whether unrelated tasks B/C completed in between.
  - Mutual exclusion: max observed concurrent invocations of A.ExecuteAsync must be <= 1, and
    no unhandled/unobserved InvalidOperationException, NullReferenceException, or
    ObjectDisposedException may occur.
  - Quiescence: after all tasks complete, State == TaskState.Idle.
smallest_plausible_counterexample: >-
  [Hypothetical] Task A starts running (run #1). Caller invokes QueueScheduledTask<A>() while
  A.State == Running -> A is placed in _taskQueue. Unrelated Task B starts and finishes
  (OnTaskCompleted(B) -> ExecuteQueuedTasks()). ExecuteQueuedTasks dequeues A from _taskQueue,
  checks A.State == Idle (false!), and discards A without re-enqueuing. Run #1 of A finishes;
  OnTaskCompleted(A) -> ExecuteQueuedTasks() finds _taskQueue empty. A's queued run #2 NEVER
  executes (times out after deadline D).
positive_control: >-
  Run the 5-step sequence [Start(A), Queue(A), Start(B), Complete(B), Complete(A)] on current
  TaskManager: run #2 of A never starts within D=5s, and oracle reports a Timeout/LostWork VIOLATION.
negative_control: >-
  Run the control sequence WITHOUT Task B ([Start(A), Queue(A), Complete(A)]): run #2 of A
  starts immediately when run #1 completes, and oracle accepts.
disconfirming_test: >-
  Verify that re-queuing still-running entries in ExecuteQueuedTasks (leaving non-Idle tasks in
  _taskQueue) makes the 5-step sequence pass with run #2 executing after run #1 completes.
exclusion_criteria: >-
  Exclude trials where Task B completed AFTER Task A's run #1 already finished (trigger for
  cross-task eviction not reached), or where Task A is disabled (IConfigurableScheduledTask.IsEnabled == false).
reproduction: >-
  Using TaskManager with two tasks (or live Jellyfin triggering RefreshMediaLibraryTask while
  triggering a fast task like CleanActivityLogTask / DeleteCacheFileTask): start A, queue A
  again (or call ValidateMediaLibrary), run fast task B to completion while A is still running,
  let A finish, and observe whether A starts a second run within 5s.
stateful_sequence:
  initial_model: "For each task t: running(t)=false, queued(t)=false, runs(t)=0."
  guarded_transitions:
    - "Queue(t): if !running(t) then running(t):=true else queued(t):=true."
    - "CancelAndQueue(t): if running(t) then cancelling(t):=true; queued(t):=true else running(t):=true."
    - "Complete(t): running(t):=false, runs(t)++; if queued(t) then queued(t):=false, running(t):=true (must NOT affect queued(u) for u != t)."
  reset: "Instantiate fresh TaskManager and workers (empty _taskQueue) between trials."
  first_observation_point: "After Complete(A) of run #1 plus polling window up to deadline D."
bounded_progress:
  clock: "Monotonic Stopwatch clock."
  start: "Timestamp when run #k of task A emits TaskCompleted."
  deadline: "5 seconds (test harness) / 10 seconds (full server API polling at 100ms intervals)."
  cancellation: "Disposing TaskManager or disabling task A cancels the follow-up expectation."
  timeout_verdict: "VIOLATION (lost queued task) if run #(k+1) has not entered Running/Completed by deadline while TaskManager is active and A is enabled."
classical_swarm:
  feature_universe: "[Start(A), Queue(A), CancelAndQueue(A), Cancel(A), Start(B), Start(C), ConcurrentStart(A)]"
  mandatory_actions: "[CompleteRunning(*), ObserveState(*)]"
  subset_policy: "Fair coin (p=0.5) per optional feature fixed per trial; retain all-enabled baseline and record targeted {Queue(A), Start(B)} vs {Queue(A)} omission comparison."
  baseline: "All features enabled with identical step limit (25 steps/trial) and trial count."
  budget: "200 trials per arm (equal trial count and equal wall-clock cap); omitting Cancel(A) lets A stay Running longer while B finishes; omitting Start(B)/Start(C) isolates single-task queueing."
schedule_variation:
  permitted_outcomes: >-
    For overlapping Start(A) calls: exactly 1 concurrent run (optional 1 queued follow-up if
    Queue semantics used). For Cancel(A) || Complete(A): run finishes with Completed or Cancelled
    and transitions cleanly to Idle without exception.
  overlap_witness: >-
    Recorded thread/task timestamps showing second Start/Queue/Cancel invoked while first
    ExecuteInternal is between Task.Run scheduling and CurrentCancellationTokenSource disposal.
  replay_conditions: >-
    Deterministic test tasks with explicit TaskCompletionSource gates for queue-retention cases;
    repeat budget (N=100) or deterministic schedule replay (RewindVM) for launch/cancel races.
results: []
review: pending
```

---

### `RESEARCHER-06-P07` — Transcoding Process & HLS Artifact Teardown under Cancellation, Exit Races & Lock Faults

```yaml
id: RESEARCHER-06-P07
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Cancellation & timeouts, concurrency/thread interleavings, resource/process cleanup, and storage/file-lock faults
source_evidence:
  - "MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs:TranscodeManager.StartFfMpeg (lines 487-576) registers transcodingJob in _activeTranscodingJobs via OnTranscodeBeginning BEFORE opening logStream/writing log header and BEFORE process.Start(), and does NOT kill the spawned FFmpeg process or remove transcodingJob when cancellationTokenSource is cancelled during the File.Exists wait loop (lines 548-563)"
  - "MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs:TranscodeManager.DeletePartialStreamFiles & DeleteHlsPartialStreamFiles (lines 247-315) throws AggregateException wrapping IOExceptions in DeleteHlsPartialStreamFiles, which bypasses 'catch (IOException)' in DeletePartialStreamFiles and permanently skips the 10-attempt retry loop for HLS streams"
  - "MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs:TranscodeManager.OnFfMpegProcessExited (lines 651-671) calls job.Dispose() (setting job.Process = null and disposing Process) WITHOUT acquiring TranscodingJob._processLock"
  - "MediaBrowser.Controller/MediaEncoding/TranscodingJob.cs:TranscodingJob.Stop (lines 296-327) reads Process and calls process!.StandardInput.WriteLine('q') under _processLock, catching only InvalidOperationException (not ObjectDisposedException or NullReferenceException if OnFfMpegProcessExited calls Dispose() concurrently)"
  - "Jellyfin.Api/Controllers/DynamicHlsController.cs:DynamicHlsController.GetLiveHlsStream (lines 258-334) creates an unlinked CancellationTokenSource (ignoring HttpContext.RequestAborted) and does not kill job or call OnTranscodeEndRequest if WaitForMinimumSegmentCount throws"
  - "Jellyfin.Api/Controllers/DynamicHlsController.cs:DynamicHlsController.GetDynamicSegment & WaitForActiveTranscodingRequests (lines 1455-1560) holds _transcodeManager.LockAsync(playlistPath) while spinning indefinitely on job.ActiveRequestCount > 0"
  - "MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs:TranscodeManager.Dispose (lines 751-756) does not terminate active FFmpeg jobs on shutdown"
expectation: >-
  Given a running Jellyfin server serving HLS or progressive transcodes via FFmpeg:
  (1) Mid-start failure/cancellation cleanup: When StartFfMpeg fails during log creation (e.g.
  ENOSPC on LogDirectoryPath) or is cancelled while waiting for the initial output file/segments,
  no orphaned FFmpeg OS process may remain alive past teardown deadline D_kill, no phantom
  TranscodingJob may remain in _activeTranscodingJobs, and no leaked ActiveRequestCount > 0
  may cause WaitForActiveTranscodingRequests to deadlock subsequent seeks on the same stream;
  (2) Stop/Exit race safety: When KillTranscodingJob / TranscodingJob.Stop executes concurrently
  with natural FFmpeg exit (OnFfMpegProcessExited), teardown must complete cleanly without
  NullReferenceException or ObjectDisposedException;
  (3) Transient HLS file-lock cleanup retry: When KillTranscodingJob deletes HLS partial files
  and a segment file experiences a brief transient IOException (e.g., locked for < 1.5s while a
  reader closes), DeletePartialStreamFiles must retry and remove all partial HLS files once the
  lock clears (instead of aborting on attempt 1 due to AggregateException).
basis: inferred (TranscodeManager explicitly implements kill timers, KillTranscodingJobs, 10x retry in DeletePartialStreamFiles, and OnTranscodeFailedToStart to prevent orphaned FFmpeg processes and unbounded transcode-cache growth)
alternative: >-
  For HLS segments, a short grace delay (1500ms initial delay + retry backoff, or scheduled
  DeleteTranscodeFileTask cleanup later) is acceptable when a file is temporarily locked, and
  for live/VOD HLS, intentionally keeping a transcoding job alive across individual segment
  requests until the 60s kill timer expires is normal when playback is active. However:
  (a) a job whose startup itself failed or was cancelled before returning a response never has
  its kill timer started at all; (b) DeletePartialStreamFiles already explicitly attempts to
  retry IOExceptions 10 times, so failing to retry HLS due to AggregateException wrapping is
  unambiguously unintended; (c) crashing Stop() with NullReferenceException / ObjectDisposedException
  on exit race is unambiguously unintended.
priority_and_reason: >-
  High — orphaned FFmpeg processes consume sustained CPU/GPU/VRAM and fill the transcode
  storage volume until ENOSPC crashes the server; a leaked ActiveRequestCount permanently
  deadlocks the per-playlist _transcodingLocks entry for that playback session; and broken
  HLS deletion retries leak gigabytes of stale segments on transient file locks.
preconditions: >-
  Running Jellyfin server with a real (or controllable stub) ffmpeg binary and a sample video
  item requiring transcoding, with observable OS process table (`ps` / child PID tracking),
  transcode directory, and log directory.
generator: >-
  Generate transcode lifecycle scenarios combining:
  (a) StartFfMpeg cancelled (via CTS cancel / client abort) after FFmpeg spawns but before
  ffmpegTargetFile appears (e.g., slow-starting source or stub ffmpeg delaying first segment);
  (b) LogDirectoryPath ENOSPC / read-only fault triggered during StartFfMpeg log header write;
  (c) Concurrent KillTranscodingJobs(deviceId, playSessionId, _ => true) fired at the exact
  moment FFmpeg exits naturally (varying exit delay 0..50ms);
  (d) KillTranscodingJob with delete=true while one HLS segment file is transiently held
  un-deletable / returning IOException for 600ms (well within the 10 * 500ms retry window).
input_partitions:
  - "Cancellation during StartFfMpeg File.Exists wait loop (after process.Start(), before output file created)"
  - "ENOSPC / IOException during StartFfMpeg logStream creation or WriteAsync (after OnTranscodeBeginning)"
  - "KillTranscodingJob racing with OnFfMpegProcessExited (FFmpeg exits 0..50ms around Stop())"
  - "HLS KillTranscodingJob with transient IOException on 1 of N segment files clearing after 600ms"
  - "Seek after failed/cancelled segment request (verifying WaitForActiveTranscodingRequests does not hang)"
  - "Clean control: normal HLS playback + explicit playback stop -> FFmpeg exits and all HLS files deleted"
trigger_evidence: >-
  (1) Process witness: FFmpeg PID spawned (observed via /proc or stub wrapper log) before
  cancellation/kill.
  (2) Fault witness: exact IOException / cancellation / concurrent Stop+Exited overlap logged.
  (3) For HLS retry: file-system interceptor or mock IFileSystem confirming DeleteFile threw
  IOException on attempt 1 and succeeded on a subsequent attempt (or failed to be called again).
oracle: >-
  Independent OS-level and filesystem observer:
  - Process oracle: within D_kill = 10s of cancellation/failure/kill, zero child ffmpeg
    processes for that playSessionId remain alive in OS process table.
  - Job-table / liveness oracle: GetTranscodingJob(playSessionId) == null (or subsequent seek
    request on the same playlistPath completes within D_seek = 10s without hanging in
    WaitForActiveTranscodingRequests).
  - Exception oracle: KillTranscodingJob / Stop() never throws NullReferenceException or
    ObjectDisposedException.
  - Artifact oracle (for transient 600ms HLS lock): after D_clean = 10s, zero partial HLS files
    matching the job prefix remain in the transcode directory.
smallest_plausible_counterexample: >-
  [Hypothetical - Cancel leak] Client initiates HLS transcode (StartFfMpeg spawns ffmpeg PID P).
  Before segment 0 is written, cancellationTokenSource is cancelled; Task.Delay(100, token) in
  StartFfMpeg throws TaskCanceledException. Neither StartFfMpeg nor DynamicHlsController kills
  PID P or calls OnTranscodeEndRequest; PID P runs to full-movie completion writing GBs to disk,
  and transcodingJob remains in _activeTranscodingJobs with ActiveRequestCount == 1, causing any
  later seek to hang forever in WaitForActiveTranscodingRequests.
  [Hypothetical - HLS retry bug] KillTranscodingJob deletes 3 HLS segments; segment 1 throws
  transient IOException on attempt 1 (clears 200ms later). DeleteHlsPartialStreamFiles wraps it
  in AggregateException; DeletePartialStreamFiles catches Exception instead of IOException and
  exits without retrying, permanently leaking segment 1 on disk.
positive_control: >-
  Run (a) StartFfMpeg cancelled while stub ffmpeg sleeps 30s before writing output, and (b)
  KillTranscodingJob with mock IFileSystem throwing IOException once on segment 1: oracle
  catches surviving ffmpeg PID / leaked ActiveRequestCount and catches undeleted segment 1
  (DeleteFile called only once).
negative_control: >-
  Run clean HLS stream start + normal stop with no transient lock and no mid-start cancel:
  ffmpeg exits cleanly, _activeTranscodingJobs is empty, and all HLS files are deleted;
  oracle accepts.
intervention: >-
  Controlled faults: (1) slow-start stub ffmpeg + CTS cancel during wait loop; (2) single-shot
  IOException on HLS segment delete (clearing after 600ms); (3) tight Stop() vs Process.Exited
  race; (4) ENOSPC on LogDirectoryPath. Pair each with matched clean control run.
disconfirming_test: >-
  On a healthy progressive stream where DeleteProgressivePartialStreamFiles throws a single
  transient IOException (not wrapped in AggregateException), confirm DeletePartialStreamFiles
  DOES retry and deletes the file — isolating the HLS AggregateException mismatch.
exclusion_criteria: >-
  Exclude trials where cancellation fired before process.Start() (except in the dedicated
  logStream-ENOSPC partition), or where the transient HLS lock persisted longer than the
  maximum retry window (1500ms + 9 * 500ms = 6000ms).
reproduction: >-
  Use a disposable Jellyfin fixture (or TranscodeManager unit/integration harness) with a
  controllable ffmpeg script; trigger mid-start cancel, Stop-vs-Exit race, and 1-shot
  IOException on HLS segment delete; inspect surviving PIDs, _activeTranscodingJobs / seek
  responsiveness, exception logs, and remaining files in transcode cache.
bounded_progress:
  clock: "Monotonic Stopwatch clock."
  start: "Moment cancellation/kill/failure occurs."
  deadline: "D_kill = 10s for FFmpeg exit (Stop waits up to 5s after 'q' before Kill()); D_clean = 10s for HLS artifact deletion; D_seek = 10s for follow-up seek."
  cancellation: "N/A (cancellation is the trigger)."
  timeout_verdict: "VIOLATION (orphaned process, hung lock, or leaked HLS segments) if condition still fails at deadline."
schedule_variation:
  permitted_outcomes: >-
    When Stop() races with OnFfMpegProcessExited: FFmpeg ends up exited, job is disposed and
    removed from _activeTranscodingJobs, and neither thread throws NullReferenceException or
    ObjectDisposedException.
  overlap_witness: >-
    Both OnFfMpegProcessExited and TranscodingJob.Stop execute within the same 50ms window
    around process exit (verified via timestamps or deterministic replay).
  replay_conditions: >-
    Fresh TranscodingJob/stub process per trial; repeat budget N=50 or deterministic schedule
    exploration (RewindVM) for the Stop-vs-Dispose interleaving.
results: []
review: pending
```

---

## Open Product Questions

1. **Configuration durability contract (`RESEARCHER-06-P01`)**: Is `system.xml` (and named configs like `encoding.xml`, `network.xml`) expected to survive `ENOSPC` / `SIGKILL` via write-temp + fsync + atomic rename, and should `ConfigurationHelper.GetXmlConfiguration` refuse to overwrite a corrupt `system.xml` with defaults (especially when `jellyfin.db` already exists) rather than silently resetting `IsStartupWizardCompleted = false`?
2. **Backup restore staging & `PreInitialisation` migrations (`RESEARCHER-06-P02`)**: Should `BackupService.RestoreBackupAsync` validate archive completeness and wrap database purge+load in a transaction (or stage into temporary directories/DB before swapping) so failed restores cannot destroy the live server? Additionally, in `Program.cs`, `ApplyStartupMigrationAsync` (`PreInitialisation` stage, e.g. `FixNullEncoderPreset`) runs once *before* the `do { await StartServer(...); } while (_restartOnShutdown);` loop — when restoring an older-version backup via `--restore-archive` or `POST /Backup/Restore`, is skipping `PreInitialisation` migrations on the restored archive intentional or an oversight?
3. **Migration rollback vs. shutdown WAL checkpointing (`RESEARCHER-06-P03`)**: When a migration fails and `SqliteDatabaseProvider.RestoreBackupFast` refuses rollback because the WAL cannot be retired, should `Program.StartServer`'s `finally` block skip `RunShutdownTask` (`PRAGMA wal_checkpoint(TRUNCATE)`) so the failed migration's WAL is not baked permanently into `jellyfin.db`, and should `MigrateStepAsync` dispose its `dbContext` before invoking `RestoreBackupFast`?
4. **User deletion failure semantics (`RESEARCHER-06-P05`)**: When `DELETE /Users/{userId}` fails (last admin, last user, or DB error), should token revocation (`RevokeUserTokens`) and playlist cleanup (`RemovePlaylistsAsync`) be deferred until after `DeleteUserAsync` commits (or made conditional on pre-validated deletion)?
5. **QuickConnect expiration & concurrent authorization (`Coverage Gap` below)**: In `Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs`, `AuthorizeRequest` sets `result.DateAdded = DateTime.UtcNow.Add(TimeSpan.FromMinutes(1))` with a comment saying "expires one minute into the future", whereas `ExpireRequests` expires entries where `DateAdded < DateTime.UtcNow.AddMinutes(-10)` — effectively making authorized codes expire **11 minutes** in the future rather than 1 minute. Is the intended post-authorization expiry 1 minute or 11 minutes, and must concurrent `AuthorizeRequest(userA, code)` / `AuthorizeRequest(userB, code)` calls guarantee a single winning authorizer?
6. **`DatabaseLockingBehaviorTypes.Pessimistic` support boundary**: `PessimisticLockBehavior.cs` explicitly documents in its XML remarks that holding `ReaderWriterLockSlim` across async transactions is unsafe and can throw `SynchronizationLockException` or deadlock. Is `Pessimistic` mode deprecated/unsupported for async code paths in 12.4.0, or should it be replaced with an async-safe semaphore?

---

## Coverage Gaps

The following high-value adverse-condition / concurrency / durability areas were observed during exploration but not promoted into the 7 primary worksheets above (candidates for catalogue extension):

1. **QuickConnect concurrent authorization & code collision (`Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs`)**: `AuthorizeRequest` performs an unlocked check-then-await (`if (result.Authenticated)` -> `await _sessionManager.AuthenticateDirect(...)`), allowing two concurrent callers for the same 6-digit code to both mint DB tokens and return `true` while overwriting `_authorizedSecrets[result.Secret]`; `TryConnect` also overwrites `_currentRequests[code]` on 6-digit collision without `TryAdd`.
2. **Plugin installation partial extraction, cancellation residue, and memory amplification (`Emby.Server.Implementations/Updates/InstallationManager.cs`)**: `PerformPackageInstallation` buffers the full plugin archive into an unbounded `MemoryStream`, deletes any existing `targetDir` before `ZipFile.ExtractToDirectoryAsync`, leaves partially extracted directories in `PluginsPath` on cancellation/ENOSPC/corrupt ZIP, and does not serialize concurrent installs of the same plugin+version.
3. **Concurrent `BackupService.CreateBackupAsync` filename collision & scan TOCTOU (`Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs`)**: `IsScanRunning` is checked once at entry without mutual exclusion against a library scan starting immediately after; two concurrent `CreateBackupAsync` calls in the same second compute the identical `jellyfin-backup-yyyyMMddHHmmss.zip` path and both open it with `File.OpenWrite`; and the `MoveNextAsync()` catch loop skips any exception (including DB/IO failures) and can silently emit an incomplete backup marked successful.
4. **`UserDataManager` concurrent write-cache reordering & deferred-transaction contention (`Emby.Server.Implementations/Library/UserDataManager.cs`)**: `SaveUserData` updates `_cache` and `item.UserData` outside any lock after `transaction.Commit()`, allowing slower Thread 1 (older DB commit) to overwrite `_cache` after Thread 2 (newer DB commit); additionally, `SaveUserData(User, BaseItem, UpdateUserItemDataDto, ...)` performs an unsynchronized read-modify-write.
5. **Non-atomic playlist file & trickplay writes under ENOSPC/crash (`Emby.Server.Implementations/Playlists/PlaylistManager.cs`, `Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs`)**: `PlaylistManager.SavePlaylistFile` writes `.m3u`/`.m3u8`/`.wpl`/`.zpl`/`.pls` in-place via `File.WriteAllText`; `TrickplayManager.CreateTiles` deletes `outputDir` before `_fileSystem.MoveDirectory(workDir, outputDir)` (non-atomic cross-volume replace).
6. **SQLite `OptimisticLockBehavior` cancellation ignoring & partial-transaction retry (`src/Jellyfin.Database/Jellyfin.Database.Implementations/Locking/OptimisticLockBehavior.cs`)**: Polly's `ExecuteAsync` in `RetryInterceptor` / `TransactionLockingInterceptor` does not pass `cancellationToken` into Polly's retry sleep loop, delaying shutdown/request cancellation under sustained DB lock contention.
7. **Live TV / LibraryMonitor / MediaSourceManager / SessionManager**: Not deeply audited in this round due to time/scope prioritization; file-watcher races during concurrent library scans, live-stream refcounting on client disconnect, and session cleanup under abrupt WebSocket drops remain open areas for future discovery.
