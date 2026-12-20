# `FAULT-03` — Concurrent User Creation Commits Duplicate `Users.InternalId`, Causing Permanent Cross-User `UserDataManager` Cache Poisoning

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-03`
- **Linked property**: [`PROP-17`](../properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md) (`rev 2`)
- **Severity / User Impact**: **Critical** — Permanent SQLite data corruption (`Users.InternalId` collision) leading directly to live **cross-user privacy and watch-history leakage** (`IsFavorite`, `Played`, `PlaybackPositionTicks`, `PlayedPercentage`) across restarts until manual database surgery.
- **Expected behaviour**: Concurrent `POST /Users/New` requests creating distinct users must never commit duplicate `Users.InternalId` values, and writing `UserData` for user A must never leak into user B's `GET /Users/{userB}/Items` response.
- **Basis**: Fundamental multi-user isolation invariant. `UserManager.CreateUserInternalAsync` computes `max(InternalId) + 1` with no lock or serializable transaction, `UserConfiguration` has no unique index on `InternalId`, and `UserDataManager.GetCacheKey` keys its shared LRU cache solely by `internalUserId + "-" + itemId`.
- **Competing interpretation**: None. Transient contention errors on concurrent user creation are acceptable, but committing identical `InternalId` rows and leaking User A's favorites/resume position to User B is unambiguously a defect.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Independent reproductions achieved under TWO completely different execution environments**:
  1. **NixOS KVM Cgroup v2 CPU/Memory Torture** (boot `1365844d-29e7-4356-8b6d-cba165222211`, kernel `6.18.68`): `--cpus=0.12 --memory=260m --memory-swap=260m`, `memory.high=199,888,896` bytes (`nr_throttled: 446 / 448` periods, `82.9s` throttled, `memory.events high: 1,423`, `memory.peak: 229,728,256` B).
  2. **RewindVM Deterministic Single-vCPU Record & Schedule Forking** (`rewind 0.20.0`, `--cpu host --mem 8192 --clock exits --seed 125`): baseline recording `3d76a8413316b496` + deterministic forks `f048e86ebe5db390`, `ef048dd3f2660ff1`, `f19158cfeb749c06`, `122aca9b4b249f28` forked at `STEP_USER = 187109`.

## Minimal Reproduction

1. Boot fresh Jellyfin `12.4.0` with 1 admin user and 1+ indexed video episode `E1`.
2. Fire `k >= 4` concurrent `POST /Users/New` requests with distinct usernames (amplified cleanly either by throttling CPU via cgroup v2 `--cpus=0.12` or by RewindVM single-vCPU execution).
3. Query `sqlite3 /config/data/jellyfin.db "SELECT InternalId, COUNT(*), GROUP_CONCAT(Username) FROM Users GROUP BY InternalId HAVING COUNT(*) > 1;"`.
4. Pick two colliding users `U_a`, `U_b`. Have `U_a` write `POST /Users/{U_a}/Items/{E1}/UserData` with `{"IsFavorite": true, "Played": true, "PlaybackPositionTicks": 123456789}`.
5. Immediately call `GET /Users/{U_b}/Items?recursive=true&includeItemTypes=Episode` for `U_b` (who has never interacted with `E1`).

## Trigger Evidence, Observations & Independent Oracle

- **Independent oracle**: Direct read-only SQLite duplicate-`InternalId` query + API isolation check asserting `U_b` observes default unplayed `UserData` (`IsFavorite=false, Played=false, PlaybackPositionTicks=0`).
- **KVM Cgroup v2 Torture Observed Outcome**:
  - **11 of 12** created users collided in `jellyfin.db`:
    - `InternalId = 2`: **4 users** (`cgroup_u_2, cgroup_u_3, cgroup_u_1, cgroup_u_0`)
    - `InternalId = 3`: **3 users** (`cgroup_u_4, cgroup_u_6, cgroup_u_5`)
    - `InternalId = 4`: **4 users** (`cgroup_u_8, cgroup_u_9, cgroup_u_7, cgroup_u_11`)
  - **Live Cross-User Cache Poisoning Confirmed**: `cgroup_u_2` saved `IsFavorite=true, Played=true, PlaybackPositionTicks=123456789` on episode `73d0f626-d21b-9a02-4b5b-0188418dbdbc` (`HTTP 200`). `cgroup_u_3` immediately called `GET /Users/{cgroup_u_3}/Items` (`HTTP 200`) and received `cgroup_u_2`'s exact private watch data:
    ```json
    {
      "PlayedPercentage": 41.152263,
      "PlaybackPositionTicks": 123456789,
      "PlayCount": 0,
      "IsFavorite": true,
      "Played": true
    }
    ```
- **RewindVM Single-vCPU Deterministic Observed Outcome**:
  - Baseline recording `3d76a8413316b496` (4 concurrent `POST /Users/New` -> `[200, 200, 200, 200]`): **2 users collided** (`InternalId=5`: `rw_u_1, rw_u_2`). Identical deterministic replay verified across `200,222` steps and `17` keyframes.
  - Forking at step `187109` (`JF MARKER=CONCURRENT_USER_CREATE`) on schedules `1, 2, 3, 7` escalated collision to **4/4 users colliding on `InternalId=3`** (e.g., fork `f048e86ebe5db390`: `[[3, 4, "rw_u_3,rw_u_0,rw_u_2,rw_u_1"]]`).

## Trial Records

| Run ID / Recording ID | Condition | Seed / Settings | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `1365844d-29e7-4356-8b6d-cba165222211` | KVM cgroup v2 (`--cpus=0.12`, `memory.high=199M`) | `seed=125`, 12 concurrent `POST /Users/New` | Yes (`nr_throttled=446`, `high=1423`, 12 rows committed) | 11/12 users duplicate `InternalId`; `cgroup_u_3` observed `cgroup_u_2`'s `IsFavorite=true, Played=true, Pos=123456789` | **VIOLATION** | `campaign3_clock_net_cpu_mem_v2.json` (`exp_3c`) |
| `3d76a8413316b496` | RewindVM baseline (`--cpu host --clock exits`) | `seed=125`, 4 barrier threads | Yes (`[200,200,200,200]`) | `[[5, 2, "rw_u_1,rw_u_2"]]`; replay identical (`200222` steps) | **VIOLATION** | `campaign4_rewindvm.txt` |
| `f048e86ebe5db390` | RewindVM fork of `3d76a8413316b496` @ step `187109` | `--schedule 1` | Yes (`[200,200,200,200]`) | `[[3, 4, "rw_u_3,rw_u_0,rw_u_2,rw_u_1"]]` (4/4 collision); fork replay verified identical (`205,209` steps, `19` keyframes) | **VIOLATION** | `task-303` / `task-313` |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
