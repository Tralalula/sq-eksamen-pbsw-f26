[← Property Catalogue Index](../property-catalog.md) · [← PROP-11](PROP-11-boxset-collection-ordered-set-persistence.md) · [PROP-13 →](PROP-13-branding-update-preserves-splashscreen-location.md)

# `PROP-12` — Backup Restore & Manifest Lookup Strict Path Confinement Under `BackupPath`

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-05-P01 (OpenAI gpt-5.4-2026-03-05)](../discovery/submissions/researcher-05.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

```yaml
id: PROP-12
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security / path confinement on administrative backup restore and manifest endpoints
provenance:
  independent_origins:
    - RESEARCHER-05-P01 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 added platform-parameterized path-separator handling and explicit capture of the exact
    path string passed to IBackupService.ScheduleRestoreAndRestartServer / GetBackupManifest per
    critic-deepseek, plus flagged nested-subdirectory backup support as an open product question.
source_evidence:
  - Jellyfin.Api/Controllers/BackupController.cs :: StartRestoreBackup (L57-71), GetBackup (L119-126), SanitizePath — applies Path.GetFileName(Path.GetFullPath(path)) and recombines with IApplicationPaths.BackupPath before File.Exists check
expectation: >
  For any caller-supplied path string P submitted to POST /Backup/Restore or GET /Backup/Manifest,
  BackupController MUST strictly confine filesystem access and any path forwarded to IBackupService
  to `Path.Combine(BackupPath, Path.GetFileName(Path.GetFullPath(P)))`. Traversal payloads (`../`),
  absolute paths outside BackupPath, and nonexistent basenames MUST return 404 NotFound and NEVER
  invoke ScheduleRestoreAndRestartServer or GetBackupManifest with a path outside BackupPath.
basis: documented
alternative: >
  If administrators expect nested subdirectories inside BackupPath (e.g., `BackupPath/2026/a.zip`)
  to be restorable by relative path, basename flattening intentionally rejects them (returns 404);
  nested subdirectory support is tracked separately in Open Product Questions.
priority_and_reason: >
  High (6/6). Restore extracts zip contents into live server config/data; failing to confine paths
  enables arbitrary zip restore from attacker-writable media/upload paths.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Temp BackupPath containing `valid.zip` and `subdir/nested.zip`, plus an outside file
  `/tmp/.../outside.zip`; BackupController wired to spy IBackupService recording exact arguments.
generator: >
  Generate path strings: `valid.zip`, `../outside.zip`, `/tmp/.../outside.zip`,
  `subdir/nested.zip`, `../backup/valid.zip`, empty/whitespace, trailing slash, null-byte/control chars.
input_partitions:
  - "Direct valid basename inside BackupPath (204 / 200, exact sanitized path passed to IBackupService)"
  - "Relative traversal and absolute path to existing outside.zip (404, 0 calls to IBackupService)"
  - "Traversal whose basename collides with existing BackupPath/valid.zip (must pass BackupPath/valid.zip, NEVER outside path)"
  - "Nested existing file subdir/nested.zip (404 under basename-flattening rule)"
trigger_evidence: >
  Both target files (`outside.zip` and `BackupPath/valid.zip`) exist on disk before request; HTTP
  status and exact IBackupService captured argument recorded.
oracle: >
  For every request:
  - Captured argument to IBackupService (if called) MUST start with `BackupPath + sep` and have
    `Path.GetDirectoryName(arg) == BackupPath`.
  - Requests referencing an outside file whose basename does NOT exist in BackupPath MUST return
    404 and record 0 IBackupService invocations.
smallest_plausible_counterexample: >
  (Hypothetical) POST /Backup/Restore {"Path": "../outside.zip"} bypasses basename stripping and
  calls ScheduleRestoreAndRestartServer("/tmp/.../outside.zip").
positive_control: >
  Mutant replacing SanitizePath with raw `Path.Combine(BackupPath, path)` must be caught on
  `/tmp/.../outside.zip` and `../outside.zip`.
negative_control: >
  POST /Backup/Restore {"Path": "valid.zip"} returns 204 and forwards `BackupPath/valid.zip`; oracle accepts.
disconfirming_test: >
  Fuzz 200 path strings against BackupController with existing outside sentinel archives and assert
  0 calls with paths outside BackupPath.
exclusion_criteria: >
  Exclude OS-specific invalid path characters rejected by model binding before entering controller.
reproduction: >
  Unit test on BackupController with temp BackupPath, outside sentinel zip, and spy IBackupService.
results: []
review: pending
```
