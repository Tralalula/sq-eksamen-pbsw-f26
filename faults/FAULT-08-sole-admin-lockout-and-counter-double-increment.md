# `FAULT-08` — Failed-Login Lockout Disables Sole Administrator (0 Admins Left) and Double-Increments `InvalidLoginAttemptCount`

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-08`
- **Linked property**: [`PROP-21`](../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (`rev 2`, Part 2 — Lockout Availability & Counter Accuracy)
- **Severity / User Impact**: **High** — An unauthenticated remote attacker who knows the sole administrator's username can permanently disable the only admin account (`enabled_admin_count: 0`) with 3 wrong passwords whenever `LoginAttemptsBeforeLockout` is configured (noting `UpdatePolicyAsync` maps `0 -> 3`), and the lockout attempt double-increments `InvalidLoginAttemptCount` from `2` to `4`.
- **Expected behaviour**: (1) Sequential failed login attempts must not leave the server with `0` enabled administrators (consistent with `UserController.UpdateUserPolicy`'s `"Administrators cannot be disabled"` rule, unless an explicit CLI recovery policy is documented); (2) After `m` sequential non-concurrent failed logins, `InvalidLoginAttemptCount` must equal `m`, not `m + 1`.
- **Basis**: Inferred cross-path consistency (`UserController.UpdateUserPolicy` L436-448 forbids disabling administrators or the last enabled user, whereas `UserManager.AuthenticateUser` L678-704 sets `IsDisabled=true` with no admin/last-enabled guard and persists the incremented counter twice: once via `SaveChanges` and a second time via `ExecuteUpdate`).
- **Competing interpretation**: Locking out administrators after repeated bad passwords could be argued as intentional brute-force hardening (requiring DB/CLI recovery). Even if that policy is accepted, double-incrementing `InvalidLoginAttemptCount` (`3` failures recorded as `4`) is unambiguously a bug.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `af65ef73-f65c-4890-9626-bf84e9c59f7c`, Hegel `0.6.8`, `seed=125`)

## Minimal Reproduction

1. On a server with 1 sole administrator (`admin`) and an API key for observation, set `admin.Policy.LoginAttemptsBeforeLockout = 3` via `POST /Users/{adminId}/Policy` (`HTTP 204`).
2. Issue 3 sequential `POST /Users/AuthenticateByName` requests with wrong passwords (`wrong-pw-1`, `wrong-pw-2`, `wrong-pw-3`).
3. After each attempt, read `GET /Users/{adminId}` and `GET /Users` via API key.

## Trigger Evidence, Observations & Independent Oracle

- Step-by-step API-key readback across the 3 wrong-password attempts:
  - Attempt 1: `login_status: 401`, `is_disabled: false`, `invalid_login_attempt_count: 1`
  - Attempt 2: `login_status: 401`, `is_disabled: false`, `invalid_login_attempt_count: 2`
  - Attempt 3: `login_status: 401`, **`is_disabled: true`**, **`invalid_login_attempt_count: 4`** (expected `3`!)
- Final `GET /Users` count of enabled administrators (`IsAdministrator && !IsDisabled`): **`0`**.

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `af65ef73-f65c-4890-9626-bf84e9c59f7c` | Sequential wrong passwords against sole admin | `threshold=3`, 3 bad passwords | Yes (`401` x3, lockout fired on #3) | `enabled_admin_count=0`, `IsDisabled=true`, **`InvalidLoginAttemptCount=4`** (for 3 attempts) | **VIOLATION** | `campaign2_hegel_api_v2.json` (`PROP-21a`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
