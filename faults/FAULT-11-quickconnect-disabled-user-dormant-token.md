# `FAULT-11` — QuickConnect Mints Dormant `AccessToken` for Disabled User That Silently Activates Upon Re-Enablement

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-11`
- **Linked property**: [`PROP-20`](../properties/PROP-20-quickconnect-token-issuance-policy-parity.md) (`rev 2`)
- **Severity / User Impact**: **Medium-High / Access-Control Parity Gap** — While password login (`POST /Users/AuthenticateByName`) refuses a disabled user with `HTTP 403`, QuickConnect (`POST /QuickConnect/Authorize?userId=U`) succeeds with `HTTP 200 true` and issues a persisted `AccessToken` that stays dormant while disabled (`401`) and silently becomes fully active (`HTTP 200`) the moment the user is later re-enabled, without any new login or approval.
- **Expected behaviour**: QuickConnect authorization must enforce the same disabled-user policy check as `UserManager.AuthenticateUser` and refuse to mint a Device row / `AccessToken` for a disabled user.
- **Basis**: `SessionManager.AuthenticateDirect` calls `AuthenticateNewSessionInternal(enforcePassword: false)` (L1711-1782), which skips `UserManager.AuthenticateUser` (L623-650) and therefore skips `IsDisabled`, `EnableRemoteAccess`, and `IsParentalScheduleAllowed`.
- **Competing interpretation**: Because `AuthService.Authenticate` rejects disabled users on subsequent requests (`401`), pre-minting a token might be viewed as harmless until re-enablement; however, persisting an unapproved Device row and consuming `MaxActiveSessions` violates login-path parity.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `af65ef73-f65c-4890-9626-bf84e9c59f7c`, Hegel `0.6.8`, `seed=125`)

## Minimal Reproduction (Shrunk by Hegel `0.6.8`)

1. Disable non-admin user `hegel_u3` (`POST /Users/{id}/Policy` with `IsDisabled: true` -> `204`).
2. Confirm password login refuses `hegel_u3` with correct password (`POST /Users/AuthenticateByName` -> **`HTTP 403`**).
3. Client initiates QuickConnect (`POST /QuickConnect/Initiate`, `DeviceId="qc-disabled-1"`).
4. Admin approves code targeting disabled user (`POST /QuickConnect/Authorize?code=...&userId={hegel_u3.Id}`) -> **`HTTP 200 true`**.
5. Client redeems secret (`POST /Users/AuthenticateWithQuickConnect`) -> **`HTTP 200`** with `AccessToken T_dormant`.
6. Probe `GET /Users/Me` with `T_dormant` while disabled -> `HTTP 401`.
7. Re-enable `hegel_u3` (`IsDisabled: false` -> `204`), then immediately probe `GET /Users/Me` with `T_dormant` -> **`HTTP 200`** (token silently activates!).
- **Hegel Replay Blob**: `.reproduceFailure("AAEAAAAACgEAAAAB")`

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `af65ef73-f65c-4890-9626-bf84e9c59f7c` | Hegel `PROP-20` disabled-user QuickConnect | `seed=125`, `hegel_u3` (`IsDisabled=true`) | Yes (`AuthenticateByName -> 403`) | `Authorize -> 200`, `Redeem -> 200` (token minted), probe while disabled=`401`, **probe after re-enable=`200`** | **VIOLATION** | `campaign2_hegel_api_v2.json` (`PROP-20`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
