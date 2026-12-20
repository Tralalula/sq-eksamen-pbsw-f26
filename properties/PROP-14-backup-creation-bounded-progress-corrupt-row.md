[← Property Catalogue Index](../property-catalog.md) · [← PROP-13](PROP-13-branding-update-preserves-splashscreen-location.md) · [PROP-15 →](PROP-15-backup-restore-atomicity-faults.md)

# `PROP-14` — Backup Creation Bounded-Progress Resilience Against Localized Corrupt Database Rows

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$fault-injection`
- **Independent origin(s)**: [RESEARCHER-05-P05 (OpenAI gpt-5.4-2026-03-05)](../discovery/submissions/researcher-05.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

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
