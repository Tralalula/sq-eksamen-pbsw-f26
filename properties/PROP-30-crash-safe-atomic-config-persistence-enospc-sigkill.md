[← Property Catalogue Index](../property-catalog.md) · [← PROP-29](PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md) · [PROP-31 →](PROP-31-hls-partial-file-deletion-retry-transcode-cleanup.md)

# `PROP-30` — Crash-Safe & Atomic Configuration Persistence (`system.xml` & Named Configs) Under ENOSPC/SIGKILL

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `4/6` (Impact `2`, Strength `1`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$fault-injection`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-06-P01 (Google Gemini research subagent #2)](../discovery/submissions/researcher-06.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-30
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Storage fault tolerance (ENOSPC / EIO / SIGKILL) & memory-vs-disk configuration consistency
provenance:
  independent_origins:
    - RESEARCHER-06-P01 (Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 incorporated critic-openai-b's key finding separating `system.xml` from named configs:
    `ConfigurationHelper.GetXmlConfiguration` silently REWRITES corrupted `system.xml` with factory
    defaults (`IsStartupWizardCompleted=false`), whereas `BaseConfigurationManager.LoadConfiguration`
    only logs and returns default in-memory for named configs without overwriting disk. Both share
    in-place `FileMode.Create` truncation and premature in-memory mutation before `SerializeToFile`.
source_evidence:
  - Emby.Server.Implementations/Serialization/MyXmlSerializer.cs :: SerializeToFile (L71-77) — opens target directly with `FileMode.Create` (truncating existing XML in place before writing)
  - Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs :: ReplaceConfiguration (L195-213), SaveConfiguration(string, object) (L336-365) — mutates `CommonConfiguration` / `_configurations` in memory BEFORE calling `SerializeToFile`; `LoadConfiguration` (L304-320) catches parse errors and returns transient defaults without rewriting
  - Emby.Server.Implementations/AppBase/ConfigurationHelper.cs :: GetXmlConfiguration (L20-59) — catches deserialization exceptions, creates factory-default `ServerConfiguration` (`IsStartupWizardCompleted=false`), and OVERWRITES `system.xml`
  - Jellyfin.Api/Controllers/ConfigurationController.cs :: UpdateConfiguration, UpdateNamedConfiguration
expectation: >
  Given an initialized Jellyfin server (`IsStartupWizardCompleted=true`) with committed config
  `C_prev` persisted in `system.xml` (Partition A) or a named config like `encoding.xml` (Partition B),
  when an admin posts valid `C_next` and either (a) `write()` fails with ENOSPC/EIO or (b) SIGKILL
  hits mid-write:
  (1) After an I/O write error (HTTP 5xx), live `GET /System/Configuration*` MUST still return
      `C_prev` (never uncommitted `C_next` diverged from disk), and the on-disk XML MUST remain
      well-formed `C_prev`.
  (2) After SIGKILL + clean restart, `system.xml` MUST deserialize cleanly to either `C_prev` or
      `C_next` (all-or-nothing), NEVER truncated XML and NEVER silently overwritten with factory
      defaults (`IsStartupWizardCompleted=false`).
basis: inferred
alternative: >
  Operators are expected to maintain free disk space (assisted by startup checks in `StorageHelper`),
  so crash-atomic rename on XML configs is not formally specified; however, mutating in-memory
  configuration BEFORE disk write succeeds causes silent live-vs-disk divergence even on ordinary
  handled 500 I/O errors.
priority_and_reason: >
  High durability impact (4/6 due to loopback/ENOSPC/SIGKILL fault-injection harness required).
  Truncating `system.xml` under ENOSPC destroys server settings and resets `IsStartupWizardCompleted`.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [fault-injection, nixos-chaos-lab]
preconditions: >
  Initialized Jellyfin server inside disposable NixOS guest with ConfigurationDirectoryPath mounted
  on a small constrained loopback ext4 filesystem (non-default ServerName, IsStartupWizardCompleted=true).
generator: >
  Separate campaigns for Partition A (`POST /System/Configuration` -> `system.xml`) and Partition B
  (`POST /System/Configuration/encoding` -> `encoding.xml`):
  (i) loopback sized to leave ~50% of serialized XML free (partial-write ENOSPC);
  (ii) SIGKILL injected between `open(O_TRUNC)` and `close()`;
  (iii) matched clean control with ample space.
input_partitions:
  - "Partition A: system.xml partial-write ENOSPC (~50% free space)"
  - "Partition A: system.xml SIGKILL mid-write + restart"
  - "Partition B: named config (encoding.xml) partial-write ENOSPC (verify live GET vs disk)"
  - "Matched clean control: ample space -> C_next persists before and after restart"
trigger_evidence: >
  ENOSPC: HTTP 5xx response AND fault counter/strace confirming failed `write()` on target XML.
  SIGKILL: strace/fault window proving `open(O_TRUNC)` ran before SIGKILL terminated PID.
oracle: >
  Independent XML parser inspecting raw file on disk + HTTP `GET /System/Configuration*`:
  - After HTTP 5xx: live GET == `C_prev` AND disk XML parses cleanly to `C_prev`.
  - After SIGKILL + restart: server boots cleanly AND disk/GET == `C_prev` OR `C_next` (never
    corrupt XML, never default `IsStartupWizardCompleted=false`).
smallest_plausible_counterexample: >
  (Hypothetical) Config mount has 512 bytes free; admin updates `ServerName="Prod-2"` (4 KB XML).
  `SerializeToFile` truncates `system.xml` to 0, writes 512 bytes, throws ENOSPC -> HTTP 500, yet
  `GET /System/Configuration` returns `"Prod-2"` (in-memory mutation already occurred), and on
  restart `GetXmlConfiguration` overwrites truncated `system.xml` with factory defaults
  (`IsStartupWizardCompleted=false`).
positive_control: >
  Current `FileMode.Create` + pre-write memory mutation under 512-byte free-space loopback must fail
  both live GET consistency and post-restart XML integrity.
negative_control: >
  Write-temp-fsync-rename + post-rename memory swap under identical ENOSPC/SIGKILL preserves `C_prev`
  (or full `C_next`); oracle accepts.
intervention: >
  Loopback filesystem ENOSPC sizing / FUSE write fault / SIGKILL injection inside NixOS guest,
  paired with matched unconstrained clean run.
disconfirming_test: >
  Run identical update on unconstrained mount + restart to rule out serialization bugs.
exclusion_criteria: >
  Exclude trials where SIGKILL lands outside `[open, close]` (classify as missed trigger, not pass).
reproduction: >
  Disposable NixOS guest (`$nixos-chaos-lab` + `$fault-injection`) with dedicated small ext4 loopback
  mounted on `/config`.
results: []
review: pending
```
