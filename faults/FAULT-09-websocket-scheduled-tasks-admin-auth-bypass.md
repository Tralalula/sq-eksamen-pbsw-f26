# `FAULT-09` — WebSocket `ScheduledTasksInfoStart` Bypasses Admin-Only HTTP Policy (`RequiresElevation`), Leaking All 18 Scheduled Tasks to Non-Admins

- **Campaign**: `jf12.4-r1-2026-12-20` (Round 2 Chaos Execution)
- **Report ID**: `FAULT-09`
- **Linked property**: [`PROP-29`](../properties/PROP-29-scheduled-tasks-websocket-admin-authorization-parity.md) (`rev 2`)
- **Severity / User Impact**: **High / Authorization Bypass** — A standard non-administrator user blocked with `HTTP 403 Forbidden` on `GET /ScheduledTasks` can open `/socket?ApiKey=<user_token>`, send `ScheduledTasksInfoStart`, and receive full `ScheduledTasksInfo` payloads exposing all 18 admin-only scheduled tasks, schedules, and `LastExecutionResult` details (including internal exception messages/stack traces when tasks fail).
- **Expected behaviour**: Because `ScheduledTasksController` enforces class-level `[Authorize(Policy = Policies.RequiresElevation)]` over HTTP (and `ActivityLogWebSocketListener` enforces `IsAdministrator` over WebSocket), `ScheduledTasksWebSocketListener` must reject or suppress `ScheduledTasksInfo` frames for non-administrator users.
- **Basis**: Inferred HTTP/WebSocket authorization parity (`Jellyfin.Api/Controllers/ScheduledTasksController.cs` L15-16 vs `Jellyfin.Api/WebSocketListeners/ScheduledTasksWebSocketListener.cs` L15-89 lacking an `IsAdministrator` override, contrasted with `ActivityLogWebSocketListener.cs` L70-81).
- **Competing interpretation**: Exposing task progress over WebSocket to non-admins may have been a legacy client convenience; if intentional, the policy discrepancy with `GET /ScheduledTasks` (`403`) and potential `LongErrorMessage` stack-trace disclosure require an explicit product decision.

## Exact Build, Fixture & Environment

- **Target**: Jellyfin Server `12.4.0`, image `jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`, config ID `sha256:995797bf87597b4247190e0034827f7887b34e75a4f603374591eab4f44172cb`
- **Guest VM**: Offline NixOS KVM guest (`kernel 6.18.68`, boot `eabf859f-1610-411d-9db7-05dce390c623`, Node 24 native WebSocket client)

## Minimal Reproduction

1. Create a standard non-admin user `std_user` and authenticate to obtain session token `std_tok`.
2. Confirm HTTP parity baseline: `GET /ScheduledTasks` with `std_tok` returns **`HTTP 403 Forbidden`** (admin control returns `HTTP 200`).
3. Open two WebSocket connections: `ws://127.0.0.1:8096/socket?ApiKey=<std_tok>&deviceId=ws-std-dev` and admin control `ws://127.0.0.1:8096/socket?ApiKey=<adm_tok>&deviceId=ws-adm-dev`.
4. Send `{"MessageType":"ScheduledTasksInfoStart","Data":"0,200"}` on both sockets and trigger a scheduled task (`POST /ScheduledTasks/Running/{cleanTaskId}`).
5. Record all incoming `ScheduledTasksInfo` frames on both sockets.

## Trigger Evidence, Observations & Independent Oracle

- **HTTP control**: Non-admin `GET /ScheduledTasks` -> **`403`**; Admin `GET /ScheduledTasks` -> **`200`**.
- **Admin WebSocket control**: Received `2` `ScheduledTasksInfo` frames (proving listener actively broadcast).
- **Observed violation (Non-admin WebSocket)**: Received **`2` `ScheduledTasksInfo` frames** leaking all **`18`** scheduled tasks (`"Audio Normalization"`, `"Clean Activity Log"`, `"Clean Cache Directory"`, `"Clean Log Directory"`, `"Clean Transcode Directory"`, `"Download missing lyrics"`, ...).

## Trial Records

| Run ID / Boot ID | Condition | Seed / Input | Trigger Reached | Readback | Classification | Evidence |
|---|---|---|---|---|---|---|
| `eabf859f-1610-411d-9db7-05dce390c623` | Paired HTTP + WebSocket (`std_user` vs `admin`) | `ScheduledTasksInfoStart ("0,200")` + task run | Yes (HTTP `403` vs `200`; admin WS received 2 frames) | Non-admin WS received **2 frames / 18 tasks leaked** | **VIOLATION** | `campaign5_backup_ws_tasks.json` (`exp_5b.prop29_ws_auth_bypass`) |

## Developer Review

| Reviewer | Reproduced | Expectation justified | Impact | Confidence | Decision and reason | Minutes |
|---|---|---|---|---|---|---|
| *(pending)* | | | | | | |

- **Joint disposition**: Pending developer review. No fixes applied.
