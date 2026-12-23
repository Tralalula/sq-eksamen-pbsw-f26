# `FAULT-01` — Configuration Truncation, Live Memory/Disk Divergence & Settings Reset Under `ENOSPC` and Silent `HTTP 204` Write Loss Under `dm-flakey` `EIO`

- **Consolidated Package ID**: `FAULT-01`
- **Original Reports**: Round 2 [`FAULT-01`](../../../../faults/FAULT-01-config-enospc-eio-truncation-and-reset.md), narrowed and refined by Round 3 disconfirming control [`CTRL-F01`](../../../03/rejected-hypotheses.md#9-ctrl-f01-refining-round-2-fault-01--vector-b-dm-flakey-error_writes-erofs-confound--confound-confirmed--reclassified)
- **Linked Property**: [`PROP-30`](../../../../properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md) (`rev 2`)
- **Category**: Data integrity / Configuration persistence & reliability
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** — Vector A (`ENOSPC`) + passing large-payload control verified locally in disposable Docker; Vector B (isolated `dm-flakey error_writes` without prior `EROFS` confound) independently verified in a fresh offline NixOS KVM guest (`boot b7ab7136-5457-4dca-9918-8de65e371c81`).

---

## 1. What Is Wrong (Plain Language)

When an administrator saves server settings (`POST /System/Configuration`), Jellyfin overwrites the live in-memory `CommonConfiguration` object **before** writing `/config/config/system.xml`, and serializes `system.xml` in place using `FileMode.Create` (no temp-file + `fsync` + atomic rename).

This causes two distinct verified failure modes depending on the storage fault:
1. **Vector A — Disk full (`ENOSPC`) during `POST /System/Configuration`**:
   - `POST /System/Configuration` returns `HTTP 500`, **yet** immediate `GET /System/Configuration` serves the **uncommitted** `ServerName` and settings because in-memory `CommonConfiguration` was already replaced before `SerializeToFile` threw.
   - `FileMode.Create` truncates `/config/config/system.xml` in place mid-tag (invalid XML on disk, e.g., `12,288 B` ending mid-tag `<Name>Re`).
   - Once disk space is freed and the server restarts, `ConfigurationHelper.GetXmlConfiguration` catches the XML parse error and silently overwrites `system.xml` with default settings (`ServerName=""`, custom repositories/settings wiped), while `ApplicationHost.EnsureStartupWizardIntegrity` restores `IsStartupWizardCompleted=true` (so the server boots `"Healthy"` with wiped settings rather than reopening the setup wizard).
2. **Vector B — Isolated block-layer write error (`dm-flakey error_writes`, Round 3 `CTRL-F01` refinement)**:
   - Without a prior `POST /Users/New` forcing `ext4` into `emergency_ro` (`EROFS`), `ext4` stays `rw`, `MyXmlSerializer.SerializeToFile` performs a buffered write with **no `fsync`**, and `POST /System/Configuration` returns **`HTTP 204 No Content`**!
   - Live memory serves the updated settings (`ServerName`, `LibraryScanFanoutConcurrency=7`), yet after remount and reboot `system.xml` silently reverts to the prior baseline (`ServerName="Sentinel-DirectEIO-Baseline"`, `Fanout=3`).

*(Round 3 correction)*: Round 2's Vector B (`HTTP 500` under `dm-flakey`) was confounded by an earlier `POST /Users/New` flipping `ext4` to `emergency_ro` (`EROFS`). Round 3 (`CTRL-F01`) and Round 4 cleanly separate Vector A (`ENOSPC` → `500` + truncation + settings reset) from isolated Vector B (`error_writes` → buffered `204` silent write loss). Also, this is loss of `system.xml` configuration rather than a full database factory reset.

---

## 2. Why a User or Developer Might Care

Administrators changing configuration when `/config` is near capacity (or on flaky storage/NFS/SD cards) receive either an explicit `HTTP 500` that nonetheless corrupts live API state and wipes all `system.xml` settings on the next restart, or a misleading `HTTP 204` whose update silently vanishes on reboot. Mutating `CommonConfiguration` only after a successful temp-file + `fsync` + atomic rename would prevent both live divergence and in-place XML truncation.

---

## 3. Proposed Property & Justification

- **Property (`PROP-30`, rev 2)**: *Crash-Safe & Atomic Configuration Persistence (`system.xml` & Named Configs) Under `ENOSPC`/`EIO`/`SIGKILL`*
- **Rule**: When `POST /System/Configuration` fails on disk write (`ENOSPC`/`EIO`), live `GET /System/Configuration` must continue returning the previously committed configuration `C_prev`, and `/config/config/system.xml` on disk must remain valid well-formed XML matching `C_prev` across restarts.
- **Justification**: Configuration updates should be all-or-nothing; a failed `HTTP 500` save must never mutate live state or destroy previously committed configuration on disk.

---

## 4. Expected vs. Observed Behaviour

| Arm | Expected Behaviour | Observed Behaviour (Jellyfin `12.4.0`, Verified Fresh) |
|---|---|---|
| **Control — Unconstrained `/config/config` (identical 40-repo payload)** | `POST` returns `204`, `system.xml` is valid XML (`14,153 B`), and `"Control-LargePayload-Saved"` persists across cold restart. | **PASS**: `POST=204`, live `ServerName='Control-LargePayload-Saved'`, post-restart `ServerName='Control-LargePayload-Saved'`, `xml_valid=True` (`14,153 B`). |
| **Vector A — `ENOSPC` (`1 MiB` tmpfs, `4 KiB` free)** | `POST` returns `5xx`; live `GET` still returns `'Sentinel-Baseline'`; `system.xml` stays valid XML and survives restart. | **VIOLATION**: `POST=500`; live `GET` returned uncommitted **`'AgonyBox-ENOSPC-UNCOMMITTED'`**; disk `system.xml` truncated mid-tag (`12,288 B`, `valid_xml=False`, `no element found: line 341, column 14`, tail `'<Name>Re'`); post-restart `ServerName` reset to **`''`** (`6,442 B` rewritten, `IsStartupWizardCompleted=True`). |
| **Vector B — Isolated `dm-flakey error_writes` (KVM `boot b7ab7136`, no prior `EROFS`)** | Either fail with `5xx` without mutating live state, or persist durably before acknowledging `204`. | **VIOLATION (Silent 204 Loss)**: `ext4` stayed `rw`; `POST` returned **`HTTP 204`**; live memory returned `'Sentinel-DirectEIO-AttemptedUpdate'` / `Fanout=7`; after linear remount + reboot, `system.xml` silently reverted to `'Sentinel-DirectEIO-Baseline'` / `Fanout=3` (`6,931 B`). |

---

## 5. Minimal Reproduction Steps

**Local Docker (Control + Vector A `ENOSPC`, zero sudo):**
```bash
./rounds/04/faults/FAULT-01-config-enospc-eio-divergence/reproduce
```

**Including Vector B (isolated `dm-flakey error_writes` in offline NixOS KVM guest on `$SCALEWAY_IP`):**
```bash
export SCALEWAY_IP=<verified-lab-host>
./rounds/04/faults/FAULT-01-config-enospc-eio-divergence/reproduce --with-kvm-eio
```
*(Or `--kvm-eio-only` to run only Vector B in KVM.)*

What the default local command does automatically:
1. Runs Control on an unconstrained container submitting a 40-repository `ServerConfiguration` (~14 KiB XML) and verifies persistence across restart.
2. Boots a fresh container with `--mount type=tmpfs,dst=/config/config,tmpfs-size=1048576`, commits baseline `ServerName="Sentinel-Baseline"`, fills `/config/config/.enospc_filler` leaving `4 KiB` free, posts the ~14 KiB payload (`ServerName="AgonyBox-ENOSPC-UNCOMMITTED"`), checks live `GET` and raw `system.xml`, preserves the exact truncated `/config/config/` onto a spacious host directory, boots a fresh container on the same `/config` (emulating operator freeing disk space + restarting), displays Expected vs Actual, and cleans up all containers and temp files.

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771` (config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`)
- **Local Prerequisites (Vector A + Control)**: `docker`, `python3` (stdlib only).
- **Optional KVM Prerequisites (Vector B)**: Verified Scaleway NixOS chaos lab host in `$SCALEWAY_IP` (`kernel 6.18.68`, `dmsetup`, `losetup`, `mkfs.ext4`, offline guest `links <= {"docker0", "lo"}`).

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs`:
  - `ReplaceConfiguration` **L189–197**: Assigns `CommonConfiguration = newConfiguration` (**L195**) **before** calling `SaveConfiguration()` (**L196**).
  - `SaveConfiguration()` **L159–172**: Calls `XmlSerializer.SerializeToFile` (**L168**).
  - `SaveConfiguration(string, object)` **L317–348**: Similarly updates `_configurations` (**L337**) before `SerializeToFile` (**L344**).
- `Emby.Server.Implementations/Serialization/MyXmlSerializer.cs`:
  - `SerializeToFile` **L70–76**: Opens `new FileStream(file, FileMode.Create, FileAccess.Write)` (**L72**), truncating in place with no temporary file, no `Flush(flushToDisk: true)` (`fsync`), and no atomic rename.
- `Emby.Server.Implementations/AppBase/ConfigurationHelper.cs`:
  - `GetXmlConfiguration` **L20–60**: Catches XML deserialization failure (**L27–37**), instantiates default config, and overwrites `system.xml` in place (**L45–57**).
- `Emby.Server.Implementations/ApplicationHost.cs`:
  - `EnsureStartupWizardIntegrity` **L436–452** (called from `RunStartupTasksAsync` **L416**): Re-enables `IsStartupWizardCompleted = true` when a passworded admin still exists in SQLite.
- `Jellyfin.Api/Controllers/ConfigurationController.cs`: `UpdateConfiguration` **L62–69**.

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: `HTTP 500`, uncommitted live `GET`, `12,288 B` truncated invalid XML on disk, post-restart `ServerName=""` reset with `IsStartupWizardCompleted=True` (Vector A), and buffered `HTTP 204` silent write loss across remount+reboot under isolated `dm-flakey error_writes` (Vector B) are all directly observed.
- **Inferred root cause**: Pre-save in-memory replacement (`BaseConfigurationManager.cs:195`), in-place `FileMode.Create` without `fsync`/rename (`MyXmlSerializer.cs:72`), and `ConfigurationHelper.GetXmlConfiguration` fallback overwrite directly explain every observed symptom.
- **Alternative interpretation**: Operators are expected to maintain free disk space (`StorageHelper`), so strict crash-atomic `temp + fsync + rename` durability may be considered optional by some developers. Even under that interpretation, mutating live `CommonConfiguration` *before* `SerializeToFile` succeeds causes live API state to silently diverge from disk on an explicit `HTTP 500`, and truncating `system.xml` in place destroys valid prior settings.
- **Untested partition**: Named configs (`encoding.xml` via `POST /System/Configuration/encoding`, `BaseConfigurationManager.cs:298–348`) share the same pre-save mutation and `FileMode.Create` write pattern in source code but were not executed separately.

---

## 9. Links to Evidence & Original Reports

- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) — Fresh local Docker Control + Vector A (`ENOSPC`) JSON
  - [evidence/stdout.txt](evidence/stdout.txt) — Full local terminal transcript
  - [evidence/system_xml_truncated.txt](evidence/system_xml_truncated.txt) — Exact `12,288 B` truncated `system.xml` captured under `ENOSPC`
  - [evidence/kvm-direct-eio.json](evidence/kvm-direct-eio.json) & [evidence/stdout-kvm-eio.txt](evidence/stdout-kvm-eio.txt) — Fresh offline NixOS KVM (`boot b7ab7136-5457-4dca-9918-8de65e371c81`) isolated `dm-flakey error_writes` verification
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-30`](../../../../properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md)
  - Round 2 Report: [`FAULT-01`](../../../../faults/FAULT-01-config-enospc-eio-truncation-and-reset.md) (KVM boots `4e535329`, `e519530b`)
  - Round 3 Controls & Audits: [`CTRL-F01` in rejected-hypotheses.md](../../../03/rejected-hypotheses.md#9-ctrl-f01-refining-round-2-fault-01--vector-b-dm-flakey-error_writes-erofs-confound--confound-confirmed--reclassified) (KVM boot `d4107288`), [openai-sol-r2-audit.md](../../../03/reviews/openai-sol-r2-audit.md), [deepseek-pro-r2-audit.md](../../../03/reviews/deepseek-pro-r2-audit.md), [gemini-auditor-r2-audit.md](../../../03/reviews/gemini-auditor-r2-audit.md), [gemini-reviewer-r3-verdict.md](../../../03/reviews/gemini-reviewer-r3-verdict.md)
