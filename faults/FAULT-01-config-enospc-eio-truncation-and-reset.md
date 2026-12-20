# `FAULT-01` — Configuration Truncation, Live Memory/Disk Divergence & Silent Factory Reset Under `ENOSPC` and Kernel `dm-flakey` `EIO`

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-01`
- **Linked property**: [`PROP-30`](../properties/PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md) (`rev 2`)
- **Severity / User Impact**: **Critical** — Silent live-vs-disk configuration divergence on handled `HTTP 500` errors, in-place XML truncation on disk, and silent factory-default wipe of `system.xml` upon restart.
- **Expected behaviour**: When `POST /System/Configuration` fails with `ENOSPC` or `EIO` (`HTTP 500`), live `GET /System/Configuration` must continue serving the previously committed configuration `C_prev`, and `/config/config/system.xml` on disk must remain valid well-formed XML matching `C_prev` across restarts (all-or-nothing persistence).
- **Basis**: Inferred durability contract; `ConfigurationHelper.GetXmlConfiguration` silently overwrites corrupt `system.xml` with defaults, while `MyXmlSerializer.SerializeToFile` opens `system.xml` with `FileMode.Create` (truncating in place) *after* `BaseConfigurationManager.ReplaceConfiguration` already mutated `CommonConfiguration` in memory.
- **Competing interpretation**: Operators are expected to maintain free disk space (`StorageHelper`), so crash-atomic temp+fsync+rename is not formally promised. Even under that view, mutating in-memory `CommonConfiguration` *before* `SerializeToFile` succeeds causes live API state to silently diverge from disk after an explicit `HTTP 500` failure under both `ENOSPC` and block `EIO`.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, loaded config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, `/nix/store/mgsyj3f29anfxc6d447py3y0svm8z6wi-sq-guest`, tmpfs root, `links: ["docker0", "lo"]`)
- **Reset procedure**: Fresh disposable KVM boot and fresh container per campaign.

## Minimal Reproduction

### Vector A — `ENOSPC` Partial-Write Truncation (Tmpfs on `/config/config`)
1. Mount a `1 MiB` tmpfs on the host directory bound to `/config/config` (`mount -t tmpfs -o size=1m tmpfs /trial/exp1a/config/config`) and boot Jellyfin `12.4.0`.
2. Complete first-run setup and commit `ServerName = "AgonyBox-Control"` (`POST /System/Configuration` -> `204`). Restart and verify persistence (`GET /System/Configuration` returns `"AgonyBox-Control"`, valid `6,920`-byte XML).
3. Fill `/config/config/.enospc_filler` leaving `4,096` bytes free (`1,019,904` bytes written).
4. Issue `POST /System/Configuration` with `ServerName = "AgonyBox-ENOSPC-UNCOMMITTED"` and 40 `PluginRepositories` entries (~14 KiB XML payload).
5. Observe `HTTP 500`, immediately call `GET /System/Configuration`, inspect `/config/config/system.xml`, then delete `.enospc_filler`, restart the container, and inspect `GET /System/Configuration` and `system.xml`.

### Vector B — Kernel `dm-flakey` `error_writes` (`EIO`) on Live `ext4` `/config`
1. Create a `2.6 GiB` sparse loop device wrapped in `dmsetup` (`linear`), format with `mkfs.ext4`, mount at `/config`, boot Jellyfin `12.4.0`, and commit `ServerName = "FlakeyDisk-Prev"`.
2. Swap live dm table (`dmsetup suspend --nolockfs` -> `load` -> `resume`) to `0 <sectors> flakey <loop> 0 0 60 1 error_writes`.
3. Issue `POST /Users/New` (driving `ext4` into `emergency_ro` on block write `EIO`) and `POST /System/Configuration` with `ServerName = "FlakeyDisk-EIO-Uncommitted"`.
4. Observe `HTTP 500` and immediately call `GET /System/Configuration`.

## Trigger Evidence, Observations & Independent Oracle

- **Independent oracle**: External Python `xml.etree.ElementTree` parser reading `/config/config/system.xml` directly from disk, paired with `GET /System/Configuration` and `GET /System/Info/Public`.
- **Vector A (`ENOSPC`) observed outcome**:
  - `POST /System/Configuration`: **`HTTP 500`** (`"Error processing request."`).
  - **Violation 1 (Live memory/disk divergence)**: Immediate `GET /System/Configuration` returned **`HTTP 200`** with `ServerName: "AgonyBox-ENOSPC-UNCOMMITTED"` (uncommitted value!).
  - **Violation 2 (In-place disk truncation)**: `/config/config/system.xml` on disk was `12,288` bytes, **`valid_xml: false`** (`"unclosed token: line 254, column 4"`, truncated mid-tag `"</Repos"`).
  - **Violation 3 (Silent factory reset on restart)**: After freeing space and restarting, Jellyfin booted `"Healthy"`, `ConfigurationHelper.GetXmlConfiguration` silently **overwrote `system.xml`** (`6,441` bytes), `GET /System/Configuration` returned `ServerName: ""`, and `GET /System/Info/Public` reverted to container hostname `"4725098afeef"` (all prior `ServerName` / custom settings destroyed).
- **Vector B (`dm-flakey` `error_writes` `EIO`) observed outcome**:
  - `ext4` flipped to `rw,relatime,emergency_ro` on real kernel write `EIO`.
  - `POST /System/Configuration` returned **`HTTP 500`**, yet immediate `GET /System/Configuration` returned `ServerName: "FlakeyDisk-EIO-Uncommitted"`.
- **Related `dm-flakey` `drop_writes` + `SIGKILL` observation (recorded separately)**: Under silent block `drop_writes`, Jellyfin acknowledged `POST /System/Configuration` (`204`) and 10 `POST /Users/New` (`200`) and served all 10 users live; after `sync` + `SIGKILL` + remount, all 10 users and the config change vanished while SQLite WAL stayed `PRAGMA integrity_check: ok`.

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `4e535329-6346-4a1a-937e-b9525cbc5dd4` | Clean control (unconstrained tmpfs) | `ServerName="AgonyBox-Control"` | Yes (`204` + restart) | `ServerName="AgonyBox-Control"`, valid XML (`6920 B`) | **Qualified Pass** | `campaign1_storage.json` (`exp_1a_1b_enospc_config.clean_control`) |
| `4e535329-6346-4a1a-937e-b9525cbc5dd4` | `ENOSPC` (`4096 B` free on `/config/config`) | ~14 KiB `ServerConfiguration` | Yes (`HTTP 500`, `12288 B` partial write) | Live `GET`=`"AgonyBox-ENOSPC-UNCOMMITTED"`; disk invalid XML `</Repos`; post-restart `ServerName=""` | **VIOLATION** | `campaign1_storage.json` (`exp_1a_1b_enospc_config.system_xml_enospc`) |
| `e519530b-8733-4ba0-8c51-534f7d16107c` | Kernel `dm-flakey` `error_writes` (`EIO`) on `ext4` | `ServerName="FlakeyDisk-EIO-Uncommitted"` | Yes (`ext4 emergency_ro`, `HTTP 500`) | Live `GET`=`"FlakeyDisk-EIO-Uncommitted"` despite `HTTP 500` | **VIOLATION** | `campaign1c_flakey_and_backup.json` (`exp_dm_flakey_arms.error_writes_arm`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
