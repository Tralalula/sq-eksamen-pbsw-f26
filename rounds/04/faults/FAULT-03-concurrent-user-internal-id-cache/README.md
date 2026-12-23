# `FAULT-03` — Concurrent User Creation Commits Duplicate `Users.InternalId`, Causing Live Cross-User `UserDataManager` Batch-LRU Cache Poisoning

- **Consolidated Package ID**: `FAULT-03`
- **Original Reports**: Round 2 [`FAULT-03`](../../../../faults/FAULT-03-concurrent-user-creation-internal-id-cache-poisoning.md), narrowed and refined by Round 3 disconfirming control [`CTRL-F03`](../../../03/rejected-hypotheses.md#6-ctrl-f03-refining-round-2-fault-03--permanent-cross-user-watch-state-leak-across-restarts--disproved--narrowed)
- **Linked Property**: [`PROP-17`](../../../../properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md) (`rev 2`)
- **Category**: Data integrity / Concurrency (SQLite ordinal collision + shared batch cache poisoning)
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** — Sequential passing control (`0` collisions, clean isolation), concurrent CPU-throttled Docker race (`POST /Users/New` committing duplicate `Users.InternalId` in SQLite), live warm batch leak vs clean GUID-scoped single-item & SQLite rows, cold restart #1 (B-first clean), cold restart #2 (A-first then B re-contaminated), and real Chrome Web UI footage reproduced cleanly from fresh state.

---

## 1. What Is Wrong (Plain Language)

When creating a new user (`POST /Users/New`), `UserManager.CreateUserInternalAsync` computes `InternalId = MaxAsync(u => u.InternalId) + 1` with **no lock, no serializable transaction, and no unique index** on `Users.InternalId`. Under concurrent user creation (amplified cleanly by CPU throttling or single-vCPU scheduling), multiple distinct users commit the **exact same `Users.InternalId`** durably into `jellyfin.db`.

Because `UserDataManager` keys its shared in-memory `FastConcurrentLru` cache strictly by `internalUserId + "-" + itemId` (`UserDataManager.cs:362–365`), whenever User A writes or loads watch state (`Played`, `IsFavorite`, `PlaybackPositionTicks`) on an item, User B's subsequent batch reads (`GET /Users/{B}/Items`, used by Jellyfin Web library/home grids) **return User A's private watch data**.

*(Round 3 precision — `CTRL-F03`)*:
- The **duplicate `Users.InternalId` row collision** in SQLite is **durable across restarts**.
- The **cross-user watch-state leak** is **NOT** persisted into User B's SQLite `UserData` rows (which are GUID-scoped), and single-item reads (`GET /Users/{B}/Items/{id}`) stay clean. After a cold restart, if User B queries first, B sees clean defaults; as soon as User A warms the shared `(InternalId, ItemId)` batch-LRU key, User B is immediately re-contaminated.

---

## 2. Why a User or Developer Might Care

Batch user provisioning (e.g., family onboarding, SSO/LDAP sync scripts, or two admins creating accounts under load) can permanently corrupt `Users.InternalId` uniqueness in SQLite. From that point forward, colliding accounts bleed favorites, played badges, and resume progress across each other's library grids on every server boot whenever the first user warms the batch cache — until an operator manually repairs `Users.InternalId` in SQLite.

---

## 3. Proposed Property & Justification

- **Property (`PROP-17`, rev 2)**: *Concurrent User Creation `InternalId` Uniqueness & `UserDataManager` LRU Cache Isolation*
- **Rule**: (1) Concurrent `POST /Users/New` requests must never commit duplicate `Users.InternalId` values into `jellyfin.db`; (2) writing `UserData` (`Played`, `IsFavorite`, `PlaybackPositionTicks`) for user A must never appear in user B's `GET /Users/{B}/Items` response.
- **Justification**: Fundamental multi-user isolation invariant. Transient concurrency contention errors are acceptable, but committing duplicate `InternalId` rows and leaking another user's private watch state has no legitimate product rationale.

---

## 4. Expected vs. Observed Behaviour

| Arm / Oracle Check | Expected Behaviour | Observed Behaviour (Jellyfin `12.4.0`, Verified Fresh) |
|---|---|---|
| **Control — Sequential creation (4 users)** | 4 distinct `InternalId`s; User B sees clean unplayed defaults after User A writes. | **PASS**: `duplicate_groups=0`; `seq_u_1` batch read: `Played=False, IsFavorite=False, PlaybackPositionTicks=0`. |
| **Trigger — 12 concurrent `POST /Users/New` (`--cpus=0.12`)** | Distinct `Users.InternalId` per committed user (or retryable error on contention). | **VIOLATION**: Multiple distinct users committed identical `InternalId=2` in SQLite `Users` (confirmed via direct read-only SQLite query). |
| **Warm Batch Read (`GET /Users/{B}/Items`)** | User B sees `Played=False, IsFavorite=False, Ticks=0`. | **VIOLATION**: User B received User A's exact state (`Played=True, IsFavorite=True, PlaybackPositionTicks=123456789, PlayedPercentage=41.15%`). |
| **Single-Item Read & SQLite `UserData` (`CTRL-F03`)** | Verify whether leakage is persisted to B's DB rows or batch-LRU only. | **NARROWED**: SQLite `UserData` has ONLY User A's GUID row (0 rows for B); single-item `GET /Users/{B}/Items/{id}` stays clean (`Played=False, Ticks=0`). |
| **Cold Restart #1 (B-first) vs #2 (A-first → B) (`CTRL-F03`)** | Verify persistence vs re-contamination after cold server restart. | **NARROWED**: Cold restart #1 (B-first) returned clean defaults (`Played=False, Ticks=0`); cold restart #2 (A-first then B) **immediately re-contaminated B** (`Played=True, IsFavorite=True, Ticks=123456789`). |

---

## 5. Minimal Reproduction Steps

Run the single self-contained command from the repository root:

```bash
# Sequential control + 12-way concurrent race + SQLite + single-vs-batch + 2 cold restarts:
./rounds/04/faults/FAULT-03-concurrent-user-internal-id-cache/reproduce

# With live Chrome Web UI capture (User B before & after User A writes + detail contrast):
./rounds/04/faults/FAULT-03-concurrent-user-internal-id-cache/reproduce \
  --media-dir /tmp/fault03-media
```

*(Note: Round 2 also verified deterministic 4/4 `InternalId` collision via RewindVM `0.20.0` recording `3d76a8413316b496` @ step `187109` → fork `f048e86ebe5db390`.)*

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- **Prerequisites**: `docker` (with cgroup `--cpus=0.12 --memory=260m`), `python3` (stdlib only), `ffmpeg`, `sqlite3`; optional `--media-dir` also uses `Xvfb` and `google-chrome` / `chromium`.

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Jellyfin.Server.Implementations/Users/UserManager.cs`:
  - `CreateUserInternalAsync` **L317–335**: Computes `MaxAsync(u => u.InternalId)` (**L320–322**) outside any lock/serializable transaction and assigns `InternalId = max + 1` (**L329**).
  - `CreateUserAsync` **L338–368**: Saves user in independent context (**L360–363**).
- `src/Jellyfin.Database/Jellyfin.Database.Implementations/ModelConfiguration/UserConfiguration.cs`:
  - `Configure` **L13–57**: Defines unique indexes on `Username` (**L50–52**) and `NormalizedUsername` (**L54–56**), with **no unique index on `InternalId`**.
- `Emby.Server.Implementations/Library/UserDataManager.cs`:
  - `SaveUserData` **L96–98**: Writes `_cache.AddOrUpdate(GetCacheKey(user.InternalId, item.Id), ...)`.
  - `GetUserDataBatch` **L197–260**: Reads (**L204–208**) and populates (**L255–256**) `_cache` by `user.InternalId`.
  - `GetCacheKey` **L362–365**: `internalUserId + "-" + itemId`.
  - `GetUserData` **L368–376**: GUID-scoped (`user.Id`), bypassing `_cache` (explaining clean single-item contrast).
- `Jellyfin.Server.Implementations/Extensions/ServiceCollectionExtensions.cs`: **L99–101** (defaults `LockingBehavior = NoLock`).

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: Duplicate `Users.InternalId` rows in SQLite, warm batch-endpoint watch-state leakage, clean GUID-scoped SQLite `UserData` and single-item reads, clean cold-restart B-first batch reads, and immediate re-contamination after cold-restart A-first reads are all directly observed.
- **No competing rationale**: Committing duplicate `InternalId`s and serving another user's private favorites/watched state is unambiguously a defect.
- **Timing sensitivity**: Concurrent `POST /Users/New` requires overlapping execution; under Docker `--cpus=0.12` with `concurrency=12`, collisions occurred cleanly on every verified run (8/12 to 12/12 users collided). On an unthrottled lightly loaded server, collisions require tighter concurrency.
- **Web UI cache timing note**: When User B has already visited the Movies grid while clean (`t = 0`), a 60-second response/query cache window can delay badge refresh on User B's repeated Movies grid requests even though fresh batch API queries immediately observe User A's leaked `UserData`. After the 60-second window expires (handled automatically in `reproduce --media-dir`), User B's Movies grid renders User A's leaked blue Played checkmark and 41% progress bar directly while `#/details` stays clean.

---

## 9. Visual Evidence & Links to Original Reports

- **Actual Jellyfin Web Video & Screenshots (`media/`)**:
  - Video: [media/fault03-cross-user-cache-leak.mp4](media/fault03-cross-user-cache-leak.mp4) (`1280×720`, logged in as colliding User B before and after User A writes watch state, plus clean single-item detail contrast)
  - Screenshots:
    1. [01-user-b-clean-before-a-writes.png](media/01-user-b-clean-before-a-writes.png) — User B's clean Movies grid before User A writes
    2. [02-user-b-leaked-a-favorite-played.png](media/02-user-b-leaked-a-favorite-played.png) — User B's reloaded Movies grid after User A marks movie Played + Favorite
    3. [03-user-b-single-item-clean-contrast.png](media/03-user-b-single-item-clean-contrast.png) — User B's single-item details page (GUID-scoped read stays clean)
- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) & [evidence/stdout.txt](evidence/stdout.txt)
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-17`](../../../../properties/PROP-17-concurrent-user-creation-internal-id-cache-isolation.md)
  - Round 2 Report: [`FAULT-03`](../../../../faults/FAULT-03-concurrent-user-creation-internal-id-cache-poisoning.md) (KVM boot `1365844d`, RewindVM `3d76a8413316b496` → `f048e86ebe5db390`)
  - Round 3 Control & Audits: [`CTRL-F03` in rejected-hypotheses.md](../../../03/rejected-hypotheses.md#6-ctrl-f03-refining-round-2-fault-03--permanent-cross-user-watch-state-leak-across-restarts--disproved--narrowed) (KVM boot `4b09b94d`), [openai-sol-r2-audit.md](../../../03/reviews/openai-sol-r2-audit.md), [deepseek-pro-r2-audit.md](../../../03/reviews/deepseek-pro-r2-audit.md), [gemini-auditor-r2-audit.md](../../../03/reviews/gemini-auditor-r2-audit.md), [gemini-reviewer-r3-verdict.md](../../../03/reviews/gemini-reviewer-r3-verdict.md)
