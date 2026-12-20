# `FAULT-10` — QuickConnect Secret Replay Across Devices and Concurrent Multi-User `AuthorizeRequest` Race

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-10`
- **Linked property**: [`PROP-19`](../properties/PROP-19-quickconnect-redemption-replay-authorization-atomicity.md) (`rev 2`)
- **Severity / User Impact**: **High / Security & Concurrency** — (a) A QuickConnect secret can be redeemed repeatedly from a different device to obtain a live `AccessToken` for up to 10 minutes (expanding risk because `/QuickConnect/Connect` accepts the secret in URL query strings); (b) Two concurrent `POST /QuickConnect/Authorize` calls by different users for the same code both return `HTTP 200 true`, with last-writer-wins deciding which user account the device logs into.
- **Expected behaviour**: (a) Once redeemed via `POST /Users/AuthenticateWithQuickConnect`, a QuickConnect secret must fail on subsequent redemptions (`404`/`401`); (b) For any pending code, at most one concurrent `POST /QuickConnect/Authorize` call may succeed, and all competing calls must fail as already authorized.
- **Basis**: `QuickConnectManager.GetAuthorizedRequest` (L173-184) uses `_authorizedSecrets.TryGetValue` without removing the secret, and `AuthorizeRequest` (L136-169) performs an unlocked check-then-act on `result.Authenticated` across `await _sessionManager.AuthenticateDirect`.
- **Competing interpretation**: For Part (a), idempotent redemption within the 10-minute window could be defended as a retry aid for dropped HTTP responses (product decision needed). For Part (b), two concurrent authorizations by *different users* both returning `HTTP 200 true` while silently hijacking the target user via last-writer-wins has no legitimate rationale.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `af65ef73-f65c-4890-9626-bf84e9c59f7c`, Hegel `0.6.8`, `seed=125`)

## Minimal Reproduction (Shrunk by Hegel `0.6.8`)

### Part A — Secret Replay (`PROP-19a`)
1. Enable QuickConnect (`QuickConnectAvailable = true`). Call `POST /QuickConnect/Initiate` (`DeviceId="qc-client-1"`) -> `(Secret, Code="999209")`.
2. Authorize code as Admin for `hegel_u1` -> `HTTP 200 true`.
3. Redeem #1 (`DeviceId="qc-client-1"`): `POST /Users/AuthenticateWithQuickConnect {"Secret": Secret}` -> `HTTP 200`, `AccessToken T1` (`GET /Users/Me` -> `200`).
4. Redeem #2 from a **different device** (`DeviceId="attacker-replay-dev"`): `POST /Users/AuthenticateWithQuickConnect {"Secret": Secret}` -> returns **`HTTP 200`** with `T1`, and `GET /Users/Me` with `T1` returns **`HTTP 200`**.
- **Hegel Replay Blob**: `.reproduceFailure("AAEAAAAACgEAAAAB")`

### Part B — Concurrent Multi-User `AuthorizeRequest` Race (`PROP-19b`)
1. Call `POST /QuickConnect/Initiate` (`DeviceId="qc-race-1"`) -> `(Secret, Code="367940")`.
2. Launch 4 parallel `POST /QuickConnect/Authorize?code=367940` calls simultaneously (Admin targeting `hegel_u1`, `hegel_u2` self, Admin targeting `hegel_u3`, `hegel_u2` self).
3. Observe response counts and redeem `Secret`.
- **Hegel Replay Blob**: `.reproduceFailure("A3icXYqxCYAwEEX/GbDQEQRtba3FxhkEx3AAt3AGR3AWIaRNlTpFuksOkibF+7wPj5lZaXPY9ns9AWgSEFGJf7g2vT8rKh9ndy/hnMT73KOTJSo3AuECE7M=")`

## Trigger Evidence, Observations & Independent Oracle

- **Part A (`PROP-19a`)**: `redeem1_status: 200`, `redeem2_status: 200`, `same_token: true`, `replayed_token_live_on_users_me: true` (for user `60f4bfdbaec0434a84f17f642aad3505`).
- **Part B (`PROP-19b`)**: `parallel_statuses: [{200, true}, {200, true}, {500, null}, {500, null}]` — **`success_count: 2`** for a single code `367940`, with `redeemed_user: "hegel_u2"` while Admin's authorization for `hegel_u1` also returned `200 true`. Confirmed in **18 of 20** Hegel confirmation replays!
- **Clock expiry control (`1365844d-29e7-4356-8b6d-cba165222211`)**: Advancing kernel `CLOCK_REALTIME` by `+7200s` (> 10 min) properly rejected redemption with `HTTP 404`.

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `af65ef73-f65c-4890-9626-bf84e9c59f7c` | Hegel `PROP-19a` secret replay | `seed=125`, `Code="999209"` | Yes (Redeem #1 live on `/Users/Me`) | Redeem #2 (`attacker-replay-dev`) -> **`200`**, live token (`/Users/Me=200`) | **VIOLATION** | `campaign2_hegel_api_v2.json` (`PROP-19a`) |
| `af65ef73-f65c-4890-9626-bf84e9c59f7c` | Hegel `PROP-19b` concurrent Authorize | `seed=125`, `Code="367940"`, 4 parallel calls | Yes (overlapping parallel calls) | **`2` calls returned `200 true`** (`18/20` replays failed) | **VIOLATION** | `campaign2_hegel_api_v2.json` (`PROP-19b`) |
| `1365844d-29e7-4356-8b6d-cba165222211` | Forward `+7200s` clock jump control | `CLOCK_REALTIME +7200s` | Yes (`skew_delta_s=7200`) | Redeem after 2h -> `HTTP 404` (properly expired) | **Qualified Pass (Control)** | `campaign3_clock_net_cpu_mem_v2.json` (`exp_3a`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
