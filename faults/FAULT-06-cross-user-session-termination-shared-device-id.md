# `FAULT-06` — Cross-User Session Termination via Shared or Forged `DeviceId` Header (`SessionManager.Logout`)

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-06`
- **Linked property**: [`PROP-01`](../properties/PROP-01-cross-user-session-isolation-device-id.md) (`rev 2` — Top-6 Shortlist Rank #1; independent convergence across Anthropic `claude-opus-5-5` and Google Gemini)
- **Severity / User Impact**: **High / Security & Availability** — Any authenticated non-admin user can forcibly disconnect any other user's live playback session (including administrators), closing their WebSocket and evicting them from SyncPlay, simply by logging out or re-logging in with the victim's `DeviceId` header.
- **Expected behaviour**: `POST /Sessions/Logout` (or re-login) by user `U2` on `DeviceId = D` must end only `U2`'s session and never terminate another user `U1`'s live session sharing `DeviceId = D`.
- **Basis**: Documented per-user session isolation — `Emby.Server.Implementations/Session/SessionManager.cs` (`GetSessionKey` L478-482) explicitly notes `Client`/`DeviceId` headers are attacker-controlled and keys sessions by `(Client, DeviceId, UserId)`, yet `Logout(Device)` (L1836-1858) filters `Sessions` by `DeviceId` alone without checking `UserId`.
- **Competing interpretation**: A shared-device physical logout could intentionally clear all users on a living-room TV; however, `DeviceId` is an untrusted request header not cryptographically bound to hardware, contradicting `GetSessionKey`'s documented security boundary.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `af65ef73-f65c-4890-9626-bf84e9c59f7c`, Hegel `0.6.8`, `seed=125`)

## Minimal Reproduction (Shrunk by Hegel `0.6.8`)

1. Authenticate `hegel_u1` with `Client="client-alpha", DeviceId="shared-tv-6"` and report playback start (`POST /Sessions/Playing`) on Episode 1 (`73d0f626d21b9a024b5b0188418dbdbc`).
2. Authenticate `hegel_u2` with `Client="client-beta", DeviceId="shared-tv-6"`.
3. Verify via admin/API-key `GET /Sessions` that two distinct sessions exist: `S1` (`hegel_u1`, `fc4962a6c71df3eb884c81e2fab09090`, playing Episode 1) and `S2` (`hegel_u2`, `d992ac27d8d19a2cfce9257ca6f70c34`).
4. As `hegel_u2`, call `POST /Sessions/Logout` (`HTTP 204`).
5. Immediately query `GET /Sessions` via API key.
- **Hegel Replay Blob**: `.reproduceFailure("A3icjY8xDkBAEEVnLAqOIKETrVo0KgeQOINK1CqdWitxEo3CFSSuQC+6sSs22YhC8X/+TH5e8omIGA3TXjXpqAOAwQXIxbgWp4zXpIvgld1gq8Mz90S2nz5YwlGTpya89ZOs6I9Zhao/NatQ8+kjsjcKP1D4BwW6RMkp+DEVf0+94wWERECD")`

## Trigger Evidence, Observations & Independent Oracle

- **Trigger verified**: Both `S1` (`hegel_u1`) and `S2` (`hegel_u2`) existed simultaneously in `GET /Sessions` with identical `DeviceId="shared-tv-6"` and different `Client` names (`client-alpha` vs `client-beta`), and `hegel_u2` logged out cleanly (`204`).
- **Observed violation**: Immediately after `hegel_u2` logged out, **`hegel_u1`'s live playback session `fc4962a6c71df3eb884c81e2fab09090` vanished completely from `GET /Sessions`** (even though `hegel_u1`'s token still returned `200` on `GET /Users/Me`).
- **Confirmation**: Confirmed in **20 of 20** Hegel confirmation replays during shrinking (`100` total callbacks).

## Trial Records

| Run ID / Boot ID | Condition | Seed / Shrunk Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `af65ef73-f65c-4890-9626-bf84e9c59f7c` | Hegel `0.6.8` stateful suite | `seed=125`, `dev="shared-tv-6"`, `client1="client-alpha"`, `client2="client-beta"`, `action="u2_logout"` | Yes (distinct `S1`/`S2` verified pre-logout) | `S1` (`fc4962a6...`, playing Ep1) terminated & absent from `GET /Sessions`; `20/20` replays failed | **VIOLATION** | `campaign2_hegel_api_v2.json` (`PROP-01`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
