# `FAULT-04` — Concurrent Demotion of Last Two Administrators Leaves Zero Enabled Administrators in `jellyfin.db`

- **Consolidated Package ID**: `FAULT-04`
- **Original Reports**: Round 2 [`FAULT-04`](../../../../faults/FAULT-04-concurrent-last-two-admin-demotion-zero-admins.md), audited in Round 3 ([deepseek-pro-r2-audit.md](../../../03/reviews/deepseek-pro-r2-audit.md), [gemini-auditor-r2-audit.md](../../../03/reviews/gemini-auditor-r2-audit.md))
- **Linked Property**: [`PROP-21`](../../../../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (`rev 2`, Part 1 — Concurrent Admin Survival)
- **Category**: Data integrity / Concurrency (TOCTOU race)
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Independently Verified in TWO Environments**:
  1. **Native multi-core Linux Docker (`--cpus=0.08`)**: Reproduced on **Attempt 1/8** (`[204, 204]`, `sqlite_admin_perm_count=0`, `repromote_status=403`, persists across cold restart) — closing Round 3's audit gap regarding native non-RewindVM reproducibility!
  2. **Deterministic single-vCPU RewindVM (`rewind 0.20.0`)**: Baseline schedule 0 (`13710827d49272ae`) passes with `[403, 204]` (`1` admin left, verified identical replay over `159,563` steps / `15` keyframes); deterministic fork `dae4e1d86d0fc325` at step `155324` (`--schedule 3 --stall-max 5ms`) yields `[204, 204]`, `enabled_admin_count=0`, `sqlite_admin_perm_count=0`, `admin1_repromote_status=403` (verified identical replay over `162,499` steps / `16` keyframes).

---

## 1. What Is Wrong (Plain Language)

Jellyfin enforces a documented invariant that at least one administrator must remain (`"There must be at least one user in the system with administrative access."`). However, `UserController.UpdateUserPolicy` computes the administrator count **outside any cross-user lock**, and `UserManager.UpdatePolicyAsync` acquires only a **per-user** lock (`_userLock.LockAsync(userId)`).

When two remaining administrators (`admin1` and `admin2`) are demoted concurrently (`POST /Users/{id}/Policy` with `IsAdministrator: false`), both requests read `adminCount == 2` before either write commits, both return **`HTTP 204 No Content`**, and the server is left with **zero administrators in `jellyfin.db`** (`Permissions WHERE Kind = 0 AND Value = 1` = `0`). Neither demoted admin can re-promote themselves (`HTTP 403`), and the zero-admin state persists permanently across server restarts until manual SQLite intervention.

---

## 2. Why a User or Developer Might Care

A server left with zero administrators cannot manage users, libraries, plugins, or server settings through the Web UI or API; recovering requires direct filesystem access and manual SQLite surgery on `Permissions`. Because the guard is already explicitly implemented in `UserController.UpdateUserPolicy`, failing to serialize cross-user admin demotions violates an explicit server invariant.

---

## 3. Proposed Property & Justification

- **Property (`PROP-21`, rev 2, Part 1)**: *Administrator Survival Under Concurrent Admin Mutations*
- **Rule**: Given exactly two enabled administrators `A` and `B`, concurrent calls to `POST /Users/{A}/Policy` (`IsAdministrator=false`) and `POST /Users/{B}/Policy` (`IsAdministrator=false`) must serialize so at most one succeeds and `>= 1` enabled administrator always remains committed in SQLite.
- **Justification**: Directly documented in `UserController.UpdateUserPolicy` (`"There must be at least one user in the system with administrative access."`). Either admin may legitimately be demoted while the other receives `403`, but having both succeed is unambiguously a race defect.

---

## 4. Expected vs. Observed Behaviour

| Environment & Condition | Expected Behaviour | Observed Behaviour (Jellyfin `12.4.0`, Verified Fresh) |
|---|---|---|
| **Control A — Native Docker serialized demotion** | Demoting `admin2` returns `204`; subsequent demotion of sole `admin1` returns `403`. | **PASS**: `[204, 403]`, `admin1` remains administrator. |
| **Control B — RewindVM baseline schedule 0 (`13710827d49272ae`)** | Concurrent threads serialize under baseline schedule: `[204, 403]` or `[403, 204]`, `1` admin left. | **PASS**: `[403, 204]`, `enabled_admin_count=1` (`['admin1']`), `sqlite_admin_perm_count=1`, replay identical (`159,563` steps / `15` keyframes). |
| **Violation A — Native Docker concurrent barrier (`--cpus=0.08`)** | At most one `204`, one `403`, `>= 1` admin in `Permissions`. | **VIOLATION (Attempt 1/8)**: `statuses=[204, 204]`, `admins_left=[]`, direct SQLite `Permissions (Kind=0, Value=1)` count = **`0`**, `admin1` self-re-promotion = **`HTTP 403`**, persists across cold restart (`post_restart_admins=[]`). |
| **Violation B — RewindVM schedule fork (`dae4e1d86d0fc325`, step `155324`, `--schedule 3 --stall-max 5ms`)** | Every valid thread interleaving preserves `>= 1` admin. | **VIOLATION**: `statuses=[204, 204]`, `enabled_admin_count=0`, `sqlite_admin_perm_count=0`, `admin1_repromote_status=403`; deterministic replay verified identical (`162,499` steps / `16` keyframes). |

---

## 5. Minimal Reproduction Steps

**Effortless Local Docker Mode (no RewindVM or remote host needed):**
```bash
./rounds/04/faults/FAULT-04-concurrent-admin-demotion-zero-admins/reproduce --mode local-cgroup
```

**Deterministic RewindVM Single-vCPU Mode (when `$SCALEWAY_IP` is configured):**
```bash
export SCALEWAY_IP=<verified-lab-host>
./rounds/04/faults/FAULT-04-concurrent-admin-demotion-zero-admins/reproduce --mode rewindvm
```

**Direct Deterministic Replay of Preserved Round 4 RewindVM Recordings (on the lab host as `sqlab`):**
```bash
export PATH="$HOME/rewind-review/rewind-x86_64-linux/bin:$PATH"
# Verify passing serialized baseline (schedule 0 -> [403, 204], 1 admin left)
flock -w 120 "$HOME/.sq-lock" rewind replay 13710827d49272ae
# Verify failing interleaved fork (schedule 3 @ step 155324 -> [204, 204], 0 admins, SQLite=0, repromote=403)
flock -w 120 "$HOME/.sq-lock" rewind replay dae4e1d86d0fc325
```
*(Round 2's original recording `3d76a8413316b496` @ step `195685` → 10/10 failing forks `6b02eac8df6876de`..`8070cecf6de03f2b` is also preserved in the original report.)*

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771` (config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`)
- **Local Mode Prerequisites**: `docker`, `python3` (stdlib only), `sqlite3`.
- **RewindVM Mode Prerequisites**: Debian 13 x86-64 lab host (`$SCALEWAY_IP`), `sqlab` account, `rewind 0.20.0 (1ddd93bbd0f7)`, `--cpu host --mem 8192 --clock exits --seed 125`, `$HOME/.sq-lock`.

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Jellyfin.Api/Controllers/UserController.cs`:
  - `UpdateUserPolicy` **L417–456**: Checks `_userManager.GetUsers().Count(i => i.HasPermission(PermissionKind.IsAdministrator)) == 1` at **L427–433** **without acquiring any lock**, then calls `_userManager.UpdatePolicyAsync(userId, newPolicy)` at **L453**.
- `Jellyfin.Server.Implementations/Users/UserManager.cs`:
  - `UpdatePolicyAsync` **L848–928**: Acquires only per-user `_userLock.LockAsync(userId)` at **L851**, allowing concurrent policy updates for distinct users `admin1` and `admin2` to interleave freely.
  - `DeleteUserAsync` **L371–416**: Similarly acquires only per-user `_userLock.LockAsync(userId)` (**L374**) before checking the last-admin guard (**L396–406**), indicating a likely sibling TOCTOU window (not executed separately).

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: Both `[204, 204]` responses, `0` remaining enabled admins via API, `0` rows in SQLite `Permissions (Kind=0 AND Value=1)`, `HTTP 403` when the demoted admin attempts to re-promote itself, and persistence across cold restart are directly observed on both native Linux Docker and deterministic RewindVM.
- **Inferred root cause**: Unlocked `GetUsers().Count(...)` in `UserController.UpdateUserPolicy:427–433` paired with per-user-only locking in `UserManager.UpdatePolicyAsync:851`.
- **Production likelihood vs. severity**: Two administrators simultaneously demoting each other is an uncommon real-world timing event on an idle server, though automated provisioning tools or two admins editing roles concurrently under load can hit the window (and native Docker `--cpus=0.08` hit it on the very first attempt). When triggered, recovery requires direct SQLite database surgery.
- **RewindVM replay caveat**: Per `PROTOCOL.md`, repeated deterministic replays of `dae4e1d86d0fc325` verify determinism of a single recording rather than independent trials; independent confirmation comes from the separate Round 2 recording (`3d76a8413316b496`), Round 4 fresh recording (`13710827d49272ae`), and native Linux Docker (`--cpus=0.08`).

---

## 9. Links to Evidence & Original Reports

- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary-local-cgroup.json](evidence/run-summary-local-cgroup.json) & [evidence/stdout-local-cgroup.txt](evidence/stdout-local-cgroup.txt) — Native Linux Docker `--cpus=0.08` reproduction (Attempt 1/8 + SQLite + `403` + cold restart)
  - [evidence/run-summary-rewindvm.json](evidence/run-summary-rewindvm.json) & [evidence/stdout-rewindvm.txt](evidence/stdout-rewindvm.txt) — Fresh RewindVM `0.20.0` record (`13710827d49272ae`) + fork (`dae4e1d86d0fc325`, schedule 3 @ step `155324`) + identical replay verification
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-21`](../../../../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md)
  - Round 2 Report: [`FAULT-04`](../../../../faults/FAULT-04-concurrent-last-two-admin-demotion-zero-admins.md) (RewindVM parent `3d76a8413316b496`, 10/10 forks at step `195685`)
  - Round 3 Audits: [deepseek-pro-r2-audit.md](../../../03/reviews/deepseek-pro-r2-audit.md), [gemini-auditor-r2-audit.md](../../../03/reviews/gemini-auditor-r2-audit.md)
