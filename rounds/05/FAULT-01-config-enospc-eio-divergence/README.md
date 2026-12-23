# Round 5 — `FAULT-01` (`PROP-30`) Regression Tests & Local Proposed Fix

- **Status**: **Local proposed fix** *(verified against the vendored Jellyfin `12.4.0` baseline at commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`; distinct from an upstream merged fix)*.
- **Consolidated Round 4 Finding**: [`FAULT-01`](../../04/faults/FAULT-01-config-enospc-eio-divergence/README.md)
- **Original Round 2 / Round 3 Reports**: [`FAULT-01`](../../../faults/FAULT-01-config-enospc-eio-truncation-and-reset.md), [`CTRL-F01` refinement](../../03/rejected-hypotheses.md#9-ctrl-f01-refining-round-2-fault-01--vector-b-dm-flakey-error_writes-erofs-confound--confound-confirmed--reclassified)
- **Linked Property**: [`PROP-30` (`rev 2`)](../../../properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md) — *Crash-Safe & Atomic Configuration Persistence (`system.xml` & Named Configs) Under `ENOSPC`/`EIO`/`SIGKILL`*
- **Human Review Verdict**: [Round 4 Developer Review](../../04/faults/FAULT-01-config-enospc-eio-divergence/review.md) — **Accepted** by both developers independently:
  - **Developer 1**: Reproduced (`Yes — independently`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`High`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).
  - **Developer 2**: Reproduced (`Yes — independently`), Justified (`Yes`), Genuine defect (`Yes`), Severity (`High`), Worth fixing (`Yes — priority`), Permanent regression test (`Yes`).

---

## 1. Root Cause & Summary of Local Proposed Fix

### Root Cause
1. **In-place truncation and un-flushed write in `MyXmlSerializer.SerializeToFile`**:
   [`jellyfin/Emby.Server.Implementations/Serialization/MyXmlSerializer.cs`](../../../jellyfin/Emby.Server.Implementations/Serialization/MyXmlSerializer.cs#L70-L76) opened the target configuration file directly with `FileMode.Create`, truncating `system.xml` (or named XML configs) in place without a sibling temporary file, without `Flush(flushToDisk: true)` (`fsync`), and without atomic rename. Under `ENOSPC`, serialization failed mid-tag leaving invalid XML on disk (triggering a default-settings reset on restart); under isolated `dm-flakey error_writes`, buffered writes without `fsync` returned `HTTP 204` despite losing the update on reboot.
2. **Pre-persistence in-memory mutation in `BaseConfigurationManager` and `ConfigurationController`**:
   - [`BaseConfigurationManager.ReplaceConfiguration`](../../../jellyfin/Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs#L189-L197) assigned `CommonConfiguration = newConfiguration` **before** calling `SaveConfiguration()`.
   - [`BaseConfigurationManager.SaveConfiguration(string, object)`](../../../jellyfin/Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs#L317-L348) updated `_configurations` **before** calling `XmlSerializer.SerializeToFile(...)`.
   - [`ConfigurationController.UpdateBrandingConfiguration`](../../../jellyfin/Jellyfin.Api/Controllers/ConfigurationController.cs#L131-L144) *(surfaced by Round 5 Boundary 1)* mutated the live cached `BrandingOptions` singleton in place before calling `SaveConfiguration("branding", currentBranding)`.

### Local Proposed Fix
Three minimal, targeted changes were applied in `jellyfin/`:
1. **[`jellyfin/Emby.Server.Implementations/Serialization/MyXmlSerializer.cs`](../../../jellyfin/Emby.Server.Implementations/Serialization/MyXmlSerializer.cs#L70-L107)** (`SerializeToFile`):
   Serializes to a unique sibling temporary file in the target directory (`FileMode.CreateNew`), calls `stream.Flush(flushToDisk: true)` (`fsync`), atomically replaces the target via `File.Move(tempFile, file, overwrite: true)`, and performs best-effort cleanup of the temporary file on any exception before rethrowing.
2. **[`jellyfin/Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs`](../../../jellyfin/Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs#L159-L361)** (`SaveConfiguration`, `ReplaceConfiguration`, `SaveConfiguration(string, object)`):
   Persists `newConfiguration` via `XmlSerializer.SerializeToFile(...)` inside `_configurationSyncLock` **before** assigning `CommonConfiguration` or updating `_configurations`, so a failed disk write never mutates live in-memory configuration or fires `ConfigurationUpdated`.
3. **[`jellyfin/Jellyfin.Api/Controllers/ConfigurationController.cs`](../../../jellyfin/Jellyfin.Api/Controllers/ConfigurationController.cs#L131-L147)** (`UpdateBrandingConfiguration`):
   Constructs a fresh `BrandingOptions` instance (preserving `SplashscreenLocation`) and passes it to `SaveConfiguration("branding", updatedBranding)` instead of mutating the live cached `BrandingOptions` reference in place.

---

## 2. Permanent Regression Tests Added

- **[`jellyfin/tests/Jellyfin.Server.Implementations.Tests/Configuration/ConfigurationPersistenceTests.cs`](../../../jellyfin/tests/Jellyfin.Server.Implementations.Tests/Configuration/ConfigurationPersistenceTests.cs)**:
  - `ReplaceConfiguration_WhenSerializeToFileThrowsIOException_PreservesPreviousCommonConfiguration` — verifies `IOException` propagates, live `Configuration` remains unchanged at `"Sentinel-Baseline"`, and `ConfigurationUpdated` does not fire.
  - `SaveNamedConfiguration_WhenSerializeToFileThrowsIOException_PreservesPreviousConfiguration` — verifies named configuration writes leave the previously committed value intact when `SerializeToFile` throws `IOException`.
  - `MyXmlSerializer_SerializeToFile_WhenSerializationFailsMidWrite_PreservesExistingFileIntact` — injects a mid-stream `IOException` during XML serialization and asserts the pre-existing `system.xml` remains valid XML matching `"Sentinel-Baseline"` with zero leftover `*.tmp` files.
  - `MyXmlSerializer_SerializeToFile_WhenSuccessful_OverwritesAtomicallyWithoutTempArtifacts` — verifies normal overwrite succeeds cleanly with zero leftover `*.tmp` files.
  - `UpdateBrandingConfiguration_WhenSaveThrowsIOException_DoesNotMutateLiveBrandingOptions` — verifies `POST /System/Configuration/Branding` does not mutate the live cached `BrandingOptions` instance when persistence fails.

### Exact `dotnet test` Commands
```bash
# Red (unpatched) targeted regression tests:
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj \
  -c Release --no-restore -p:UseArtifactsOutput=true -p:ArtifactsPath=/tmp/jf-artifacts \
  --filter "FullyQualifiedName~ConfigurationPersistenceTests" \
  --logger "console;verbosity=detailed"

# Green (patched) full test project:
dotnet test jellyfin/tests/Jellyfin.Server.Implementations.Tests/Jellyfin.Server.Implementations.Tests.csproj \
  -c Release --no-restore -p:UseArtifactsOutput=true -p:ArtifactsPath=/tmp/jf-artifacts \
  --logger "console;verbosity=normal"
```

---

## 3. Before vs. After Verification Results

### A. `dotnet test` Regression Suite

| Suite / Test | Before Fix (Red) | After Fix (Green) | Raw Evidence |
|---|---|---|---|
| `ReplaceConfiguration_WhenSerializeToFileThrowsIOException_PreservesPreviousCommonConfiguration` | **FAIL** (`Expected: "Sentinel-Baseline"`, `Actual: "AgonyBox-ENOSPC-UNCOMMITTED"`) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `SaveNamedConfiguration_WhenSerializeToFileThrowsIOException_PreservesPreviousConfiguration` | **FAIL** (`Expected: "Named-Baseline"`, `Actual: "Named-ENOSPC-UNCOMMITTED"`) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `MyXmlSerializer_SerializeToFile_WhenSerializationFailsMidWrite_PreservesExistingFileIntact` | **FAIL** (`There is an error in XML document (2, 2)` — existing file overwritten/corrupted in place) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `MyXmlSerializer_SerializeToFile_WhenSuccessful_OverwritesAtomicallyWithoutTempArtifacts` | **PASS** (positive control) | **PASS** | [Red](evidence/dotnet-test-red.txt) · [Green](evidence/dotnet-test-green.txt) |
| `UpdateBrandingConfiguration_WhenSaveThrowsIOException_DoesNotMutateLiveBrandingOptions` | *(Added after Boundary 1 surfaced in-place mutation in live E2E)* | **PASS** | [Green](evidence/dotnet-test-green.txt) |
| Full `Jellyfin.Server.Implementations.Tests` project | — | **PASS** (`1083` passed, `0` failed, `12` pre-existing skipped) | [dotnet-test-green.txt](evidence/dotnet-test-green.txt) |

### B. End-to-End Verification (Round 4 Reproduction + Control + Fresh Boundary Cases)

A disposable local Docker image (`jellyfin-sq-patched:FAULT-01`) was built by overlaying the Release-published `Jellyfin.Server` assemblies onto the pinned Jellyfin `12.4.0` container base (`jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`) and exercised via [`verify.py`](verify.py) (all temporary build directories, containers, and the disposable image were cleaned up afterwards).

*Harness note (preserving `rounds/04/` byte-for-byte)*: During Round 5 verification we observed that `docker cp <container>:/config/config/. <host_dir>` in Round 4's `reproduce` skips files stored inside a container `--mount type=tmpfs`. To faithfully verify that the surviving `6,922 B` `Sentinel-Baseline` `system.xml` survives restart without modifying `rounds/04/`, [`verify.py`](verify.py) runs the exact same Round 4 Vector A setup and extracts the live tmpfs `/config/config` contents via `docker exec tar` before stopping the container and booting the reboot container.

| Scenario | Before Fix (Round 4 Baseline) | After Fix (Round 5 Patched Image) | Verdict |
|---|---|---|---|
| **Control** (Unconstrained `/config/config`, 40-repo ~14 KiB payload) | `POST=204`, live & post-restart `'Control-LargePayload-Saved'`, valid XML (`14,153 B`) | `POST=204`, live & post-restart `'Control-LargePayload-Saved'`, valid XML (`14,153 B`) | **PASS** |
| **Vector A (`ENOSPC`, `1 MiB` tmpfs, `4 KiB` free + restart)** | `POST=500`, live GET `'AgonyBox-ENOSPC-UNCOMMITTED'`, disk `valid_xml=False` (`12,288 B` truncated mid-tag), post-restart `ServerName=''` (`6,442 B` reset) | `POST=500`, live GET **`'Sentinel-Baseline'`**, disk **`valid_xml=True` (`6,922 B`)**, `tmp_leftovers=[]`, post-restart GET & Public **`'Sentinel-Baseline'`** (`6,922 B` valid XML) | **FIXED** |
| **Fresh Boundary 1** (`POST /System/Configuration/branding` under `4 KiB` free `ENOSPC` + recovery) | *(Surfaced live in-place `BrandingOptions` mutation before `ConfigurationController.cs` fix)* | `POST=500`, live **`'Branding-Baseline'`**, `branding.xml` valid on disk (`'Branding-Baseline'`), `tmp_leftovers=[]`, recovery `POST=204` (`'Branding-Recovered'`) | **PASS** |
| **Fresh Boundary 2** (Strict `0 KiB` free `ENOSPC` on `POST /System/Configuration` + recovery) | *(Temp-file creation failure path)* | `POST=500`, live **`'Sentinel-ZeroFree'`**, `system.xml` valid on disk (`6,922 B`), `tmp_leftovers=[]`, recovery `POST=204` (`'ZeroBytes-Recovered'`) | **PASS** |

Raw E2E verification artifacts:
- [evidence/e2e-verify-stdout.txt](evidence/e2e-verify-stdout.txt)
- [evidence/e2e-verify-summary.json](evidence/e2e-verify-summary.json)

---

## 4. Remaining Limitations & Edge Cases

- **Vector B (`dm-flakey error_writes` in offline NixOS KVM)**: `MyXmlSerializer.SerializeToFile` now calls `stream.Flush(flushToDisk: true)` (`fsync`) before `File.Move`, which synchronously surfaces block-layer write errors (`EIO`) before returning `HTTP 204` or mutating live memory. Live KVM `dm-flakey` replay on `$SCALEWAY_IP` was not re-executed in this local Docker verification pass; directory-entry `fsync` on the parent directory after `File.Move` is also not performed (standard .NET `File.Move` does not expose `fsync(dirfd)` without P/Invoke).
- **Direct mutation callers of `CommonConfiguration`**: Callers that mutate properties directly on the existing `Configuration` reference and then call `SaveConfiguration()` (rather than `ReplaceConfiguration(newConfig)`) still mutate the object before disk persistence, though `MyXmlSerializer.SerializeToFile` now guarantees the on-disk XML file is never truncated in place.
