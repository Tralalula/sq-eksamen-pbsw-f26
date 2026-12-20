## RESEARCHER-01-P01 — QuickConnect secret replay

### Code Evidence Verification
Verified. The cited behavior exists in `target/Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs`:

- `AuthorizeRequest` stores `_authorizedSecrets[result.Secret] = (DateTime.UtcNow, authenticationResult)` after `AuthenticateDirect` and sets `result.Authenticated = true` at lines 136–169.
- `GetAuthorizedRequest` only does `_authorizedSecrets.TryGetValue(secret, out var result)` and returns `result.AuthenticationResult`; it does **not** remove the secret, lines 173–184.
- `ExpireRequests` removes authorized secrets only by timestamp older than `Timeout = 10` minutes, lines 198–229.
- `UserController.AuthenticateWithQuickConnect` returns `_quickConnectManager.GetAuthorizedRequest(request.Secret)` directly, `target/Jellyfin.Api/Controllers/UserController.cs` lines 245–253.
- `QuickConnectController.GetQuickConnectState` is unauthenticated and looks up by secret, `target/Jellyfin.Api/Controllers/QuickConnectController.cs` lines 77–85.

The proposal’s source evidence is accurate.

### Oracle Critique — Too Weak
A wrong implementation could return the same `AuthenticationResult` repeatedly but with a token that has already been deleted/revoked; the oracle catches this only if it performs the added `/Users/Me` probe. The primary “second redeem returns 200 with non-empty AccessToken” check alone is insufficient.

Also, a broken implementation could return a *different* live token on every replay; the oracle flags any 200, but the alternative/idempotency branch should explicitly distinguish same-token idempotency from token minting.

### Oracle Critique — Too Strict / Legitimate Failure
Idempotent redemption for the 10-minute QuickConnect window is a plausible legitimate behavior: clients may lose the HTTP response and retry. The source comment only says “quick connect token is valid” for 10 minutes; it does not document one-time redemption.

### Overturning / Disconfirming Test
Run: Initiate → Authorize → Redeem(secret) → Redeem(secret) immediately. Then probe both returned tokens with `/Users/Me`. This distinguishes:
- one-time redemption,
- idempotent same live token,
- replay minting multiple live tokens,
- stale/revoked replay response.

### Recommended Revision
Revise into two properties or narrow:
1. **If product intent is one-time redemption:** second redemption must fail and no live token may be usable.
2. **If idempotency is intended:** repeated redemption within 10 minutes must return the same token, must not mint additional device rows, and must fail after expiry.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 2
- `total`: 5
- `disposition`: **REVISE** — strong security concern, but one-time semantics are not directly documented.

---

## RESEARCHER-01-P02 — QuickConnect authorization atomicity

### Code Evidence Verification
Mostly verified.

- `QuickConnectManager.AuthorizeRequest` performs a check-then-act on `result.Authenticated` before awaiting `_sessionManager.AuthenticateDirect`, then writes `_authorizedSecrets` and sets `Authenticated`, lines 141–165. There is no lock around the mutable `QuickConnectResult`.
- `SessionManager.GetAuthorizationToken` deletes existing devices for `(DeviceId, UserId)` then creates a new device, lines 1784–1813.
- `QuickConnectController.AuthorizeQuickConnect` calls `RequestHelpers.GetUserId` and then `_quickConnect.AuthorizeRequest`, lines 108–115.

The concurrency race is plausible from actual code.

### Oracle Critique — Too Weak
A broken implementation could allow two concurrent `AuthorizeRequest` calls to both run `AuthenticateDirect`, but if only one HTTP response returns `true` and the other fails late, the proposal’s “count 200 true responses” may pass while still minting and revoking transient tokens or emitting side effects.

### Oracle Critique — Too Strict / Legitimate Failure
“Exactly one Device row exists for the request’s DeviceId” is too strict. Jellyfin’s device model is per user: `GetAuthorizationToken` queries existing devices by both `DeviceId` and `UserId` at lines 1789–1794. Different users may legitimately have separate device rows sharing a client-supplied `DeviceId`.

Also, HTTP error mapping may not be “400/500 with already authorized”; uncaught `InvalidOperationException` behavior depends on API exception handling.

### Overturning / Disconfirming Test
Use a fake `ISessionManager.AuthenticateDirect` with a barrier so two `AuthorizeRequest` calls both pass line 146 before either completes. Assert:
- number of `AuthenticateDirect` invocations,
- number of `_authorizedSecrets` writes,
- final redeemed user,
- live tokens/device rows per user.

### Recommended Revision
Narrow oracle to:
- for a single QuickConnect code, at most one authorization may reach `AuthenticateDirect`;
- if multiple calls race, only one user identity may be stored for the secret;
- count device rows per `(UserId, DeviceId)`, not bare `DeviceId`.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 1
- `total`: 5
- `disposition`: **REVISE** — valid race, but device-row oracle is overbroad.

---

## RESEARCHER-01-P03 — QuickConnect policy parity with password login

### Code Evidence Verification
Verified with nuance.

- `SessionManager.AuthenticateDirect` calls `AuthenticateNewSessionInternal(request, false)`, lines 1711–1714.
- In `AuthenticateNewSessionInternal`, when `enforcePassword` is false, Jellyfin skips `_userManager.AuthenticateUser`, lines 1733–1740.
- It still checks device access and max sessions, lines 1748–1760.
- `UserManager.AuthenticateUser` enforces disabled-user, remote-access, and parental-schedule checks, lines 623–650.
- QuickConnect authorization does not populate `RemoteEndPoint` in the `AuthenticationRequest`, `QuickConnectManager.cs` lines 154–161.
- Later token authentication rejects disabled users in `AuthService.Authenticate`, lines 35–38.
- Default authorization enforces remote access and parental schedule for most policies, `DefaultAuthorizationHandler.cs` lines 66–84.
- `RequestHelpers.GetUserId` allows admins to target another user, lines 67–85.

The parity gap is real for token issuance/session creation.

### Oracle Critique — Too Weak
Only checking `/Users/Me` can miss tokens that are issued but unusable until a restriction is lifted. The proposal does include a follow-up “lift restriction” check, which is important and should be mandatory.

### Oracle Critique — Too Strict / Legitimate Failure
Remote-access parity is problematic: QuickConnect authorization is performed by an already-authenticated approver and the initiated device’s remote endpoint is not available in `AuthorizeRequest`. Password login has a concrete `remoteEndPoint`; QuickConnect authorization does not. Requiring exact parity for remote access may be too strict unless the test controls and passes the initiating device’s network origin through a documented path.

Disabled-user parity is stronger than remote/schedule parity because disabled tokens are later rejected globally.

### Overturning / Disconfirming Test
For each restriction:
1. Verify password login fails for that exact reason.
2. Authorize QuickConnect as admin for the restricted user.
3. Redeem secret.
4. Inspect whether a device row/token exists.
5. Lift the restriction and probe whether the old token becomes live without reapproval.

### Recommended Revision
Split into:
- **P03a disabled-user token issuance:** QuickConnect must not create tokens for disabled users.
- **P03b parental schedule / remote access:** either require documented parity or frame as “token created while immediately unusable and later becomes usable without reapproval.”

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 2
- `total`: 5
- `disposition`: **REVISE** — strong issue, but “exact parity” is too broad.

---

## RESEARCHER-01-P04 — Cross-user session isolation under shared DeviceId

### Code Evidence Verification
Verified.

- `GetSessionKey` includes user id specifically because `DeviceId` and client name are header-controlled and not bound to the token, `target/Emby.Server.Implementations/Session/SessionManager.cs` lines 478–482.
- `Logout(Device)` deletes the device and then ends **all sessions with matching `DeviceId`**, ignoring `UserId`, lines 1836–1858.
- `GetAuthorizationToken` logs out existing devices for same `(DeviceId, UserId)`, but `Logout(auth)` then matches sessions by `DeviceId` only, lines 1789–1802 and 1844–1846.
- `RevokeUserTokens` calls `Logout(info)` for each device belonging to the revoked user, lines 1862–1878.

The proposal correctly identifies the cross-user mismatch.

### Oracle Critique — Too Weak
Only checking that A’s token still works on `/Users/Me` is insufficient. `Logout(Device)` can end A’s live `SessionInfo` and WebSocket/playback state while the token/device row remains valid. The session snapshot check is necessary.

### Oracle Critique — Too Strict / Legitimate Failure
A product could intentionally define logout as physical-device-wide. The code comment strongly undermines that interpretation, but it remains a plausible legacy behavior for shared TV devices.

Also, `PlayState.PositionTicks` may legitimately advance or be updated by automatic progress during the observation window; exact equality on playback state is too strict. Presence of session and NowPlaying identity is a better invariant than exact position.

### Overturning / Disconfirming Test
Create A and B sessions with the same `DeviceId` and different users. Snapshot A’s `Session.Id` and NowPlaying item. Have B logout or re-login. Assert A’s `Session.Id` still exists and `SessionEnded` was not raised for A.

### Recommended Revision
Merge with RESEARCHER-04-P02. Keep the narrower, high-confidence invariant:
- actions authenticated as B must not call `ReportSessionEnded` for sessions whose `UserId != B.Id`;
- do not require exact unchanged playback position.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **MERGE** with RESEARCHER-04-P02.

---

## RESEARCHER-01-P05 — Admin availability under lockout

### Code Evidence Verification
Mostly verified, with one important wording issue.

- `UserController.UpdateUserPolicy` prevents removing the last admin, lines 427–434.
- It prevents disabling administrators, lines 436–440.
- It prevents disabling the last enabled user, lines 443–448.
- `UserManager.AuthenticateUser` increments failed login count, disables the user when the threshold is reached, and has no admin/last-admin guard, lines 678–688.
- It then also executes an additional DB increment of `InvalidLoginAttemptCount`, lines 695–698, supporting the “counter may be n+1” concern.
- `UpdatePolicyAsync` maps `0` to `3` and `-1` to null, lines 862–877.
- `DeleteUserAsync` has last-user and last-admin guards, lines 388–407.

However, the API invariant is not exactly “at least one enabled administrator exists.” It enforces “administrators cannot be disabled” through the policy endpoint and “there must be at least one enabled user” when disabling any user.

### Oracle Critique — Too Weak
Sequential bad-login tests miss concurrent failed-login races that could over-increment, skip disable, or disable earlier/later than the threshold.

### Oracle Critique — Too Strict / Legitimate Failure
Account lockout for administrators may be intentional security hardening. A product may prefer lockout over unlimited password guessing, with recovery through local admin/CLI/database. The proposal correctly notes this alternative, but the invariant should not be asserted as documented global behavior.

The “counter equals exact consecutive failures” subrule is also too strict around the known double-write path and concurrent attempts.

### Overturning / Disconfirming Test
Configure sole admin with `LoginAttemptsBeforeLockout = 3`. Perform three wrong password logins. Observe via API key:
- `Policy.IsDisabled`,
- admin permission,
- `InvalidLoginAttemptCount`,
- count of enabled admins/users.

### Recommended Revision
Split:
1. **Availability property:** failed login lockout must not leave the system with zero usable administrators, unless documented recovery is available.
2. **Counter property:** after sequential non-concurrent failures, count should increase by exactly one per failed attempt and reset after success.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 2
- `total`: 5
- `disposition`: **REVISE**.

---

## RESEARCHER-01-P06 — Parental-control SQL vs in-memory visibility agreement

### Code Evidence Verification
Verified.

- `ItemsController.GetItems` calls `folder.GetItems(query)` and later DTO conversion with `skipVisibilityCheck: true`, lines 591–629.
- `InternalItemsQuery.SetUser` derives max parental rating, strips `UnratedItem.Other`, normalizes blocked/allowed tags, and sets `UserHasContentRestrictions`, lines 525–549.
- SQL parental restriction path applies rating, unrated, blocked tags, allowed tags, person exceptions, and ancestor/tag handling, `BaseItemRepository.QueryBuilding.cs` lines 587–645.
- In-memory `BaseItem.IsParentalAllowed` and `IsVisibleViaTags` implement rating, unrated, tag normalization, and a parent `UserRootFolder/AggregateFolder/UserView` shortcut, lines 1898–2031.

The proposal is grounded in real code.

### Oracle Critique — Too Weak
Using production `BaseItem.IsParentalAllowed` as the “independent” oracle is not truly independent for several shared concepts, especially `GetCleanValue`, inherited tags, rating score lookup, and block-unrated classification. The proposal mentions a hand-written table; that should be the primary oracle.

### Oracle Critique — Too Strict / Legitimate Failure
Completeness — “every visible item matching filters is returned” — is too broad. `/Items` queries include pagination, sorting, search result scoring, parent semantics, filters, library permissions, and staleness. Missing an item can be legitimate due to paging, query filters, search score behavior, library access, virtual folders, or metadata refresh lag.

Also, in-memory `IsVisibleViaTags` deliberately returns true under `UserRootFolder`, `AggregateFolder`, or `UserView`, while SQL may filter differently depending on query shape.

### Overturning / Disconfirming Test
Use a tiny fixture with 5–10 known items and a hand-coded expected table. Query only `recursive=true`, no pagination, no search, no unrelated filters. Check leaks first; over-blocking only in the constrained full-library listing.

### Recommended Revision
Narrow to leak prevention:
- for restricted users, no returned media item in a recursive, unpaginated library query may violate a hand-coded parental visibility table.
Treat completeness as a separate, lower-confidence property.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 1
- `total`: 4
- `disposition`: **REVISE**.

---

## RESEARCHER-01-P07 — Password reset token revocation consistency

### Code Evidence Verification
Verified.

- `UserController.UpdateUserPassword` reset branch calls `_userManager.ResetPassword(user.Id)` and does not revoke tokens, lines 291–294.
- Non-reset branch changes password and then calls `_sessionManager.RevokeUserTokens(user.Id, currentToken)`, lines 311–315.
- `UserManager.ResetPassword` delegates to `ChangePassword(userId, string.Empty)`, lines 419–422.
- `RevokeUserTokens` logs out all user devices except the current token, `SessionManager.cs` lines 1862–1878.
- Policy disabling and deletion token revocation evidence is accurate.

### Oracle Critique — Too Weak
Probing only `/Users/Me` may miss stale sessions that are still present but token rejected, or vice versa. The oracle should check both token authentication and device/session removal.

### Oracle Critique — Too Strict / Legitimate Failure
Admin reset may intentionally preserve active sessions to avoid disrupting devices when helping a user recover access. The code makes a clear distinction between reset and change, so this is a product decision rather than a directly documented invariant.

Also, resetting an administrator to an empty password can throw in `UserManager.ChangePassword` if admin and empty password, lines 438–440; tests must avoid admin users or expect failure.

### Overturning / Disconfirming Test
Create two tokens for non-admin U. Admin calls `/Users/Password?userId=U` with `{ ResetPassword: true }`. Confirm 204 and old password invalid/empty password behavior. Probe both old tokens and device rows.

### Recommended Revision
Narrow to non-admin users and successful 204 resets. Strengthen oracle to:
- old user tokens reject authenticated endpoints, and
- old device rows are removed,
unless reset-session-preservation is explicitly accepted as intended.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 2
- `total`: 5
- `disposition`: **REVISE**.

---

# RESEARCHER-04-P01 — SyncPlay waiting-state transition and broadcast consistency

### Code Evidence Verification
Verified.

- `WaitingGroupState.HandleRequest(PlayGroupRequest)` returns to `Playing`, `Paused`, or `Idle` based on `prevState` when `SetPlayQueue` fails, lines 143–158.
- `SetPlaylistItemGroupRequest` does the same on failure, lines 183–205.
- `NextItemGroupRequest` and `PreviousItemGroupRequest` return to `Idle` for any `prevState` other than `Playing`/`Paused`, lines 597–620 and 644–667.
- `ReadyGroupRequest` transitions to `PausedGroupState` when `ResumePlaying` is false, but only invokes follow-up handling when `InitialState` is `Playing` or `Paused`, lines 556–573. If `InitialState` is `Idle`, it sets state to paused without the same broadcast path.
- `Group` is explicitly not thread-safe and expects external locking, `Group.cs` lines 25–27.

The proposal’s specific suspected sequences are well supported.

### Oracle Critique — Too Weak
Checking only final group state and emitted messages may miss corrupted buffering flags, group wait deadline, or play queue position. The proposal mentions queue/barrier but should assert `GroupWaitDeadline` and member buffering state where accessible.

### Oracle Critique — Too Strict / Legitimate Failure
“Every remaining participant must receive a terminal playback command” is too strict in some SyncPlay paths. For example, in `ReadyGroupRequest` with `ResumePlaying`, commands can be sent to `AllExceptCurrentSession` depending on whether the current client is already playing, lines 503–511. Requiring a command to every participant may reject legitimate optimized broadcasts.

Also, not every state update may be synchronous if higher-level SyncPlay manager queues or coalesces events.

### Overturning / Disconfirming Test
Directly instantiate a `Group`/state harness:
1. Enter Waiting from Idle using a one-item queue.
2. Send `NextItemGroupRequest` at the end.
3. Assert post-state is Waiting or Idle.
4. Separately enter Waiting from Idle, set `ResumePlaying=false`, send final Ready, and inspect messages.

### Recommended Revision
Split:
- **No-op while Waiting:** failed navigation/invalid queue changes while already Waiting must not silently become Idle.
- **Broadcast on Waiting exit:** assert state-update and playback-command rules only for documented paths, with allowed exceptions for current session already in target state.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 1
- `total`: 5
- `disposition`: **REVISE**.

---

## RESEARCHER-04-P02 — Cross-user session isolation under shared DeviceId

### Code Evidence Verification
Verified and overlaps heavily with RESEARCHER-01-P04.

Additional evidence beyond P04:
- `ReportTranscodingInfo` finds the first session with matching `DeviceId` only, ignoring `UserId`, lines 2008–2016.
- `ClearTranscodingInfo` delegates to `ReportTranscodingInfo(deviceId, null)`, lines 2019–2023.
- `RemoveNowPlayingItem` clears transcoding info by `session.DeviceId`, lines 466–475.
- `Logout(Device)` ends all sessions with matching `DeviceId`, lines 1844–1858.

The cited test path `tests/Jellyfin.Server.Implementations.Tests/SessionManager/SessionManagerTests.cs` exists; the proposal’s reference to per-user session-keying is consistent with `SessionManager.cs` lines 478–482.

### Oracle Critique — Too Weak
The property mixes several effects — logout, re-login, playback, transcoding, SyncPlay, WebSocket disposal. A test that only covers logout could pass while `ReportTranscodingInfo` remains cross-user broken.

### Oracle Critique — Too Strict / Legitimate Failure
`TranscodingInfo` may be intentionally device-scoped rather than user-scoped in parts of Jellyfin’s model; the code literally reports by `deviceId`. That does not justify session termination, but it weakens a byte-for-byte transcoding isolation rule.

Case-insensitive `DeviceId` matching is legitimate: `Logout` explicitly uses `StringComparison.OrdinalIgnoreCase`.

### Overturning / Disconfirming Test
Two independent minimal tests:
1. A and B same `DeviceId`; B logout must not raise `SessionEnded` for A.
2. A and B same `DeviceId`; B direct-play stop/clear must not clear A’s transcoding info.

### Recommended Revision
Merge with RESEARCHER-01-P04 for session termination. Keep transcoding as a separate property because it has different product semantics and a different code path.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 2 for session termination, 1 for transcoding
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **MERGE** with RESEARCHER-01-P04, split transcoding if retained.

---

## RESEARCHER-04-P03 — Live stream consumer reference-count conservation

### Code Evidence Verification
Verified.

- `CloseIfNeededAsync` closes live stream if `session.PlayState.LiveStreamId` is set, lines 308–318.
- `ReportSessionEnded` removes session and calls `OnSessionEnded`, but does **not** directly close live streams, lines 365–377.
- `CheckForIdlePlayback` constructs `PlaybackStopInfo` without `LiveStreamId`, lines 655–662.
- `OnPlaybackStart` records active live stream session mappings when `info.LiveStreamId` is present, lines 797–800.
- `OnPlaybackStopped` closes live stream if `info.LiveStreamId` is present, including negative position path, lines 1074–1083 and 1151–1154.
- `MediaSourceManager.CloseLiveStream` decrements `ConsumerCount` and closes/removes the stream when count reaches zero, lines 1007–1028.
- `MediaInfoController.CloseLiveStream` directly calls `_mediaSourceManager.CloseLiveStream(liveStreamId)` with no session scoping, lines 315–320.

The leak and double-decrement concerns are grounded in source.

### Oracle Critique — Too Weak
`ConsumerCount` equality alone may pass while the wrong underlying stream is closed or a DVR recording is disrupted. The oracle should also assert the specific `ILiveStream.Close()` call count and identity.

### Oracle Critique — Too Strict / Legitimate Failure
`POST /LiveStreams/Close` may be intended as a low-level close primitive rather than a per-session idempotent endpoint. If a client calls both `LiveStreams/Close` and `Playing/Stopped`, double-close prevention is desirable but not clearly documented.

Also, DVR consumers may not be represented in `_activeLiveStreamSessions` the same way playback sessions are, so a single unified active-consumer model may overstate what Jellyfin promises.

### Overturning / Disconfirming Test
Minimal two cases:
1. Live stream playback session goes idle; after `CheckForIdlePlayback`, verify whether stream remains open because `LiveStreamId` was omitted.
2. Two consumers share a stream; one calls `LiveStreams/Close` then `Playing/Stopped`; verify `ConsumerCount` and `Close()` count.

### Recommended Revision
Split:
- **Idle/logout leak property:** session-ending paths must close streams known from `session.PlayState.LiveStreamId`.
- **Direct close idempotency/ownership property:** lower confidence; mark as product decision unless endpoint contract says per-consumer close.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 1
- `total`: 4
- `disposition`: **REVISE**.

---

## RESEARCHER-04-P04 — Scheduled task queue preservation and single-flight

### Code Evidence Verification
Verified.

- `TaskManager.QueueScheduledTask` enqueues a task if its worker state is not idle, lines 157–172.
- `OnTaskCompleted` calls `ExecuteQueuedTasks`, lines 227–232.
- `ExecuteQueuedTasks` drains the entire shared queue, deduplicates by task type, and executes only entries whose task is idle at that moment; entries for still-running tasks are discarded, lines 238–260.
- `ScheduledTaskWorker.State` is derived from `CurrentCancellationTokenSource`, lines 151–164.
- `ScheduledTaskWorker.Execute` starts `ExecuteInternal` via `Task.Run`, and `ExecuteInternal` throws if already running, lines 284–307.
- `Triggers` setter calls `SaveTriggers(triggerList)` before converting triggers with `GetTrigger(i)`, lines 201–210. Thus invalid triggers may be persisted before validation.
- `ScheduledTasksController` class has `[Authorize(Policy = Policies.RequiresElevation)]`, line 16; `StartTask` and `UpdateTask` call into task manager/worker, lines 98–109 and 147–159.

Very strong code match.

### Oracle Critique — Too Weak
For single-flight, checking `MaxConcurrentExecutions` inside fake task may miss the failure mode where the second execution throws before entering the fake task and becomes an unobserved task exception. The proposal includes unobserved exception monitoring; that should be mandatory.

### Oracle Critique — Too Strict / Legitimate Failure
A queued rerun after `CancelIfRunningAndQueue` may legitimately be skipped if the task is disabled or if cancellation itself produces a terminal state that makes rerun unnecessary. The proposal excludes timer-trigger-disabled tasks but should also specify manual queue behavior for disabled configurable tasks.

The “within 2 seconds” bound is arbitrary; an in-process deterministic fake should use task-completion events instead of wall-clock timing.

### Overturning / Disconfirming Test
Deterministic five-step schedule from the proposal is excellent:
Start A and B → queue B → finish A → finish B → assert B started again. No timing fuzz required.

### Recommended Revision
Keep, but split trigger-validation atomicity into a separate property because it is not the same failure class as queue/single-flight.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **KEEP**.

---

## RESEARCHER-04-P05 — HTTP/WebSocket authorization and redaction parity

### Code Evidence Verification
Verified.

- HTTP scheduled tasks controller is elevation-only via class-level `[Authorize(Policy = Policies.RequiresElevation)]`, `ScheduledTasksController.cs` line 16.
- `ScheduledTasksWebSocketListener` has no `Start` override and therefore no admin check; it sends non-hidden task info, lines 15–57.
- `ActivityLogWebSocketListener.Start` explicitly rejects non-admin, non-API-key users, lines 72–81.
- `SessionInfoWebSocketListener.Start` allows any authenticated user, lines 100–108.
- `SessionInfoWebSocketListener.GetDataToSendForConnection` filters non-admin users to own sessions but then calls `_sessionManager.ToSessionInfoDto` directly, lines 62–75.
- HTTP `SessionManager.GetSessions` redacts `HardwareAccelerationType` for non-admin users by mutating the live `SessionInfo.TranscodingInfo` in place, lines 2160–2171.

The redaction mutation bug is accurately cited. The WebSocket path may actually leak the real value because it bypasses `GetSessions`.

### Oracle Critique — Too Weak
For scheduled tasks, merely counting zero `ScheduledTasksInfo` frames could pass if the WebSocket listener never triggered. The control admin subscription and forced `TaskExecuting/TaskCompleted` event are necessary.

For redaction, if the test only checks HTTP, it misses the WebSocket leak path.

### Oracle Critique — Too Strict / Legitimate Failure
Scheduled task progress over WebSocket may have been intentionally exposed for non-admin dashboard clients despite HTTP being admin-only. The parity argument is strong but not absolute.

For sessions, non-admin users seeing their own session’s transcoding details may be considered acceptable; the strongest invariant is not “must redact over every transport,” but “a non-admin read must not mutate admin-visible state.”

### Overturning / Disconfirming Test
Three-request sequence:
1. Admin `GET /Sessions` sees `HardwareAccelerationType = vaapi`.
2. Non-admin `GET /Sessions`.
3. Admin `GET /Sessions` again.
If the second admin result is `none`, the mutation is confirmed.

Separately, non-admin WebSocket `ScheduledTasksInfoStart` plus task event should confirm or refute authorization parity.

### Recommended Revision
Split:
- **P05a scheduled task WebSocket admin authorization.**
- **P05b non-admin session read must not mutate `TranscodingInfo`.**
- **P05c WebSocket session redaction parity** as lower-confidence/product-decision.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 2 for mutation, 1 for scheduled-task parity
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **REVISE** — excellent findings, but should be split.

---

## RESEARCHER-04-P06 — WebSocket concurrent send safety and cleanup

### Code Evidence Verification
Verified.

- `WebSocketController.DisposeAsync` enters a `ReaderWriterLockSlim` write lock, awaits each `socket.DisposeAsync().ConfigureAwait(false)`, then exits the lock, lines 159–180. Exiting a `ReaderWriterLockSlim` on a different thread can throw.
- `WebSocketController.SendMessage` selects an open socket and returns `socket.SendAsync` without per-socket send serialization, lines 98–128.
- `WebSocketConnection.SendAsync` directly calls `_socket.SendAsync`, lines 102–112.
- `BasePeriodicWebSocketListener.Start` adds an active connection every time with no deduplication, lines 122–142.
- `HandleMessages` sends to all eligible active connections concurrently via `Task.WhenAll`, lines 187–195.
- `Stop` removes only the first active entry matching the connection, lines 247–256.
- `DisposeConnection` removes the tuple from `_activeConnections`, lines 264–290.

The source evidence is accurate.

### Oracle Critique — Too Weak
A fake WebSocket that permits concurrent sends will mask the bug. The test double must enforce the .NET WebSocket single-concurrent-send rule.

### Oracle Critique — Too Strict / Legitimate Failure
The duplicate `StartType` behavior may be considered client misuse. Requiring “one Stop stops all duplicate subscriptions” is desirable robustness but not clearly documented.

For abrupt disconnect cleanup, `BasePeriodicWebSocketListener` does not appear to subscribe to a connection-closed event; cleanup may occur only after a send attempt fails. An oracle demanding immediate zero retained entries after close is too strict unless a send/cleanup sweep is triggered.

### Overturning / Disconfirming Test
Use deterministic fake sockets:
- `DisposeAsync` fake yields across threads before completing.
- `SendAsync` fake blocks first send and throws if second send overlaps.
- duplicate Start twice, Stop once, then inspect `_activeConnections`.

### Recommended Revision
Keep as three separate properties:
1. `DisposeAsync` must not hold `ReaderWriterLockSlim` across awaits.
2. per-socket outbound sends must be serialized.
3. duplicate subscriptions/closed sockets should be eventually cleaned after Stop or a send sweep.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 1
- `total`: 5
- `disposition`: **REVISE**.

---

## RESEARCHER-04-P07 — DVR cancellation non-resurrection and KeepUpTo failure retention

### Code Evidence Verification
Verified.

- `DefaultLiveTvService.CancelSeriesTimerAsync` cancels timers and deletes the series timer, lines 147–165.
- `CancelTimerInternal` marks cancelled, deletes standalone or series-cancelled timers, or persists cancelled manual series episodes, lines 168–188.
- `RecordingsManager.CancelRecording` cancels the active recording CTS, lines 294–300.
- `RecordStream` fetches metadata and opens media using `CancellationToken.None` in several pre-start operations, lines 309–330.
- `OnStarted` adds the active recording, sets status `InProgress`, saves metadata, triggers refresh, and calls `EnforceKeepUpTo`, lines 349–362.
- `OperationCanceledException` is caught and mapped to `RecordingStatus.Completed`, lines 375–379.
- If the recording file exists, it sets `timer.Status = Completed` and `AddOrUpdate`s it, lines 414–419; otherwise deletes the timer, lines 421–423.
- `EnforceKeepUpTo` deletes completed timers/items during `OnStarted`, before recording completion, lines 653–727.
- `DirectRecorder` calls `onStarted()` immediately after creating the output file and before copying bytes, lines 49–60; similar for HTTP media source, lines 91–95.

The proposed failure modes are well grounded.

### Oracle Critique — Too Weak
Counting only `.ts` files is too narrow. Recordings may use different extensions depending on recorder/media source. The oracle should count “pre-existing valid non-empty recording paths from timers/library,” not hard-code `.ts`.

### Oracle Critique — Too Strict / Legitimate Failure
Jellyfin may intentionally keep partial recordings and mark them completed so users can watch what was captured. That weakens “cancelled active recording must not become Completed.” The strongest claim is that a user-cancelled standalone timer should not be resurrected unexpectedly after `CancelTimerInternal` deletes it, unless partial recordings are intentionally represented as completed timers.

For `KeepUpTo`, eager deletion may be a deliberate disk-space strategy. The retention-floor property is user-protective but not directly documented.

### Overturning / Disconfirming Test
Two deterministic fixtures:
1. Active standalone recording writes >0 bytes, then `CancelTimerAsync`; await `RecordStream`; inspect `TimerManager.GetTimer(id)`.
2. Series `KeepUpTo=1` with one valid old recording; new recording creates zero-byte file and fails; assert old recording path still exists or was deleted.

### Recommended Revision
Split:
- **Cancellation state integrity:** cancelled standalone/series timers must not be reinserted contrary to cancellation state.
- **Pre-start cancellation:** cancellation before `OnStarted` must be honored; this is strong because source uses `CancellationToken.None`.
- **KeepUpTo failure retention:** retain as high-impact but mark product-decision around disk-space tradeoff.

### Rubric Score
- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 1
- `total`: 4
- `disposition`: **REVISE**.

---

# Cross-Cutting Audit & Overlooked Gaps

1. **DeviceId trust boundary recurs across the system.** Multiple proposals find that `DeviceId` is client-supplied but later used as an authority boundary: session logout, transcoding info, live stream cleanup, device access, and QuickConnect token issuance. A broader property should assert that any operation authenticated as user B and scoped by a client-provided `DeviceId` cannot mutate user A’s session/device state unless explicitly authorized.

2. **Token lifecycle consistency is under-specified.** QuickConnect redemption, password reset, user disable, lockout, and re-login all create/revoke tokens through different paths. A stateful model over device rows, tokens, sessions, and user policy would likely expose more inconsistencies than isolated endpoint tests.

3. **HTTP vs WebSocket authorization parity is a high-impact seam.** Scheduled tasks and session info show likely divergence. Similar review should cover SyncPlay, activity log, notifications, remote control, and admin-only event streams.

4. **Streaming route authorization remains underexplored.** Researcher-01 noted streaming controllers may lack `[Authorize]`; this is high-impact and should be audited against item access, parental controls, remote access, and anonymous LAN policies.

5. **Cancellation and cleanup paths are fertile.** Live streams, DVR, WebSockets, scheduled tasks, and sessions all have async cleanup paths with partial state updates. Properties should prefer deterministic fake resources and assert conservation: every acquire has exactly one release, and release is scoped to the correct owner.

6. **Concurrency around quotas is missing.** `SessionManager.AuthenticateNewSessionInternal` checks `MaxActiveSessions` before adding sessions without obvious synchronization, and QuickConnect authorization is check-then-act. A general “concurrent logins cannot exceed MaxActiveSessions” property is high-value.

7. **API-key bypass semantics need explicit properties.** `DefaultAuthorizationHandler` treats API keys as unrestricted, lines 51–55. Tests should distinguish intentional API-key superuser behavior from accidental bypass of parental controls, remote access, and admin-only APIs.
