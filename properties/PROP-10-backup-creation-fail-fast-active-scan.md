[← Property Catalogue Index](../property-catalog.md) · [← PROP-09](PROP-09-plugin-image-path-confinement-symlink-escape.md) · [PROP-11 →](PROP-11-boxset-collection-ordered-set-persistence.md)

# `PROP-10` — Backup Creation Fail-Fast Guard During Active Library Scans

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-05-P04 (OpenAI gpt-5.4-2026-03-05)](../discovery/submissions/researcher-05.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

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
