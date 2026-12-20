# `FAULT-04` — Concurrent Last-Two-Admin Demotion Leaves Zero Administrators in `jellyfin.db` (RewindVM Schedule-Fork Proof)

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-04`
- **Linked property**: [`PROP-21`](../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (`rev 2`, Part 1 — Concurrent Admin Survival)
- **Severity / User Impact**: **Critical** — Permanent total administrative lockout requiring direct SQLite surgery to restore any administrator account.
- **Expected behaviour**: Given exactly two enabled administrators `A` and `B`, concurrent calls to `POST /Users/{A}/Policy` (`IsAdministrator: false`) and `POST /Users/{B}/Policy` (`IsAdministrator: false`) must serialize the last-admin check so at most one succeeds and `>= 1` enabled administrator always remains.
- **Basis**: Documented invariant — `UserController.UpdateUserPolicy` explicitly rejects removing the last administrator with HTTP `403` (`"There must be at least one user in the system with administrative access."`), but computes `_userManager.GetUsers().Count(IsAdministrator) == 1` *outside* any global lock before calling per-user-locked `UpdatePolicyAsync`.
- **Competing interpretation**: Either admin A or admin B may legitimately be demoted first while the other fails with `403`; having **both** succeed and leave `0` administrators has no legitimate explanation.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Execution tool**: `rewind 0.20.0 (1ddd93bbd0f7)`, `--cpu host --mem 8192 --clock exits --seed 125`
- **Parent recording**: `3d76a8413316b496` (verified identical replay over `200,222` steps and `17` keyframes)
- **Fork point**: Step `195685` (`JF MARKER=CONCURRENT_ADMIN_DEMOTE`)

## Minimal Reproduction

1. Boot Jellyfin `12.4.0` with exactly two enabled administrators: `trial` (`admin1`) and `admin2`, and an API key for observation.
2. Fetch both users' current `Policy` objects and set `IsAdministrator = false` on each payload.
3. Release two threads at a `threading.Barrier(2)` concurrently posting `POST /Users/{admin1}/Policy` and `POST /Users/{admin2}/Policy`.
4. Query `GET /Users` via API key and count users with `Policy.IsAdministrator == true && !Policy.IsDisabled`.
5. In RewindVM, fork recording `3d76a8413316b496` at step `195685` with `--schedule 1` (`rewind fork 3d76a8413316b496 195685 --schedule 1`).

## Trigger Evidence, Observations & Independent Oracle

- **Clean schedule control (Baseline schedule 0 — `3d76a8413316b496`)**:
  - `demote_statuses: [204, 403]`, `enabled_admins_left: ["admin2"]`, `enabled_admin_count: 1`. (Proves the last-admin check works when serialized!)
- **Thread-schedule fork violations (10 out of 10 forked schedules at step `195685`)**:
  - Every single alternative schedule (`1, 2, 3, 4, 5, 7, 11, 13, 17, 23`) interleaved both `GetUsers().Count(IsAdministrator)` reads before either `UpdatePolicyAsync` committed, producing:
    - **`demote_statuses: [204, 204]`**
    - **`enabled_admins_left: []`**
    - **`enabled_admin_count: 0`** (ZERO administrators remaining in Jellyfin!)
  - Example failing fork IDs: `6b02eac8df6876de` (schedule 1), `b90440f1084fdc2e` (schedule 2), `adf8e893676500be` (schedule 3), `a39fc91ec3260454` (schedule 4), `ce492dcf7f5b2853` (schedule 5), `e23fe8d3f4b3de77` (schedule 7), `a8330ad55156d037` (schedule 11), `40f3b92c9d33445d` (schedule 13), `4dd51e6b6f22488b` (schedule 17), `8070cecf6de03f2b` (schedule 23).

## Trial Records

| Recording / Fork ID | Condition | Fork Step & Schedule | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `3d76a8413316b496` | RewindVM baseline recording | Schedule 0 (unforked) | Yes (2 barrier threads) | `demote_statuses=[204, 403]`, `enabled_admin_count=1` (`["admin2"]`) | **Qualified Pass (Baseline)** | `task-303` |
| `6b02eac8df6876de` | RewindVM fork of `3d76a8413316b496` | Step `195685`, `--schedule 1` | Yes (2 barrier threads) | **`demote_statuses=[204, 204]`**, **`enabled_admin_count=0`** (`[]`); fork replay verified identical (`202,348` steps, `20` keyframes) | **VIOLATION** | `task-303` / `task-313` |
| 9 additional forks (`b90440f1084fdc2e` .. `8070cecf6de03f2b`) | RewindVM forks of `3d76a8413316b496` | Step `195685`, schedules `2,3,4,5,7,11,13,17,23` | Yes (all 9) | All 9/9 produced **`[204, 204]`**, **`enabled_admin_count=0`** | **VIOLATION (10/10 forks)** | `task-303` |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
