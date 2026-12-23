# `FAULT-08` — Failed-Login Lockout Double-Increments `InvalidLoginAttemptCount` (`2 → 4`) and Disables the Sole Administrator

- **Consolidated Package ID**: `FAULT-08`
- **Original Reports**: Round 2 [`FAULT-08`](../../../../faults/FAULT-08-sole-admin-lockout-and-counter-double-increment.md), audited in Round 3 ([deepseek-pro-r2-audit.md](../../../03/reviews/deepseek-pro-r2-audit.md), [gemini-auditor-r2-audit.md](../../../03/reviews/gemini-auditor-r2-audit.md))
- **Linked Property**: [`PROP-21`](../../../../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md) (`rev 2`, Part 2 — Lockout Availability & Counter Accuracy)
- **Category**: Functional correctness (accounting bug) + Reliability / Policy *(lockout-of-admin policy explicitly flagged as disputed for human adjudication)*
- **Reproduction Status (Fresh Round 4 Verification)**: **Confirmed & Verified** — Default-install control, `threshold=3` double-increment (`[1, 2, 4]`), `threshold=0 → 3` mapping footgun, pre-existing active admin token invalidation (`401`), attempt #4 rejection (`403`), and real Chrome `#/login` video/screenshots reproduced cleanly from fresh state.

---

## 1. What Is Wrong (Plain Language)

This finding covers **two distinct behaviours** in `UserManager.AuthenticateUser` when `LoginAttemptsBeforeLockout` is configured (noting that setting `0` via policy update silently maps to `3` in `UpdatePolicyAsync`):

1. **Unambiguous counter accounting bug (double-increment)**: On the attempt that reaches the lockout threshold (e.g., attempt 3 of 3), `UserManager.AuthenticateUser` increments `user.InvalidLoginAttemptCount++` (`2 → 3`), writes it via `dbContext.Update(user)` + `SaveChangesAsync()`, and then **unconditionally falls through** to `ExecuteUpdateAsync(f => f.InvalidLoginAttemptCount + 1)` — recording **3 failed logins as `4`** (`1 → 2 → 4`).
2. **Sole-administrator lockout (disputed policy question)**: Unlike `UserController.UpdateUserPolicy` (which explicitly rejects disabling administrators with `"Administrators cannot be disabled."`), `AuthenticateUser` sets `IsDisabled = true` with **no admin or last-enabled-user guard**, leaving `enabled_admin_count = 0`, rejecting even the **correct** password (`HTTP 403`: *"You are not authorized to access the server at this time. Please contact your server administrator..."*), and immediately invalidating even a **pre-existing active admin token** (`HTTP 401`).

*(Default-install boundary)*: On a brand-new untouched Jellyfin installation, `LoginAttemptsBeforeLockout` defaults to `null` (disabled), so 5 wrong passwords do **not** lock out the sole admin (verified by the passing control).

---

## 2. Why a User or Developer Might Care

- The double-increment (`3` failures stored as `4`) is a clear persistence/accounting bug in `AuthenticateUser` that corrupts audit/policy counters on every lockout event.
- For the sole-admin lockout aspect: if an administrator configures `LoginAttemptsBeforeLockout` (or mistakenly saves `0`, which silently becomes `3`), any unauthenticated caller who knows the admin username can disable the sole admin in 3 requests — locking out even an already-signed-in admin session (`401`) and forcing manual SQLite/CLI recovery. Developers should decide whether admin lockout is intended brute-force hardening (and if so, whether the `0 → 3` mapping and missing recovery path should be documented/guarded) or a defect.

---

## 3. Proposed Property & Justification

- **Property (`PROP-21`, rev 2, Part 2)**: *Lockout Counter Accuracy & Administrator Survival Under Lockout Thresholds*
- **Rule**: (1) After `m` sequential non-concurrent failed logins (before reset), `InvalidLoginAttemptCount` must equal `m`, never `m + 1`; (2) Sequential failed login attempts must not leave the server with `0` enabled administrators unless an explicit lockout/CLI-recovery policy for admins is intended.
- **Justification**: Part (1) is an exact arithmetic invariant; Part (2) tests cross-path consistency against `UserController.UpdateUserPolicy`'s explicit `"Administrators cannot be disabled."` rule.

---

## 4. Expected vs. Observed Behaviour

| Arm | Expected Behaviour | Observed Behaviour (Jellyfin `12.4.0`, Verified Fresh) |
|---|---|---|
| **Control — Untouched default sole admin (`LoginAttemptsBeforeLockout = null`)** | 5 wrong passwords increment counter `[1,2,3,4,5]` without disabling admin; 6th correct password returns `200`. | **PASS**: `counts=[1, 2, 3, 4, 5]`, `IsDisabled=False`, correct password → **`HTTP 200`**. |
| **Trigger A — `LoginAttemptsBeforeLockout = 3`** | Attempt 3 records `InvalidLoginAttemptCount = 3` (not `4`); policy adjudication needed on whether sole admin should be disabled. | **VIOLATION**: Step-by-step counts **`[1, 2, 4]`** (jumped `2 → 4`!); `IsDisabled=True`; `enabled_admins=[]`; Attempt 4 with **correct** password returns **`403`** (counter stays `4`); pre-existing active admin token immediately returns **`401`**. |
| **Trigger B — `LoginAttemptsBeforeLockout = 0` footgun** | Either `0` disables lockout or warns clearly rather than silently mapping to `3` and double-incrementing. | **OBSERVED**: Submitting `0` silently stored **`3`** (`UserManager.cs:863–868`); 3 wrong passwords disabled sole admin with counter **`4`**. |
| **Chrome Web UI (`#/login`)** | Visually shows lockout impact after 3 wrong passwords + reload. | **OBSERVED**: After 3 wrong attempts and page reload, entering the **correct** password displays toast *"You are not authorized to access the server at this time. Please contact your server administrator for more information."* |

---

## 5. Minimal Reproduction Steps

Run the single self-contained command from the repository root:

```bash
# Full API matrix (default control + threshold=3 + threshold=0->3 footgun):
./rounds/04/faults/FAULT-08-login-lockout-counter-and-admin-disable/reproduce

# With live Chrome #/login video & screenshots:
./rounds/04/faults/FAULT-08-login-lockout-counter-and-admin-disable/reproduce \
  --media-dir /tmp/fault08-media
```

What the command does automatically:
1. Runs Control on a fresh default-install container (5 wrong passwords → `[1,2,3,4,5]`, correct password `200`).
2. Boots a fresh container with `LoginAttemptsBeforeLockout = 3`, records step-by-step counts `[1, 2, 4]`, tests Attempt 4 with the correct password (`403`, counter remains `4`), checks the pre-existing active admin token (`401`), and (if `--media-dir` is given) records real Chrome `#/login` lockout footage.
3. Boots a fresh container setting `LoginAttemptsBeforeLockout = 0`, confirms stored threshold `3` and lockout with counter `4`, prints Expected vs Actual, and cleans up.

---

## 6. Exact Environment & Prerequisites

- **Target Software**: Jellyfin Server `12.4.0` (tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Pinned Image**: `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`
- **Prerequisites**: `docker`, `python3` (stdlib only); optional `--media-dir` also uses `Xvfb`, `ffmpeg`, and `google-chrome` / `chromium`.

---

## 7. Relevant Source Code References (Verified Against `83d0d0e7`)

- `Jellyfin.Server.Implementations/Users/UserManager.cs`:
  - `AuthenticateUser` failed-login branch **L678–707**:
    - **L680**: `user.InvalidLoginAttemptCount++;`
    - **L682–693**: If `>= maxInvalidLogins`, sets `IsDisabled = true` (**L684**) with no admin/last-enabled guard and saves via `dbContext.Update(user)` + `SaveChangesAsync()` (**L685–687**, persisting `3`).
    - **L696–699**: Unconditionally executes `ExecuteUpdateAsync(e => e.SetProperty(f => f.InvalidLoginAttemptCount, f => f.InvalidLoginAttemptCount + 1))`, double-incrementing the counter in SQLite from `3` to **`4`**.
  - `UpdatePolicyAsync` **L848–928**: **L863–868** maps `LoginAttemptsBeforeLockout` `0 => 3` and `-1 => null`.
- `Jellyfin.Api/Controllers/UserController.cs`:
  - `UpdateUserPolicy` **L436–451**: Explicitly enforces `"Administrators cannot be disabled."` (**L436–439**) and `"There must be at least one enabled user in the system."` (**L442–448**).

---

## 8. Alternative Explanations & Remaining Uncertainties

- **Confirmed observations**: Counter progression `[1, 2, 4]` on 3 sequential attempts, `IsDisabled=True`, `enabled_admins=[]`, Attempt 4 correct password `403`, pre-existing active token `401`, and `0 → 3` storage mapping are directly observed.
- **Disputed policy aspect (keep separate from the counter bug!)**:
  - **Double-increment (`2 → 4`)**: No legitimate rationale; unambiguous accounting defect.
  - **Disabling sole admin on lockout**: Developers may legitimately regard locking out administrators after repeated bad passwords as intentional brute-force hardening (expecting out-of-band DB/CLI recovery), **or** as an availability/DoS footgun contradicting `UpdateUserPolicy:436–439`. Round 3 audits explicitly recommended presenting both parts separately so human reviewers can accept/reject each independently.

---

## 9. Visual Evidence & Links to Original Reports

- **Actual Jellyfin Web Video & Screenshots (`media/`)**:
  - Video: [media/fault08-sole-admin-login-lockout.mp4](media/fault08-sole-admin-login-lockout.mp4) (`1280×720`, password inputs masked by Chrome `<input type="password">`, throwaway disposable demo user `sole_admin`)
  - Screenshots:
    1. [01-login-screen-initial.png](media/01-login-screen-initial.png) — Initial `#/login` screen
    2. [02-locked-out-after-3-wrong-attempts.png](media/02-locked-out-after-3-wrong-attempts.png) — State after 3 wrong password submissions
    3. [03-correct-password-rejected-after-reload.png](media/03-correct-password-rejected-after-reload.png) — After page reload, entering the **correct** password shows *"You are not authorized to access the server at this time. Please contact your server administrator..."*
- **Round 4 Verified Execution Evidence**:
  - [evidence/run-summary.json](evidence/run-summary.json) & [evidence/stdout.txt](evidence/stdout.txt)
  - [review.md](review.md) — Blank independent evaluation forms for Developer 1 and Developer 2
- **Original Research Trail**:
  - Round 1 Property: [`PROP-21`](../../../../properties/PROP-21-administrator-survival-lockout-concurrent-mutations.md)
  - Round 2 Report: [`FAULT-08`](../../../../faults/FAULT-08-sole-admin-lockout-and-counter-double-increment.md)
  - Round 3 Audits: [deepseek-pro-r2-audit.md](../../../03/reviews/deepseek-pro-r2-audit.md), [gemini-auditor-r2-audit.md](../../../03/reviews/gemini-auditor-r2-audit.md)
