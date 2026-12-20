# `FAULT-12` — Admin Password Reset (`ResetPassword: true`) Leaves Pre-Existing User Access Tokens Live

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-12`
- **Linked property**: [`PROP-22`](../properties/PROP-22-credential-change-password-reset-token-revocation.md) (`rev 2`)
- **Severity / User Impact**: **High / Account Compromise Persistence** — When an administrator resets a compromised user's password via `POST /Users/Password?userId=U` with `{"ResetPassword": true}`, the old password is invalidated (`401`), yet **all existing access tokens for that user remain valid (`HTTP 200` on `GET /Users/Me`)**, allowing an attacker to retain persistent access.
- **Expected behaviour**: Consistent with normal password changes (`UserController.UpdateUserPassword` L311-315), user disablement, and user deletion, an admin password reset (`ResetPassword: true`) must revoke all pre-existing access tokens for user `U` (`401` on subsequent requests).
- **Basis**: Inferred credential-invalidation consistency — `Jellyfin.Api/Controllers/UserController.cs` (`UpdateUserPassword` L291-294) calls `_userManager.ResetPassword(user.Id)` and returns `NoContent()` *without* calling `_sessionManager.RevokeUserTokens(user.Id, ...)`, unlike the change-password branch 17 lines later (L313-315).
- **Competing interpretation**: Admin password reset might intentionally preserve active living-room TV sessions while helping a forgetful user recover login; however, this creates an unexpected security gap during incident response and should be explicitly adjudicated and documented.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `af65ef73-f65c-4890-9626-bf84e9c59f7c`, Hegel `0.6.8`, `seed=125`)

## Minimal Reproduction (Shrunk by Hegel `0.6.8`)

1. Create non-admin user `reset_u_4` (`password="initpw123"`) and log in on two distinct devices (`reset_u_4-dev1`, `reset_u_4-dev2`) obtaining live tokens `T1` and `T2`.
2. Confirm `GET /Users/Me` with `T1` returns `HTTP 200`.
3. As Admin, call `POST /Users/Password?userId={reset_u_4.Id}` with `{"ResetPassword": true}` -> returns `HTTP 204`.
4. Confirm old password `"initpw123"` now fails login (`HTTP 401`).
5. Probe `GET /Users/Me` with `T1` and `T2` -> **BOTH return `HTTP 200`**.
- **Hegel Replay Blob**: `.reproduceFailure("A3icXYqxCYAwEEX/GbDQEQRtba3FxhkEx3AAt3AGR3AWIaRNlTpFuksOkibF+7wPj5lZaXPY9ns9AWgSEFGJf7g2vT8rKh9ndy/hnMT73KOTJSo3AuECE7M=")`

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `af65ef73-f65c-4890-9626-bf84e9c59f7c` | Hegel `PROP-22` admin password reset | `seed=125`, `reset_u_4`, 2 live tokens | Yes (`Reset -> 204`, old pw -> `401`) | `T1 /Users/Me -> 200`, `T2 /Users/Me -> 200` | **VIOLATION** | `campaign2_hegel_api_v2.json` (`PROP-22`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
