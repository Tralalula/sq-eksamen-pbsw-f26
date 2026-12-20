# Round 1 Property Discovery Submission — `researcher-04`

- **Campaign ID**: `jf12.4-r1-2026-12-20`
- **Target**: Jellyfin Server 12.4.0 (`v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Perspective**: Real-time & collaborative workflows (SyncPlay, Session & remote control, playback reporting/progress tracking, Live TV/DVR timers & recordings, Scheduled Tasks, and WebSocket event consistency)
- **Proposed Properties**: 7 (`RESEARCHER-04-P01` through `RESEARCHER-04-P07`)

---

## `RESEARCHER-04-P01` — SyncPlay Waiting-State Transition & Broadcast Consistency

```yaml
id: RESEARCHER-04-P01
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time & collaborative workflows (SyncPlay state machine & client broadcast consistency)
source_evidence:
  - Emby.Server.Implementations/SyncPlay/Group.cs (Group.CreateGroup, Group.SessionLeave, Group.HandleRequest, Group.SetPlayQueue, Group.HandleGroupWaitTimeout)
  - MediaBrowser.Controller/SyncPlay/GroupStates/WaitingGroupState.cs (SessionLeaving L97-129, HandleRequest(PlayGroupRequest) L132-169, HandleRequest(SetPlaylistItemGroupRequest) L172-208, HandleRequest(ReadyGroupRequest) L408-576, HandleRequest(NextItemGroupRequest) L579-623, HandleRequest(PreviousItemGroupRequest) L626-670)
  - MediaBrowser.Controller/SyncPlay/GroupStates/AbstractGroupState.cs (HandleRequest(RemoveFromPlaylistGroupRequest))
  - tests/Jellyfin.Server.Implementations.Tests/SyncPlay/WaitingGroupStateTests.cs (SessionJoined_GroupWasPaused_TimeoutLeavesTheGroupPaused — asserts every member is notified when leaving Waiting)
expectation: >
  Given a SyncPlay group with at least one active participant currently in GroupStateType.Waiting
  and holding a non-empty play queue:
  (1) When a member submits a rejected or no-op queue-navigation request while the group is still
  Waiting (e.g., NextItem at the end of the queue under RepeatNone, PreviousItem at index 0 under
  RepeatNone, SetPlaylistItem for a nonexistent PlaylistItemId, or SetNewQueue denied by library
  access or invalid index), the group must remain in Waiting with its existing queue and buffering
  barrier intact and must NEVER silently transition to Idle.
  (2) Whenever the group transitions out of Waiting into Playing or Paused with at least one
  remaining participant (via final Ready, blocking member SessionLeave, SetIgnoreWait, or
  GroupWaitTimeout), every remaining participant must receive a terminal playback command
  (Unpause for Playing, Pause for Paused) and a SyncPlayStateUpdate matching Group.GetInfo().State
  within the synchronous handling of that event (or the timeout sweep).
basis: inferred
alternative: >
  A product owner might argue that clients infer Paused after Waiting via client-side heuristics
  or polling GroupInfoDto, or that a failed navigation request is unspecified while Waiting.
  However, WaitingGroupStateTests.SessionJoined_GroupWasPaused_TimeoutLeavesTheGroupPaused
  explicitly asserts that every member must receive a SyncPlayStateUpdate(Paused) when leaving
  Waiting, and Group.cs documents Idle as "no media is playing and clients should be idle",
  contradicting a silent Waiting->Idle transition on a no-op NextItem/PreviousItem.
priority_and_reason: >
  High — silent Waiting->Idle transitions and unbroadcast Waiting->Paused transitions permanently
  desynchronize all connected SyncPlay clients (leaving players stalled in a waiting spinner or
  abandoned with no Stop command) during routine collaborative actions (pausing during initial load,
  clicking Next at end of playlist while another peer buffers, or a buffering peer disconnecting).
preconditions: >
  Fresh SyncPlayManager/Group with 2+ authenticated sessions (A, B) having library access to a
  multi-item playlist (items with positive RunTimeTicks), plus a mock/intercepted ISessionManager
  recording all SendSyncPlayCommand and SendSyncPlayGroupUpdate calls per session ID.
generator: >
  Generate multi-session SyncPlay histories starting from Idle (or CreateGroup while paused),
  entering Waiting via PlayGroupRequest, SeekGroupRequest, SessionJoin, or BufferGroupRequest,
  then applying 1..N requests drawn from {Play, SetPlaylistItem(valid|invalid), NextItem,
  PreviousItem, Pause, Unpause, Seek, Buffer, Ready(matching|stale), SetIgnoreWait,
  RemoveFromPlaylist, SessionLeave, GroupWaitTimeout}. Include library-restricted users for
  denied PlayGroupRequest partitions.
input_partitions:
  - "Waiting entered from Idle via PlayGroupRequest -> PauseGroupRequest while Waiting -> all members Ready"
  - "Waiting entered via CreateGroup with session.PlayState.IsPaused == true -> Ready"
  - "Waiting with ResumePlaying == false -> sole buffering member leaves (SessionLeave)"
  - "Already in Waiting (prevState == Waiting) -> NextItem at last index (RepeatNone) or PreviousItem at index 0"
  - "Already in Waiting -> SetPlaylistItem with unknown Guid or PlayGroupRequest containing an inaccessible item"
  - "Waiting with ResumePlaying == true -> Ready from all members (control path)"
trigger_evidence: >
  Recorded transition trace confirms Group.GetInfo().State == Waiting immediately prior to the
  target action, and either (a) the navigation/queue request returned false inside Group/PlayQueue
  while prevState == Waiting, or (b) the action caused Group.GetInfo().State to change from
  Waiting to Playing or Paused with >= 1 remaining participant.
oracle: >
  Observation point: Group.GetInfo().State and the per-session outbound message log recorded by
  ISessionManager.SendSyncPlayCommand / SendSyncPlayGroupUpdate after each step.
  Independent rule:
  - On any rejected/no-op Play, SetPlaylistItem, NextItem, or PreviousItem while in Waiting,
    post-state MUST still be Waiting (not Idle) and PlayQueue items/index must be unchanged.
  - On any state transition Waiting -> S where S in {Playing, Paused} and remaining participants
    R != empty, the step's emitted messages MUST include for every r in R:
    (i) a SyncPlayStateUpdate with Data.State == S, and
    (ii) a SendCommand with Command == (S == Playing ? Unpause : Pause).
  Tolerance: Zero missing recipients among R; exact state match.
smallest_plausible_counterexample: >
  (Hypothetical) Two concrete 2-step sequences:
  (a) Session A creates group (Idle), sends PlayGroupRequest([item1], 0, 0) -> Waiting
      (InitialState = Idle), sends NextItemGroupRequest(playlistItemId_of_item1) while still
      Waiting -> PlayQueue.Next() returns false -> WaitingGroupState switches on prevState
      (Waiting), hits `_ => new IdleGroupState`, silently dropping group to Idle with zero Stop
      or StateUpdate messages.
  (b) Session A creates group (Idle), sends PlayGroupRequest([item1], 0, 0) -> Waiting
      (InitialState = Idle), sends PauseGroupRequest() -> ResumePlaying = false, then sends
      ReadyGroupRequest(now, 0, false, playlistItemId) -> WaitingGroupState enters PausedGroupState
      but skips both `if (InitialState == Playing)` and `else if (InitialState == Paused)`,
      emitting neither Pause command nor SyncPlayStateUpdate(Paused).
positive_control: >
  Inject a stub transition from Waiting -> Paused that updates context.SetState(PausedGroupState)
  without calling SendGroupUpdate or SendCommand; oracle must reject due to missing StateUpdate
  and Pause command for remaining participants.
negative_control: >
  Group transitions Playing -> BufferGroupRequest -> Waiting (InitialState = Playing) ->
  PauseGroupRequest (ResumePlaying = false) -> all Ready -> PausedGroupState emits both
  SendCommandType.Pause and SyncPlayStateUpdate(Paused) to all participants; oracle must accept.
disconfirming_test: >
  Verify whether WaitingGroupState.HandleRequest(ReadyGroupRequest) emits SyncPlayStateUpdate(Paused)
  when InitialState == Paused vs InitialState == Idle, and whether NextItem at end-of-queue
  from Playing (prevState == Playing) preserves Playing whereas from Waiting (prevState == Waiting)
  drops to Idle.
exclusion_criteria: >
  Exclude transitions where the last participant leaves and the group becomes empty (deleted by
  SyncPlayManager), and exclude intentional StopGroupRequest or RemoveFromPlaylist clearing the
  entire queue (which legitimately transition to Idle with a Stop command).
reproduction: >
  Instantiate SyncPlayManager (or Group directly as in WaitingGroupStateTests.GroupHarness) with
  mock ISessionManager capturing all SendSyncPlayCommand and SendSyncPlayGroupUpdate payloads;
  replay the exact sequence of requests under the recorded seed with GroupWaitTimeout = 200ms.
stateful_sequence:
  initial_model: >
    state = Idle, queue = [], playingIndex = -1, participants = {A, B}, buffering = {},
    resumePlaying = false, pendingInitialState = Idle.
  guarded_transitions:
    - "Play(queue, idx, pos): guard |participants| >= 1 -> if valid & accessible, state = Waiting, resumePlaying = true, buffering = all; else state unchanged"
    - "Pause(): guard state in {Playing, Waiting} -> if Playing then state = Paused; if Waiting then resumePlaying = false"
    - "NextItem(pid) / PreviousItem(pid) / SetPlaylistItem(pid): guard state != Idle -> if target valid, state = Waiting, buffering = all; else state unchanged"
    - "Ready(s, pos, pid): guard state == Waiting and s in participants -> if aligned, buffering -= {s}; if buffering empty, state = resumePlaying ? Playing : Paused and require broadcast to all participants"
    - "Leave(s): guard s in participants -> participants -= {s}, buffering -= {s}; if state == Waiting and |participants| > 0 and buffering empty, state = resumePlaying ? Playing : Paused and require broadcast to remaining participants"
  reset: "Dispose SyncPlayManager, create fresh Group/SyncPlayManager and clear captured message logs between trials and shrink candidates."
  first_observation_point: "Immediately after each HandleRequest / SessionLeave / HandleGroupWaitTimeout call returns."
classical_swarm:
  feature_universe:
    - PlayGroupRequest(valid)
    - PlayGroupRequest(denied_or_invalid)
    - SetPlaylistItemGroupRequest(valid)
    - SetPlaylistItemGroupRequest(invalid)
    - NextItemGroupRequest
    - PreviousItemGroupRequest
    - PauseGroupRequest
    - UnpauseGroupRequest
    - StopGroupRequest
    - SeekGroupRequest
    - BufferGroupRequest
    - ReadyGroupRequest
    - IgnoreWaitGroupRequest
    - RemoveFromPlaylistGroupRequest
    - SessionLeave
    - GroupWaitTimeout
  mandatory_actions:
    - CreateGroup / SessionJoin (initial setup)
    - At least one action capable of entering Waiting (PlayGroupRequest)
    - Independent observation of Group.GetInfo() and ISessionManager message log
  subset_policy: >
    Fair coin (p = 0.5) per optional feature fixed for the entire trial; discard subsets that
    contain no Waiting-entering action. Omitting StopGroupRequest and UnpauseGroupRequest prevents
    premature exit from Waiting, exposing Waiting-state sub-transitions (e.g., Pause + Ready,
    failed NextItem while Waiting, SessionLeave while Waiting with ResumePlaying == false).
    Retain a separate all-enabled baseline and log proposed vs effective subsets.
  baseline: "All 16 features enabled under identical step limit (40 steps/trial) and trial budget."
  budget: "500 trials per arm (all-enabled baseline vs swarm), fixed step limit of 40 actions per trial, separate subset-RNG and step-RNG seeds."
results: []
review: pending
```

---

## `RESEARCHER-04-P02` — Cross-User Session Isolation Under Shared or Client-Supplied `DeviceId`

```yaml
id: RESEARCHER-04-P02
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time & collaborative workflows (Session lifecycle, multi-user isolation & remote control)
source_evidence:
  - Emby.Server.Implementations/Session/SessionManager.cs (GetSessionKey L481-482 comment documenting attacker-controlled DeviceId, Logout(Device) L1836-1858, GetAuthorizationToken L1790-1820, ReportTranscodingInfo L2008-2017, ClearTranscodingInfo L2020-2023)
  - Jellyfin.Api/Controllers/SessionController.cs (ReportSessionEnded / POST Sessions/Logout)
  - tests/Jellyfin.Server.Implementations.Tests/SessionManager/SessionManagerTests.cs (LogSessionActivity_Should_NotReuseAnotherUsersSession L162-172)
expectation: >
  Given two distinct authenticated users U1 and U2 who both hold active sessions S1 and S2 sharing
  the same client-supplied DeviceId (e.g., a shared living-room device or a client forging U1's
  DeviceId in its Authorization header), when U2 performs any non-admin session lifecycle or
  playback operation on S2 — specifically Logout(U2's access token), AuthenticateNewSession /
  GetAuthorizationToken for U2 on that DeviceId, or reporting/stopping non-transcode playback on S2
  — then S1 MUST remain active in SessionManager.Sessions, S1's WebSocket/SessionControllers MUST
  NOT be disposed, S1's SyncPlay membership MUST remain intact, and S1's TranscodingInfo MUST NOT
  be cleared or overwritten by U2.
basis: documented
alternative: >
  On a single-user physical device where a user logs out of an app, ending all sessions for that
  DeviceId could have been a legacy assumption from when DeviceId uniquely identified one session.
  However, SessionManager.cs L478-482 and SessionManagerTests.cs L162-172 explicitly establish
  that DeviceId and Client come from untrusted request headers not bound to the access token, so
  sessions are keyed by (Client, DeviceId, UserId) precisely to prevent cross-user session takeover.
priority_and_reason: >
  Critical — any authenticated low-privilege user can forcibly disconnect any other user (including
  admins), terminate their WebSocket, evict them from SyncPlay groups, and corrupt/clear their
  TranscodingInfo simply by logging in or logging out while sending the victim's DeviceId header.
preconditions: >
  Fresh SessionManager (and optional SyncPlayManager subscribed to SessionEnded) with two distinct
  non-admin users U1 and U2, mock/in-memory IDeviceManager storing Device records with
  (UserId, DeviceId, AccessToken), and active sessions S1 (for U1) and S2 (for U2) registered with
  the same DeviceId D (case-equal or case-variant, e.g., "living-room-tv" vs "LIVING-ROOM-TV").
generator: >
  Generate pairs of users (U1, U2) with distinct GUIDs, shared DeviceId strings (including mixed
  case and different Client names), optional attached WebSocketController/SyncPlay group for S1,
  optional active TranscodingInfo on S1, and a sequence of U2 operations drawn from
  {Logout(U2.token), AuthenticateNewSession(U2, D), OnPlaybackStart(S2, DirectPlay),
  OnPlaybackStopped(S2), ReportTranscodingInfo(D, info2)}.
input_partitions:
  - "U1 and U2 share identical DeviceId and Client; U2 calls Logout(U2.AccessToken)"
  - "U1 and U2 share identical DeviceId (different case) and different Client; U2 re-authenticates via AuthenticateNewSessionInternal"
  - "U1 has active TranscodingInfo (Transcode); U2 starts/stops DirectPlay playback on same DeviceId"
  - "U1 is in a SyncPlay group; U2 logs out with U1's DeviceId"
  - "Same-user control: U1 has one session on DeviceId D and U1 logs out its own token (S1 MUST end)"
trigger_evidence: >
  Before U2's action, both S1 (UserId == U1.Id) and S2 (UserId == U2.Id) exist in
  SessionManager.Sessions with S1.Id != S2.Id and equal DeviceId (OrdinalIgnoreCase), and U2's
  action completed without throwing.
oracle: >
  Observation point: SessionManager.Sessions, SessionEnded event log, S1.IsActive / controller
  disposal flag, SyncPlayManager.IsUserActive(U1.Id), and S1.TranscodingInfo immediately after
  U2's operation completes.
  Independent rule:
  - S1.Id MUST still be present in SessionManager.Sessions.
  - SessionEnded MUST NOT have been raised for S1.Id (only for S2.Id on U2 logout).
  - S1's WebSocketController MUST NOT be disposed; SyncPlayManager.IsUserActive(U1.Id) MUST remain
    unchanged.
  - S1.TranscodingInfo MUST remain byte-for-byte/field-equal to its pre-operation value.
  Tolerance: Exact equality; zero cross-user side effects allowed.
smallest_plausible_counterexample: >
  (Hypothetical) U1 logs in with DeviceId = "shared-tv" -> session S1 active, TranscodingInfo set.
  U2 logs in with DeviceId = "shared-tv" -> session S2 active (distinct session key).
  U2 calls POST /Sessions/Logout -> SessionManager.Logout(deviceU2) queries
  `Sessions.Where(i => string.Equals(i.DeviceId, device.DeviceId, StringComparison.OrdinalIgnoreCase))`
  without checking `i.UserId == device.UserId` -> calls ReportSessionEnded(S1.Id) and terminates
  U1's session.
positive_control: >
  Run the check against a SessionManager whose Logout filters solely by DeviceId (current behavior)
  or whose ClearTranscodingInfo picks Sessions.FirstOrDefault(i => i.DeviceId == deviceId); oracle
  must flag S1 termination / TranscodingInfo erasure.
negative_control: >
  U1 and U2 use distinct DeviceIds ("tv-1" and "tv-2") and U2 logs out; S2 ends, S1 remains active
  with intact TranscodingInfo and SyncPlay membership; oracle must accept. Also when U1 logs out
  its own Device token, S1 ends (verified by separate same-user control).
disconfirming_test: >
  Test whether U1's session survives when U2 calls Logout(deviceU2) with the same DeviceId and
  different Client name, and whether U1's TranscodingInfo survives when U2 reports DirectPlay
  playback on the same DeviceId while S1 appears earlier in Sessions (ordered by LastActivityDate).
exclusion_criteria: >
  Exclude administrative actions explicitly targeting U1 (e.g., admin revoking U1's tokens via
  RevokeUserTokens(U1.Id, ...)) and exclude U1 logging out or re-authenticating its own account.
reproduction: >
  Construct SessionManager with mock IDeviceManager holding Device records for U1 and U2 on the
  same DeviceId; call LogSessionActivity for U1 and U2, optionally join U1 to SyncPlayManager and
  attach TranscodingInfo to S1, then invoke sessionManager.Logout(u2Device.AccessToken) or
  OnPlaybackStart(S2) and inspect Sessions, SessionEnded events, and S1.TranscodingInfo.
stateful_sequence:
  initial_model: >
    activeSessions = {}, userDevices = {}, transcodingBySession = {}, syncPlayActive = {}.
  guarded_transitions:
    - "Login(u, client, deviceId): creates token t for (u, deviceId), revokes prior tokens/sessions belonging ONLY to (u, deviceId), adds session s(u, client, deviceId)"
    - "SetTranscoding(s, info): guard s in activeSessions -> transcodingBySession[s] = info"
    - "Logout(u, token): guard token belongs to u -> removes ONLY sessions whose (UserId, DeviceId) matches token's (UserId, DeviceId); all sessions of u' != u unchanged"
    - "PlaybackStartOrStop(s, DirectPlay): guard s in activeSessions -> clears transcoding ONLY for s, never for s' != s"
  reset: "Dispose SessionManager and SyncPlayManager and reset mock IDeviceManager store between trials."
  first_observation_point: "After every Login, Logout, and PlaybackStartOrStop transition."
results: []
review: pending
```

---

## `RESEARCHER-04-P03` — Live Stream Consumer Reference-Counting Conservation Across Session Lifecycle, Idle Timeout, Logout & Direct Close

```yaml
id: RESEARCHER-04-P03
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time & collaborative workflows (Playback reporting, session teardown & Live TV stream sharing)
source_evidence:
  - Emby.Server.Implementations/Session/SessionManager.cs (CloseIfNeededAsync L308-322, CloseLiveStreamIfNeededAsync L325-362, ReportSessionEnded L365-378, CheckForIdlePlayback L639-676, OnPlaybackStart L794-797, OnPlaybackStopped L1073-1085 & L1151-1154)
  - Emby.Server.Implementations/Library/MediaSourceManager.cs (OpenLiveStreamInternal L645-708, CloseLiveStream L1007-1029)
  - Jellyfin.Api/Controllers/MediaInfoController.cs (OpenLiveStream L270-308, CloseLiveStream L317-321)
  - src/Jellyfin.LiveTv/DefaultLiveTvService.cs (GetChannelStreamWithDirectStreamProvider L433-478)
  - src/Jellyfin.LiveTv/TunerHosts/SharedHttpStream.cs (SharedHttpStream)
expectation: >
  Given one or more live-stream consumers (authenticated playback sessions and/or DVR recordings)
  using a MediaSourceManager live stream L (exclusive or shared with EnableStreamSharing == true):
  (1) Conservation / No Leak: Every playback session that starts playing L and subsequently exits
  via normal OnPlaybackStopped, negative-PositionTicks OnPlaybackStopped, WebSocket disconnect
  (CloseIfNeededAsync), explicit Logout (ReportSessionEnded), or idle playback reaping
  (CheckForIdlePlayback) must decrement L.ConsumerCount by exactly 1 within the idle/close bound,
  so when all consumers have ended, L is closed (liveStream.Close() invoked once) and removed from
  MediaSourceManager._openStreams.
  (2) No Premature Over-Decrement on Shared Streams: When N >= 2 consumers share L (e.g., Client A
  plus Client B or an active DVR recording), a single consumer C ending playback via any
  combination of POST /LiveStreams/Close, POST /Sessions/Playing/Stopped, and/or WebSocket
  disconnect must decrement L.ConsumerCount by at most 1 (never closing L while another consumer
  remains active).
basis: inferred
alternative: >
  Clients might be expected not to call both POST /LiveStreams/Close and
  POST /Sessions/Playing/Stopped with LiveStreamId, or POST /LiveStreams/Close might be treated as
  an unconditional low-level override. However, SessionManager already maintains
  `_activeLiveStreamSessions` specifically to deduplicate session/playSession closes (L325-362)
  and SessionManager.OnPlaybackStopped L1076 explicitly comments "Ensure live stream is cleaned up
  before throwing, to prevent tuner resource leaks" — establishing tuner/stream conservation as an
  intended invariant across abnormal session termination paths.
priority_and_reason: >
  Critical — live TV tuners are scarce hardware or IPTV-provider slots (typically 1-4). Leaking
  ConsumerCount on idle timeout or logout permanently exhausts tuners until server restart, while
  double-decrementing a shared stream aborts an unrelated viewer's live TV or corrupts an in-flight
  DVR recording on the same channel.
preconditions: >
  Real MediaSourceManager wired to SessionManager and a disposable in-memory IMediaSourceProvider
  yielding a trackable ILiveStream with EnableStreamSharing = true (and a second fixture with
  EnableStreamSharing = false), tracking Open count, ConsumerCount, and Close() invocations.
generator: >
  Generate multi-consumer histories over 1..3 consumers (sessions S1, S2 and optional DVR consumer
  R) opening the same shared channel (or distinct exclusive channels), reporting OnPlaybackStart
  with LiveStreamId and PlaySessionId, and terminating via varied paths:
  {NormalStop, NegativeTicksStop, IdleReap(CheckForIdlePlayback), WebSocketDisconnect,
  Logout(ReportSessionEnded), DirectCloseEndpoint(POST /LiveStreams/Close) followed by NormalStop
  or Disconnect, DuplicateStop}.
input_partitions:
  - "Single session opens live stream -> goes idle (>5 min without check-in) -> CheckForIdlePlayback fires"
  - "Single session opens live stream -> POST /Sessions/Logout -> ReportSessionEnded fires"
  - "Two shared consumers (Session A + DVR Recording, ConsumerCount == 2) -> Session A calls POST /LiveStreams/Close AND POST /Sessions/Playing/Stopped (with LiveStreamId)"
  - "Two shared consumers (Session A + Session B) -> Session A disconnects WebSocket after calling POST /LiveStreams/Close"
  - "Single session calls OnPlaybackStopped with negative PositionTicks (control: must still close once)"
  - "Single session disconnects WebSocket cleanly without OnPlaybackStopped (CloseIfNeededAsync control)"
trigger_evidence: >
  Each OpenLiveStreamInternal call returned a non-empty LiveStreamId present in
  MediaSourceManager.GetLiveStreamInfo(id), ConsumerCount matched active consumer count before
  termination, and the chosen termination path (idle reap, logout, direct close + stop, or
  disconnect) executed on that session.
oracle: >
  Observation point: MediaSourceManager.GetLiveStreamInfo(liveStreamId) (non-null and
  ConsumerCount) and the fake ILiveStream's Close() call count after each step and after all
  consumers terminate.
  Independent rule:
  - Let A(t) be the ground-truth count of active (non-terminated) consumers of stream L in the
    reference model.
  - After every consumer termination sequence settles:
    * If A(t) > 0: GetLiveStreamInfo(L) MUST be non-null, ConsumerCount MUST equal A(t), and
      Close() call count MUST be 0.
    * If A(t) == 0: GetLiveStreamInfo(L) MUST be null and Close() call count MUST be exactly 1.
  Tolerance: Zero ConsumerCount drift; Close() count in {0 (while A > 0), 1 (once A == 0)}.
smallest_plausible_counterexample: >
  (Hypothetical) Two minimal witnesses:
  (a) Leak on idle reap: Session A opens live stream L (ConsumerCount = 1), calls OnPlaybackStart
      with LiveStreamId = L, goes idle > 5 min. CheckForIdlePlayback builds PlaybackStopInfo
      without setting LiveStreamId; OnPlaybackStopped clears session.PlayState without closing L.
      A(t) == 0, yet GetLiveStreamInfo(L) != null and ConsumerCount == 1 (tuner leaked forever).
  (b) Premature close of shared stream: Session A and DVR R both open shared stream L
      (ConsumerCount = 2). Session A calls POST /LiveStreams/Close (ConsumerCount -> 1, bypassing
      SessionManager._activeLiveStreamSessions), then calls POST /Sessions/Playing/Stopped with
      LiveStreamId = L -> SessionManager.CloseLiveStreamIfNeededAsync calls CloseLiveStream(L) a
      second time -> ConsumerCount -> 0 -> liveStream.Close() kills active DVR recording R.
positive_control: >
  Omit CloseLiveStream from a test consumer teardown (leak) OR call MediaSourceManager.CloseLiveStream
  twice for one consumer on a 2-consumer shared stream; oracle must detect ConsumerCount != A(t)
  and unexpected Close() count.
negative_control: >
  Two sessions open shared stream L (ConsumerCount = 2); Session A calls OnPlaybackStopped once
  (ConsumerCount -> 1, Close() == 0); Session B disconnects via CloseIfNeededAsync (ConsumerCount -> 0,
  Close() == 1, GetLiveStreamInfo(L) == null); oracle must accept.
disconfirming_test: >
  Compare live stream cleanup across all four session-exit paths on identical fixtures:
  (1) OnPlaybackStopped(LiveStreamId = L), (2) CloseIfNeededAsync, (3) ReportSessionEnded / Logout,
  and (4) CheckForIdlePlayback; verify whether (3) and (4) leave L open while (1) and (2) close it.
exclusion_criteria: >
  Exclude upstream tuner/HTTP stream crashes (EOF from origin server) where the origin itself
  closes the stream rather than consumer teardown, unless explicitly testing fault injection.
reproduction: >
  Wire MediaSourceManager + SessionManager with a deterministic fake ILiveStream provider; run
  the generated sequence (invoking CheckForIdlePlayback directly as in IdlePlaybackTests or using
  accelerated clock) and assert GetLiveStreamInfo(L)?.ConsumerCount and fakeStream.CloseCount.
stateful_sequence:
  initial_model: >
    activeConsumers[L] = {}, liveStreamOpen[L] = false, closeCount[L] = 0.
  guarded_transitions:
    - "OpenAndStart(consumer c, stream L): guard c not in activeConsumers[L] -> activeConsumers[L] += {c}, liveStreamOpen[L] = true"
    - "Terminate(consumer c, mode in {Stop, NegTicksStop, IdleReap, Disconnect, Logout, DirectCloseThenStop}): guard c in activeConsumers[L] -> activeConsumers[L] -= {c}; if activeConsumers[L] empty then liveStreamOpen[L] = false, closeCount[L] = 1"
  reset: "Dispose SessionManager and MediaSourceManager and create fresh fake ILiveStream instances."
  first_observation_point: "Immediately after each OpenAndStart and Terminate action completes."
bounded_progress:
  clock: "Server UTC clock (DateTime.UtcNow) driving SessionManager.CheckForIdlePlayback (or direct invocation of CheckForIdlePlayback after advancing LastPlaybackCheckIn past 5 minutes)."
  start: "LastPlaybackCheckIn timestamp of the last non-automated progress report from the stalled session."
  deadline: "Idle threshold (5 min) + one CheckForIdlePlayback sweep interval (5 min) = 10 min in live runs (immediate upon callback invocation in deterministic harness)."
  cancellation: "Any fresh non-automated OnPlaybackProgress or explicit OnPlaybackStopped from the session cancels the idle-reap expectation."
  timeout_verdict: "If the session has been reaped (NowPlayingItem == null) OR deadline elapsed without check-in, yet GetLiveStreamInfo(L) remains non-null with leaked ConsumerCount, classify as VIOLATION (tuner leak)."
results: []
review: pending
```

---

## `RESEARCHER-04-P04` — Scheduled Task Queue Preservation & Single-Flight Mutual Exclusion

```yaml
id: RESEARCHER-04-P04
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time & collaborative workflows (Scheduled Tasks orchestration & concurrency)
source_evidence:
  - Emby.Server.Implementations/ScheduledTasks/TaskManager.cs (CancelIfRunningAndQueue L52-65, QueueScheduledTask L157-172, OnTaskCompleted L227-232, ExecuteQueuedTasks L238-261)
  - Emby.Server.Implementations/ScheduledTasks/ScheduledTaskWorker.cs (State L151-162, Execute L284-299, ExecuteInternal L301-356, Triggers setter L199-214)
  - Jellyfin.Api/Controllers/ScheduledTasksController.cs (StartTask L101-116, UpdateTask L144-160)
expectation: >
  Given a TaskManager managing two or more distinct scheduled tasks (e.g., TaskA and TaskB):
  (1) Queued Re-Run Preservation: Whenever TaskB is queued via QueueScheduledTask<TaskB> or
  CancelIfRunningAndQueue<TaskB> while TaskB is Running or Cancelling, TaskB MUST execute at least
  one new run starting strictly after its in-flight execution finishes — even if one or more
  unrelated tasks TaskA != TaskB complete while TaskB is still running.
  (2) Single-Flight Mutual Exclusion: For any single ScheduledTaskWorker T, concurrent calls to
  TaskManager.QueueScheduledTask(T), TaskManager.Execute<T>(), or ScheduledTasksController.StartTask
  MUST NEVER allow two overlapping invocations of T.ExecuteAsync to run concurrently, and MUST NOT
  corrupt T.State or leave unobserved background exceptions.
  (3) Atomic Trigger Validation: Updating T.Triggers with an invalid TaskTriggerInfo (e.g.,
  DailyTrigger with null TimeOfDayTicks) MUST NOT overwrite the persisted on-disk trigger file
  before throwing ArgumentException.
basis: inferred
alternative: >
  A developer might assume _taskQueue deduplicates repeated requests for the same task while
  running (coalescing N queued calls for TaskB into 1 follow-up run — which IS legitimate and
  permitted by our oracle). However, silently dropping a queued TaskB to 0 follow-up runs merely
  because an unrelated TaskA finished first cannot be legitimate — it breaks callers like
  CancelIfRunningAndQueue and QueueScheduledTask that rely on a fresh post-change scan running.
priority_and_reason: >
  High — in production Jellyfin, library scans (RefreshMediaLibraryTask), guide refreshes
  (RefreshGuideScheduledTask), and metadata tasks are frequently queued while already running.
  Because ExecuteQueuedTasks() drains the entire shared _taskQueue whenever ANY task completes and
  discards every still-running entry, any quick background task (e.g., DeleteCacheFileTask or
  CleanActivityLogTask) completing during a library scan silently drops queued scans forever.
preconditions: >
  Fresh TaskManager with a temp IApplicationPaths directory and 2+ instrumented fake IScheduledTask
  implementations (TaskA, TaskB) whose ExecuteAsync blocks on controllable TaskCompletionSources
  and records atomic enter/exit counts, max concurrent in-flight count, and execution timestamps.
generator: >
  Generate interleaved schedules over {Start(TaskA), Start(TaskB), Queue(TaskB),
  CancelIfRunningAndQueue(TaskB), Complete(TaskA), Complete(TaskB), ConcurrentStartBurst(TaskA, k=2..5),
  UpdateTriggers(TaskA, valid|invalid)}.
input_partitions:
  - "TaskA running + TaskB running -> QueueScheduledTask<TaskB>() -> TaskA completes -> TaskB completes"
  - "TaskA running + TaskB running -> CancelIfRunningAndQueue<TaskB>() (TaskB takes >0ms to observe cancellation) -> TaskA completes -> TaskB finishes cancelling"
  - "TaskA idle -> 2..5 concurrent threads call QueueScheduledTask<TaskA>() or Execute(workerA, options) simultaneously at a barrier"
  - "TaskB running -> QueueScheduledTask<TaskB>() called 3 times -> TaskB completes (no TaskA interference; coalescing to 1 follow-up run is allowed)"
  - "Update TaskA.Triggers with a DailyTrigger missing TimeOfDayTicks -> reload triggers from disk"
trigger_evidence: >
  For (1): TaskB was in Running/Cancelling state when QueueScheduledTask<TaskB> returned, TaskA
  completed while TaskB was still Running/Cancelling, and TaskB's first run subsequently finished.
  For (2): Two or more concurrent trigger calls entered TaskManager/ScheduledTaskWorker from Idle
  within an overlapping wall-clock interval.
  For (3): Triggers setter threw ArgumentException on invalid input.
oracle: >
  Observation point: Instrumented task enter/exit counters, atomic max-concurrency gauge,
  TaskCompleted event stream, and on-disk trigger JSON file in ApplicationPaths.ConfigurationDirectoryPath.
  Independent rule:
  - For (1): After TaskB's first execution completes, TaskB.EnterCount MUST reach >= 2 (i.e., the
    queued follow-up run starts) within a short bound (e.g., 2 seconds in-process).
  - For (2): For every task T, T.MaxConcurrentExecutions MUST equal 1, and TaskScheduler.UnobservedTaskException
    MUST NOT record an InvalidOperationException("Cannot execute a Task that is already running")
    from QueueScheduledTask/StartTask.
  - For (3): After a rejected Triggers update, the on-disk `{Id}.js` file MUST remain unchanged
    (or absent if previously absent) and load cleanly on a fresh ScheduledTaskWorker.
  Tolerance: Zero dropped queued tasks; MaxConcurrentExecutions strictly <= 1.
smallest_plausible_counterexample: >
  (Hypothetical)
  1. Start TaskA (blocks on tcsA) and Start TaskB (blocks on tcsB). Both are Running.
  2. Call taskManager.QueueScheduledTask<TaskB>() -> enqueues (TaskB, options) into _taskQueue.
  3. Complete tcsA -> TaskA finishes -> TaskManager.OnTaskCompleted calls ExecuteQueuedTasks().
  4. ExecuteQueuedTasks dequeues (TaskB, options), sees TaskB.State == Running (not Idle), and
     discards it without re-enqueuing.
  5. Complete tcsB -> TaskB finishes -> ExecuteQueuedTasks finds _taskQueue empty -> TaskB's
     queued run NEVER executes (EnterCount remains 1 instead of 2).
positive_control: >
  Drop queued items in ExecuteQueuedTasks when State != Idle (current code) or remove locking in
  ExecuteInternal; oracle must fail with EnterCount == 1 (missed follow-up) or
  MaxConcurrentExecutions > 1.
negative_control: >
  TaskB is running (TaskA is Idle), QueueScheduledTask<TaskB>() is called once, TaskB completes ->
  ExecuteQueuedTasks dequeues TaskB when TaskB.State == Idle and starts run #2 (EnterCount == 2,
  MaxConcurrentExecutions == 1); oracle must accept.
disconfirming_test: >
  Run the exact 5-step TaskA+TaskB interleaving against TaskManager with deterministic TCS gates
  (no timing flakiness); also run a 4-thread barrier burst on TaskManager.QueueScheduledTask<TaskA>
  from Idle and check MaxConcurrentExecutions and unobserved task exceptions.
exclusion_criteria: >
  Exclude multiple queued requests for the SAME task coalescing into a single follow-up execution
  (coalescing is explicitly allowed by ExecuteQueuedTasks's deduplication logic). Exclude tasks
  disabled via IConfigurableScheduledTask.IsEnabled == false when triggered by a timer trigger.
reproduction: >
  Instantiate TaskManager with temp IApplicationPaths and two TCS-gated IScheduledTask fakes;
  drive the deterministic barrier/TCS ordering above and inspect EnterCount, MaxConcurrentExecutions,
  and saved trigger file contents.
stateful_sequence:
  initial_model: >
    state[T] = Idle, queued[T] = false, runsCompleted[T] = 0 for each task T in {TaskA, TaskB}.
  guarded_transitions:
    - "Queue(T): if state[T] == Idle -> state[T] = Running; else queued[T] = true"
    - "Finish(T): guard state[T] == Running -> runsCompleted[T]++, if queued[T] then queued[T] = false, state[T] = Running else state[T] = Idle (queued[U] for U != T MUST be preserved)"
  reset: "Dispose TaskManager, cancel/complete all TCS gates, delete temp ApplicationPaths directory."
  first_observation_point: "After each Queue, Finish, and CancelIfRunningAndQueue transition settles."
schedule_variation:
  permitted_outcomes: >
    For a concurrent burst of k calls to QueueScheduledTask<T> from Idle, permitted outcomes are:
    (a) 1 execution (if all k coalesce while Idle/starting) or (b) 2 serial executions (1 immediate
    + 1 coalesced follow-up if later callers saw Running). Overlapping executions (MaxConcurrent > 1)
    or unhandled/unobserved InvalidOperationException are NEVER permitted.
  overlap_witness: >
    Thread timestamps/barrier release showing >= 2 calls entered QueueScheduledTask/StartTask
    before the first call set CurrentCancellationTokenSource, or TaskA.OnTaskCompleted ran while
    TaskB was mid-execution and queued[TaskB] == true.
  replay_conditions: >
    Deterministic TCS/Barrier synchronization makes the TaskA-completes-during-TaskB schedule 100%
    reproducible; for the ExecuteInternal race, use single-vCPU schedule exploration (e.g., RewindVM)
    or repeated barrier-synchronized bursts (N = 200 trials).
results: []
review: pending
```

---

## `RESEARCHER-04-P05` — Real-Time Authorization & Redaction Parity Across HTTP and WebSocket Streams

```yaml
id: RESEARCHER-04-P05
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time & collaborative workflows (WebSocket event authorization & read-only session views)
source_evidence:
  - Jellyfin.Api/Controllers/ScheduledTasksController.cs (class-level [Authorize(Policy = Policies.RequiresElevation)] L15)
  - Jellyfin.Api/WebSocketListeners/ScheduledTasksWebSocketListener.cs (no Start override checking PermissionKind.IsAdministrator L16-89)
  - Jellyfin.Api/WebSocketListeners/ActivityLogWebSocketListener.cs (Start override enforcing PermissionKind.IsAdministrator L70-79)
  - Jellyfin.Api/WebSocketListeners/SessionInfoWebSocketListener.cs (GetDataToSendForConnection L67-82, Start L101-110)
  - Emby.Server.Implementations/Session/SessionManager.cs (GetSessions L2081-2180, in-place mutation r.TranscodingInfo.HardwareAccelerationType = HardwareAccelerationType.none at L2167, ToSessionInfoDto L1309-1342)
expectation: >
  Given an authenticated non-admin user U_std and an authenticated admin user U_admin:
  (1) Admin-Only Stream Parity: Because ScheduledTasks endpoints require Policies.RequiresElevation
  (administrator) over HTTP (and ActivityLogWebSocketListener enforces IsAdministrator over
  WebSocket), a WebSocket connection authenticated as U_std sending ScheduledTasksInfoStart MUST
  NOT receive ScheduledTasksInfo payloads (task lists, schedules, progress, or TaskResult error
  messages/stack traces).
  (2) Non-Mutating Redaction & Cross-Transport Consistency: When U_std queries GET /Sessions (or
  subscribes via SessionsStart over WebSocket) while any session has active TranscodingInfo with
  a non-none HardwareAccelerationType (e.g., HardwareAccelerationType.vaapi or nvenc):
  (a) U_std MUST NOT observe the real non-none HardwareAccelerationType over either HTTP or
  WebSocket, AND
  (b) U_std's read-only GET /Sessions call MUST NOT mutate server-side SessionInfo.TranscodingInfo
  so that a subsequent GET /Sessions or Sessions WebSocket push to U_admin loses the true
  HardwareAccelerationType.
basis: documented
alternative: >
  One might argue that WebSocket ScheduledTasksInfo was intentionally open to non-admins so clients
  could show library-scan progress; however, ScheduledTasksController explicitly restricts even
  read-only `GET /ScheduledTasks` to `Policies.RequiresElevation`, TaskInfo exposes internal
  `LongErrorMessage` stack traces and trigger schedules, and ActivityLogWebSocketListener explicitly
  enforces `IsAdministrator` on the same BasePeriodicWebSocketListener base class. For (2b), there
  is NO legitimate reason for a read-only GET /Sessions call by a non-admin to permanently corrupt
  an admin's TranscodingInfo view.
priority_and_reason: >
  High — (1) is an authorization bypass exposing admin-only scheduled task state, schedules, and
  server exception stack traces over WebSocket; (2) is a subtle cross-user read-mutates-state bug
  where a non-admin viewing their own session silently destroys live hardware-acceleration
  telemetry for administrators across both HTTP and WebSocket.
preconditions: >
  Running Jellyfin test server (or direct integration harness with SessionManager, TaskManager,
  ScheduledTasksWebSocketListener, SessionInfoWebSocketListener, and SessionController) with two
  users: U_admin (IsAdministrator = true) and U_std (IsAdministrator = false), plus an active
  session for U_std having TranscodingInfo { HardwareAccelerationType = HardwareAccelerationType.vaapi }.
generator: >
  Generate pairs of (HTTP request, WebSocket subscription) for U_std and U_admin across
  HardwareAccelerationType enum values != none (vaapi, nvenc, qsv, videotoolbox, amf, etc.),
  interleaving U_std GET /Sessions, U_admin GET /Sessions, U_std SessionsStart, U_admin
  SessionsStart, U_std ScheduledTasksInfoStart, and a scheduled task start/completion event.
input_partitions:
  - "U_std connects via WebSocket, sends ScheduledTasksInfoStart ('0,1000'), a scheduled task executes/completes"
  - "U_std has active TranscodingInfo(vaapi) -> U_admin GET /Sessions (before) -> U_std GET /Sessions -> U_admin GET /Sessions (after)"
  - "U_std has active TranscodingInfo(nvenc) -> U_std subscribes to SessionsStart -> playback progress event fires"
  - "U_admin control: U_admin sends ScheduledTasksInfoStart ('0,1000'), a scheduled task executes/completes"
  - "API-key control: API key sends ScheduledTasksInfoStart and GET /Sessions (must see full data)"
trigger_evidence: >
  For (1): U_std's WebSocket upgrade succeeded, ScheduledTasksInfoStart was delivered to
  ScheduledTasksWebSocketListener.ProcessMessageAsync, and TaskManager fired TaskExecuting /
  TaskCompleted while U_std's socket remained open.
  For (2): U_admin's pre-check GET /Sessions confirmed HardwareAccelerationType == H != none,
  U_std's GET /Sessions returned 200 OK containing U_std's session, and U_admin's post-check
  GET /Sessions returned 200 OK containing the same session.
oracle: >
  Observation point: Inbound WebSocket frames received on U_std's and U_admin's client sockets,
  plus HTTP 200 JSON bodies returned by GET /Sessions for U_std and U_admin.
  Independent rule:
  - (1) U_std's WebSocket MUST receive 0 frames with MessageType == ScheduledTasksInfo while
    U_admin's WebSocket (control) receives >= 1 ScheduledTasksInfo frame for the same task event.
  - (2a) Every SessionInfoDto returned to U_std (HTTP or WebSocket) MUST have
    TranscodingInfo.HardwareAccelerationType == HardwareAccelerationType.none (or null TranscodingInfo).
  - (2b) U_admin's post-check GET /Sessions (and WebSocket Sessions frame) MUST still report
    TranscodingInfo.HardwareAccelerationType == H (unchanged from pre-check).
  Tolerance: Exact match on MessageType count and HardwareAccelerationType enum value.
smallest_plausible_counterexample: >
  (Hypothetical) Two minimal witnesses:
  (a) U_std connects to `/socket`, sends `{"MessageType":"ScheduledTasksInfoStart","Data":"0,100"}`;
      admin triggers any scheduled task -> U_std receives a `ScheduledTasksInfo` WebSocket frame
      containing all non-hidden tasks and `LastExecutionResult.LongErrorMessage`.
  (b) U_std's session has `TranscodingInfo.HardwareAccelerationType = vaapi`.
      1. U_admin calls `GET /Sessions` -> sees `vaapi`.
      2. U_std calls `GET /Sessions` -> `SessionManager.GetSessions` executes
         `r.TranscodingInfo.HardwareAccelerationType = HardwareAccelerationType.none;` in-place.
      3. U_admin calls `GET /Sessions` again -> now sees `none` instead of `vaapi`.
positive_control: >
  Query GET /Sessions with U_std against current SessionManager.GetSessions (which mutates
  r.TranscodingInfo in place) or subscribe U_std to ScheduledTasksWebSocketListener without an
  admin check; oracle must flag both violations.
negative_control: >
  ActivityLogWebSocketListener rejects U_std with AuthenticationException (0 ActivityLogEntry frames
  delivered to U_std while U_admin receives frames); and repeated U_admin GET /Sessions calls
  preserve HardwareAccelerationType == vaapi; oracle must accept.
disconfirming_test: >
  Execute the 3-request sequence (Admin GET -> Non-Admin GET -> Admin GET) on a live session with
  TranscodingInfo.HardwareAccelerationType = vaapi, and compare with Non-Admin WebSocket
  SessionsStart + ScheduledTasksInfoStart under a real non-admin token.
exclusion_criteria: >
  Exclude sessions whose TranscodingInfo is legitimately cleared by playback stop or switch to
  DirectPlay between the pre-check and post-check; keep the session actively transcoding during
  the test window.
reproduction: >
  Use JellyfinApplicationFactory (as in WebSocketTests) or direct SessionManager +
  ScheduledTasksWebSocketListener + SessionInfoWebSocketListener unit harness with U_admin and
  U_std tokens; execute the exact HTTP and WebSocket frames above and record received DTOs.
results: []
review: pending
```

---

## `RESEARCHER-04-P06` — WebSocket Concurrent Send Safety, Subscription Cleanup & Lock-Safe Async Teardown

```yaml
id: RESEARCHER-04-P06
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time & collaborative workflows (WebSocket transport reliability, concurrency & lifecycle)
source_evidence:
  - Emby.Server.Implementations/Session/WebSocketController.cs (OnConnectionClosed L78-96, SendMessage L99-128, DisposeAsync L159-185 awaiting socket.DisposeAsync().ConfigureAwait(false) inside ReaderWriterLockSlim.EnterWriteLock)
  - Emby.Server.Implementations/HttpServer/WebSocketConnection.cs (SendAsync L95-107 unsynchronized _socket.SendAsync, ReceiveAsync L110-189)
  - MediaBrowser.Controller/Net/BasePeriodicWebSocketListener.cs (Start L122-143 allowing duplicate connection entries, HandleMessages L150-198 concurrent Task.WhenAll without pruning closed sockets, Stop L247-259 removing only FirstOrDefault)
  - Emby.Server.Implementations/Session/SessionWebSocketListener.cs (KeepAliveSockets L201-267)
expectation: >
  Given an active authenticated WebSocket connection W attached to a SessionInfo's
  WebSocketController and subscribed to one or more BasePeriodicWebSocketListener streams:
  (1) Lock-Safe Async Disposal: Disposing the session or WebSocketController asynchronously
  (`await controller.DisposeAsync()`) while W is open (causing `socket.DisposeAsync()` to yield
  asynchronously across threads) MUST complete without throwing `SynchronizationLockException` and
  must cleanly release its lock and dispose W.
  (2) Concurrent Outbound Send Serialization: Concurrent outbound messages to W from independent
  producers (e.g., SyncPlay commands, ForceKeepAlive, KeepAlive replies, and periodic listener
  pushes — including after a client sends duplicate `SessionsStart` messages) MUST NEVER violate
  the underlying .NET `WebSocket` single-concurrent-`SendAsync` contract (`InvalidOperationException`)
  or prematurely abort an open connection.
  (3) Subscription Idempotency & Disconnect Cleanup: Sending `StartType` multiple times on W and
  then sending one `StopType` (or abruptly disconnecting W without `StopType`) MUST stop all
  transmissions to W and leave zero retained/leaked entries for W in
  `BasePeriodicWebSocketListener._activeConnections` after close/stop settles.
basis: documented
alternative: >
  A strict protocol reading might say well-behaved clients never send duplicate `SessionsStart`
  messages without an intervening `SessionsStop`, and always send `SessionsStop` before closing.
  However, (a) network disconnects and browser tab closures routinely drop WebSockets without
  sending `SessionsStop`, (b) concurrent sends happen during normal operation even for single
  well-behaved subscriptions (e.g., `KeepAlive` reply + `SessionInfoWebSocketListener` push +
  `SyncPlayCommand` firing simultaneously), and (c) `WebSocketController.DisposeAsync()` is invoked
  on every normal session end and server shutdown (`SessionManager.OnSessionEnded` /
  `OnApplicationStopping`).
priority_and_reason: >
  Critical — `await ... ConfigureAwait(false)` inside `ReaderWriterLockSlim.EnterWriteLock()` in
  `WebSocketController.DisposeAsync()` throws `SynchronizationLockException` on thread switches and
  permanently leaks the write lock; unsynchronized `WebSocketConnection.SendAsync` aborts live
  clients under bursty real-time traffic (SyncPlay + session updates + keep-alives); and unpruned
  disconnected sockets in `BasePeriodicWebSocketListener._activeConnections` cause unbounded memory
  and `CancellationTokenSource` leaks on long-running servers.
preconditions: >
  Instrumented `WebSocketConnection` wrapping a realistic `System.Net.WebSockets.WebSocket` (or a
  strict checking `WebSocket` test double that enforces .NET's real single-concurrent-`SendAsync`
  invariant and yields on `CloseOutputAsync` onto a thread-pool thread), wired to
  `WebSocketController` and a concrete `BasePeriodicWebSocketListener` subclass.
generator: >
  Generate concurrent traffic and lifecycle scenarios over:
  - Async disposal of `WebSocketController` when `socket.CloseOutputAsync` suspends and resumes on
    a different thread-pool thread;
  - Concurrent `SendAsync` bursts from 2..4 tasks (SyncPlay + Sessions + ScheduledTasks + KeepAlive);
  - Repeated `StartType` (k = 1..5 times) followed by single `StopType` or abrupt disconnect
    (10..100 connect/subscribe/abrupt-disconnect cycles).
input_partitions:
  - "WebSocketController.DisposeAsync() with an open WebSocket whose CloseOutputAsync completes asynchronously on a ThreadPool thread"
  - "WebSocketController.DisposeAsync() racing with OnConnectionClosed event on the same socket"
  - "Single open WebSocketConnection receiving concurrent SendAsync calls from SyncPlay + SessionInfoWebSocketListener + KeepAlive"
  - "Client sends SessionsStart twice on W, then triggers a session event, then sends SessionsStop once"
  - "50 clients connect, send SessionsStart, then abruptly close WebSocket without SessionsStop"
trigger_evidence: >
  For (1): Pre-await and post-await `Environment.CurrentManagedThreadId` inside
  `WebSocketController.DisposeAsync` differed (confirming an actual thread hop while holding the
  write lock).
  For (2): At least two producers invoked `WebSocketConnection.SendAsync` with overlapping live
  intervals before the first underlying `_socket.SendAsync` completed.
  For (3): All N client sockets transitioned to `WebSocketState.Closed`/`Aborted` (or `StopType`
  was processed) and subsequent events were emitted.
oracle: >
  Observation point: Exception thrown by `DisposeAsync()`, lock state, concurrent-send overlap
  detector on the underlying `WebSocket.SendAsync`, client connection state (`State == Open` during
  valid bursts), and `_activeConnections` retained entry count after disconnect/stop.
  Independent rule:
  - (1) `await controller.DisposeAsync()` MUST complete cleanly with zero exceptions (specifically
    no `SynchronizationLockException`) and W must be disposed.
  - (2) Underlying `_socket.SendAsync` MUST observe max concurrency == 1 across all callers; all
    frames delivered to an open W must parse as valid UTF-8 JSON without aborting W.
  - (3) After one `StopType` or socket close, W receives 0 further messages and retained closed
    entries in `_activeConnections` MUST be 0 (not growing linearly with N disconnects).
  Tolerance: Zero `SynchronizationLockException`, zero concurrent-send violations, 0 retained closed
  entries after cleanup settles.
smallest_plausible_counterexample: >
  (Hypothetical) Three 1-step witnesses:
  (a) Add an open `WebSocketConnection` (whose `CloseOutputAsync` yields via `Task.Yield()` /
      `Task.Delay(1)` on a thread pool thread) to `WebSocketController`, then call
      `await controller.DisposeAsync()`. `ExitWriteLock()` runs on a different thread than
      `EnterWriteLock()` and throws `SynchronizationLockException`.
  (b) Two tasks concurrently call `connection.SendAsync(...)` on an open `WebSocketConnection` while
      the first `_socket.SendAsync` is still awaiting I/O -> underlying `WebSocket` throws
      `InvalidOperationException: There is already one outstanding 'SendAsync' call for this
      WebSocket instance` and transitions the socket to `Aborted`.
  (c) Connect 10 clients, each sends `SessionsStart` and closes the socket without `SessionsStop` ->
      `BasePeriodicWebSocketListener._activeConnections` still holds 10 dead entries forever.
positive_control: >
  Run against a `WebSocket` double that enforces .NET's real single-concurrent-`SendAsync` rule and
  switches threads during `CloseOutputAsync`; oracle must catch `SynchronizationLockException`,
  concurrent-send `InvalidOperationException`, and `_activeConnections.Count > 0`.
negative_control: >
  Single-threaded sequential `SendAsync` calls followed by explicit `StopType` and synchronous
  `Dispose()` on `WebSocketController`; oracle must accept (0 exceptions, max send concurrency 1,
  0 retained subscriptions).
intervention: >
  Inject controlled async I/O latency (5-20ms `Task.Delay` / network backpressure) on the
  underlying `WebSocket.SendAsync` and `CloseOutputAsync` to reliably force concurrent send overlap
  and thread-pool continuation hopping during `DisposeAsync`; pair with a matched zero-delay
  control run and record the observed overlap/thread-hop count.
disconfirming_test: >
  Run `await controller.DisposeAsync()` using a `WebSocket` whose `CloseOutputAsync` resumes on a
  dedicated thread-pool task (`Task.Run(() => Task.Delay(5))`), and run 2 concurrent `SendAsync`
  calls against a real Kestrel/TestServer `WebSocket` with backpressure.
exclusion_criteria: >
  Exclude normal `WebSocketException` / `OperationCanceledException` thrown when sending to a
  socket that was already closed by the remote peer prior to the send.
reproduction: >
  Construct `WebSocketController` and `WebSocketConnection` with the async-yielding `WebSocket`
  double (or real `WebSocketTests` TestServer client) and execute the disposal, concurrent-send,
  and disconnect-leak sequences above.
stateful_sequence:
  initial_model: >
    openSockets = {}, activeSubscriptions = {}, disposed = false.
  guarded_transitions:
    - "Connect(w): openSockets += {w}"
    - "Subscribe(w, listener): guard w in openSockets -> activeSubscriptions[listener] += {w} (set semantics, idempotent)"
    - "Unsubscribe(w, listener): activeSubscriptions[listener] -= {w}"
    - "Disconnect(w): guard w in openSockets -> openSockets -= {w}, remove w from all activeSubscriptions"
    - "DisposeControllerAsync(): disposed = true, openSockets = {}"
  reset: "Dispose all sockets, controllers, and listeners between trials."
  first_observation_point: "After every Subscribe, Unsubscribe, Disconnect, concurrent Send burst, and DisposeControllerAsync."
schedule_variation:
  permitted_outcomes: >
    Any serialization order of the concurrent outbound messages on W is permitted as long as each
    frame is intact, underlying `_socket.SendAsync` concurrency never exceeds 1, and W remains
    Open. For racing `OnConnectionClosed` + `DisposeAsync`, either order is permitted without
    throwing `SynchronizationLockException` or unhandled `ObjectDisposedException` on the ThreadPool.
  overlap_witness: >
    Logged `(startTick, endTick, threadId)` tuples proving two `SendAsync` calls overlapped at the
    `WebSocketConnection` boundary, and `enterThreadId != exitThreadId` during `DisposeAsync`.
  replay_conditions: >
    Deterministic `TaskCompletionSource` / `SemaphoreSlim` gates on `CloseOutputAsync` and first
    `SendAsync` guarantee deterministic thread switch and send overlap without timing flakiness;
    for `OnConnectionClosed` vs `DisposeAsync` race, use RewindVM or barrier-synchronized threads.
results: []
review: pending
```

---

## `RESEARCHER-04-P07` — DVR Recording Cancellation Non-Resurrection & `KeepUpTo` Failure-Retention Floor

```yaml
id: RESEARCHER-04-P07
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time & collaborative workflows (Live TV / DVR timer lifecycle & recording failure atomicity)
source_evidence:
  - src/Jellyfin.LiveTv/DefaultLiveTvService.cs (CancelSeriesTimerAsync L149-167, CancelTimerInternal L169-192, OnTimerManagerTimerFired L500-557, UpdateTimersForSeriesTimer L716-805)
  - src/Jellyfin.LiveTv/Recordings/RecordingsManager.cs (CancelRecording L295-302, RecordStream L304-430, OnStarted L349-362, catch(OperationCanceledException) L375-379, completion/add-or-update L413-420, EnforceKeepUpTo L653-736)
  - src/Jellyfin.LiveTv/IO/DirectRecorder.cs (RecordFromDirectStreamProvider L50-76, RecordFromMediaSource L84-110 — invokes onStarted() immediately after creating 0-byte file before copying any bytes)
  - src/Jellyfin.LiveTv/IO/EncodedRecorder.cs (RecordFromFile L122 — invokes onStarted() immediately after creating 0-byte file before ffmpeg produces output)
  - src/Jellyfin.LiveTv/Timers/TimerManager.cs (Delete, AddOrUpdate, TimerCallback)
expectation: >
  Given a DVR recording managed by DefaultLiveTvService, TimerManager, and RecordingsManager:
  (1) Cancellation Non-Resurrection & Pre-Start Abort: When a user cancels a timer T via
  CancelTimerAsync (or cancels its parent series timer via CancelSeriesTimerAsync) — either while T
  is actively recording OR during T's startup window after TimerFired while metadata/live-stream
  opening is still in progress — then once RecordStream finishes unwinding:
    (a) a standalone timer or series-cancelled timer MUST NOT exist in TimerManager (it must not be
        re-inserted with Status == Completed);
    (b) a single cancelled episode of a still-active series timer MUST remain in TimerManager with
        Status == RecordingStatus.Cancelled and IsManual == true (not overwritten to Completed);
    (c) a cancellation issued during the pre-start window (before OnStarted) MUST abort before
        recording media rather than ignoring cancellation and recording to completion.
  (2) KeepUpTo Retention Floor Under Recording Failure: When a series timer has KeepUpTo == K >= 1
  and K valid completed recording files already exist on disk/library, if a newly fired recording
  attempt fails before producing a valid non-empty recording (e.g., tuner error, immediate stream
  EOF / 0-byte file, or ffmpeg non-zero exit), the number of surviving valid completed recordings
  on disk MUST remain >= K (the server must not delete an existing good recording before the new
  recording has succeeded).
basis: inferred
alternative: >
  For (1), a developer might intentionally preserve the partial `.ts` file on disk when a user
  stops an active recording early so the user can still watch what was already captured. Even under
  that product choice, re-inserting a deleted standalone timer into `timers.json` as `Completed`,
  overwriting a manually cancelled series-episode timer's `Cancelled` status (and firing
  `PostProcessRecording` on a cancelled job), or failing to cancel a recording during stream open
  are unintended state corruptions. For (2), deleting old episodes before recording starts might be
  intended to free disk space upfront when disk is tight — but deleting the last good episode
  before confirming the stream even opens/produces bytes causes irreversible user data loss on any
  transient tuner failure.
priority_and_reason: >
  High — DVR recordings are unrepeatable live broadcasts. Violating (2) permanently deletes a user's
  previously recorded valid episode (`DeleteFileLocation = true`) whenever a live tuner glitches at
  start time, while violating (1) resurrects cancelled timers in `timers.json`, corrupts series
  timer cancellation tracking, and leaves uncancellable ghost recordings running when cancelled
  during stream startup.
preconditions: >
  Fresh DefaultLiveTvService, TimerManager, SeriesTimerManager, and RecordingsManager backed by a
  temporary recording directory, fake IMediaSourceManager/ILibraryManager/IProviderManager, and a
  controllable fake HTTP/direct stream that can either stream bytes, stall during OpenLiveStream,
  or fail with 0 bytes / IOException after opening.
generator: >
  Generate DVR lifecycle scenarios over:
  - Standalone timer vs series timer (with KeepUpTo in {1, 2, 3} and K pre-existing completed
    recordings on disk);
  - Cancellation timing: {BeforeStart_DuringMetadataFetch, BeforeStart_DuringOpenLiveStream,
    DuringActiveRecording_AfterBytesWritten, CancelSeriesTimer_DuringActiveRecording};
  - Stream outcome on non-cancelled runs: {SucceedWithBytes, FailImmediatelyZeroBytes,
    FailAfterOpeningWithHttpError}.
input_partitions:
  - "Standalone timer actively recording (>0 bytes written) -> CancelTimerAsync -> wait for RecordStream unwind"
  - "Series-episode timer actively recording (>0 bytes written) -> CancelTimerAsync -> wait for RecordStream unwind"
  - "Series-episode timer actively recording -> CancelSeriesTimerAsync -> wait for RecordStream unwind"
  - "TimerFired -> OpenLiveStreamInternal delayed 500ms -> CancelTimerAsync called at t = 100ms (before OnStarted)"
  - "Series timer with KeepUpTo = 2 and 2 existing valid completed recordings -> 3rd recording fires -> stream fails with 0 bytes / IOException after OnStarted"
  - "Control: Series timer with KeepUpTo = 2 and 2 existing recordings -> 3rd recording succeeds with >0 bytes -> oldest deleted, exactly 2 valid recordings remain"
trigger_evidence: >
  For (1): CancelTimerAsync / CancelSeriesTimerAsync returned, and RecordStream's task completed
  (with CancellationToken cancelled or pre-start cancellation recorded).
  For (2): The 3rd recording's OnStarted ran, the stream failed producing a 0-byte file that
  DeleteFileIfEmpty removed, and RecordStream reached its error/retry branch.
oracle: >
  Observation point: TimerManager.GetAll() (and persisted `timers.json`), RecordingsManager.GetActiveRecordingPath(id),
  and the set of non-empty `.ts` files present in the temp recording directory after RecordStream
  completes.
  Independent rule:
  - (1a) After standalone CancelTimerAsync or CancelSeriesTimerAsync unwinds, TimerManager.GetTimer(id)
    MUST be null and GetActiveRecordingPath(id) MUST be null.
  - (1b) After single-episode CancelTimerAsync on an active series timer unwinds,
    TimerManager.GetTimer(id).Status MUST remain RecordingStatus.Cancelled (NOT Completed).
  - (1c) After pre-start CancelTimerAsync during OpenLiveStream/FetchInternetMetadata, RecordStream
    MUST NOT transition to RecordingStatus.InProgress or write recording data; GetActiveRecordingPath(id)
    MUST remain null.
  - (2) After a failed/0-byte recording attempt under KeepUpTo == K with K pre-existing valid files,
    the count of pre-existing valid non-empty `.ts` files remaining on disk MUST still be K (zero
    existing valid recordings deleted).
  Tolerance: Exact status match; zero lost valid recordings on failure.
smallest_plausible_counterexample: >
  (Hypothetical) Two minimal witnesses:
  (a) Cancellation resurrection: Create standalone timer T; T fires and writes 4 KB via
      DirectRecorder. Call CancelTimerAsync(T.Id) -> DefaultLiveTvService deletes T from
      TimerManager and cancels CTS -> DirectRecorder throws OperationCanceledException ->
      RecordingsManager.RecordStream catches OperationCanceledException, sets
      `recordingStatus = Completed`, sees `File.Exists(recordingPath) == true`, sets
      `timer.Status = Completed`, and calls `_timerManager.AddOrUpdate(timer, false)` -> T is
      resurrected in TimerManager and `timers.json` as Completed.
  (b) KeepUpTo data loss: Series timer S has KeepUpTo = 1 and 1 valid recording `ep1.ts` on disk.
      Timer for `ep2` fires; DirectRecorder creates empty `ep2.ts` and calls `onStarted()` ->
      `EnforceKeepUpTo` deletes `ep1.ts` (`DeleteFileLocation = true`) -> stream immediately closes
      with 0 bytes -> `DeleteFileIfEmpty` deletes `ep2.ts` -> 0 recordings remain on disk.
positive_control: >
  Run the cancellation and 0-byte failure scenarios against current RecordingsManager.RecordStream
  (which sets Status = Completed in catch(OperationCanceledException) and runs EnforceKeepUpTo in
  OnStarted); oracle must catch timer resurrection and `ep1.ts` deletion.
negative_control: >
  Series timer S has KeepUpTo = 1 and `ep1.ts` on disk; `ep2` fires, records valid non-empty data
  to completion -> `ep2.ts` survives and `ep1.ts` is pruned (1 valid recording remains); and
  cancelling a future timer before TimerFired removes it cleanly from TimerManager; oracle must
  accept.
intervention: >
  Inject controlled failures into the fake live stream/tuner:
  (i) 500ms latency in OpenLiveStreamInternal to open the pre-start cancellation window;
  (ii) immediate EOF / IOException after DirectRecorder creates the output file (0 bytes copied) to
  trigger failed-recording retention;
  pair each with a matched clean-stream control run and record whether the fault hit before or
  after OnStarted.
disconfirming_test: >
  Verify in a temp-directory harness whether (a) `TimerManager.GetTimer(id)` becomes non-null with
  `Status == Completed` after `CancelTimerAsync` stops an active `DirectRecorder`, and (b)
  `File.Exists(ep1Path)` becomes `false` after `ep2` fails with 0 bytes under `KeepUpTo = 1`.
exclusion_criteria: >
  Exclude disk-full (ENOSPC) environments where the operator intentionally configured eager
  pre-deletion to reclaim space (note this trade-off in Open Product Questions), and exclude normal
  timer-duration expiration where the recording was NOT cancelled by the user.
reproduction: >
  Instantiate DefaultLiveTvService + TimerManager + SeriesTimerManager + RecordingsManager with a
  temp directory and fake IMediaSourceManager/IHttpClientFactory; trigger timer fire, apply the
  timed cancellation or 0-byte stream failure, await RecordStream completion, and inspect
  TimerManager.GetAll() and temp directory files.
stateful_sequence:
  initial_model: >
    timers = {}, activeRecordings = {}, validFilesOnDisk = {pre-existing K files for KeepUpTo}.
  guarded_transitions:
    - "FireTimer(t): guard t in timers and t.Status == New -> recording in Starting phase"
    - "CancelTimer(t): guard t in timers -> if standalone or seriesCancelled then timers -= {t} else timers[t].Status = Cancelled; any Starting/InProgress recording for t must abort without re-adding or marking t Completed"
    - "StreamFailZeroBytes(t): guard t in Starting/InProgress -> activeRecordings -= {t}; validFilesOnDisk unchanged (count >= K)"
    - "StreamCompleteWithBytes(t): guard t in InProgress and not cancelled -> validFilesOnDisk += {t.file}; prune oldest only if |validFilesOnDisk| > K"
  reset: "Dispose RecordingsManager, stop all timers in TimerManager, delete temp recording & data directories."
  first_observation_point: "Immediately after RecordStream finishes unwinding following CancelTimer, StreamFailZeroBytes, or StreamCompleteWithBytes."
results: []
review: pending
```

---

## Open Product Questions

1. **SyncPlay no-op requests during `Waiting` (`RESEARCHER-04-P01`)**: When a group is in `Waiting` and a client sends `NextItem` at the end of the queue (or an invalid `SetPlaylistItem` / access-denied `PlayGroupRequest`), should the server silently ignore the request while remaining in `Waiting` (preserving the active `GroupWaitDeadline`), or emit an explicit error/state update to the requester?
2. **SyncPlay `SetPlayQueue` out-of-range `StartPositionTicks`**: `Group.SetPlayQueue` stores `request.StartPositionTicks` unsanitized, whereas `ReadyGroupRequest` clamps client positions via `SanitizePositionTicks` to `[0, RunTimeTicks]`. Should `SetPlayQueue` reject or clamp negative / `> RunTimeTicks` start positions so clients are not trapped in a seek-correction loop until `GroupWaitTimeout`?
3. **SyncPlay deleted library item mid-queue**: `Group.SetPlayingItem`, `NextItemInQueue`, `PreviousItemInQueue`, and `RemoveFromPlayQueue` dereference `_libraryManager.GetItemById(...)` without a null check (`item.RunTimeTicks`). Should missing items be skipped automatically or transition the group to `Idle`?
4. **Live TV `POST /LiveStreams/Close` ownership & idempotency (`RESEARCHER-04-P03`)**: Should `POST /LiveStreams/Close` be scoped/deduplicated per `(sessionId, liveStreamId)` so a client cannot decrement a shared stream's `ConsumerCount` twice (or close another user's/DVR's stream), or is an admin override required?
5. **DVR early-stopped recording files (`RESEARCHER-04-P07`)**: When a user cancels an in-progress recording, should the partial `.ts` file be kept on disk (while keeping the timer deleted/`Cancelled` rather than `Completed`) or deleted, and should `PostProcessRecording` run on cancelled recordings?
6. **DVR `KeepUpTo` timing vs disk space (`RESEARCHER-04-P07`)**: Should `EnforceKeepUpTo` wait until the new recording completes successfully (prioritizing data safety against failed recordings) or run at recording start only after confirming non-zero media bytes (prioritizing disk-space reclamation)?
7. **Re-authentication at `MaxActiveSessions` limit**: In `SessionManager.AuthenticateNewSessionInternal`, `sessionsCount >= maxActiveSessions` is checked *before* `GetAuthorizationToken` logs out the user's existing session on the same `DeviceId`, preventing a user with `MaxActiveSessions == 1` from re-authenticating on their own already-active device. Is blocking same-device re-login intentional, or should existing sessions on the same `(UserId, DeviceId)` be excluded from the cap check?

---

## Coverage Gaps

The following areas within the real-time & collaborative perspective were inspected only partially or not promoted to full worksheets in this round and merit follow-up if budget allows:

- **SyncPlay `PlayQueueManager` shuffle/repeat edge cases**: Interaction of `SetShuffleMode`, `MovePlaylistItem`, `QueueNext`, `RemoveFromPlaylist`, and `Next()`/`Previous()` (including `RepeatOne` on an empty/no-playing-item queue and `Next()` checking `_sortedPlaylist.Count` while `GetPlaylistInternal()` returns `_shuffledPlaylist`).
- **SyncPlay `Group.CreateGroup` with active playback**: When `session.FullNowPlayingItem` is non-null but `session.NowPlayingQueue` is empty or does not contain `FullNowPlayingItem.Id`, `PlayQueue.SetPlayingItemById` sets `PlayingItemIndex = -1` while entering `WaitingGroupState`.
- **`SessionManager.CheckForInactiveSteams` null-dereference & concurrency**: `(DateTime.UtcNow - i.LastPausedDate).Value` inside an `async void` timer callback can throw an unhandled `InvalidOperationException` if `UpdateNowPlayingItem` concurrently clears `LastPausedDate` while `IsPaused` is still observed as `true`.
- **`SessionManager.AuthenticateNewSessionInternal` `MaxActiveSessions` TOCTOU race**: Unsynchronized check-then-add across concurrent logins for the same user on different devices can exceed `user.MaxActiveSessions`.
- **Scheduled task trigger scheduling (`DailyTrigger`, `WeeklyTrigger`, `IntervalTrigger`, `StartupTrigger`)**: DST transitions, clock jumps, negative/zero `IntervalTicks`, and `OnTriggerTriggered` `async void` re-arming races when triggers are reloaded concurrently.
- **Live TV tuner host failure & EPG refresh concurrency (`HdHomerunHost`, `M3UTunerHost`, `GuideManager`, `SeriesTimerManager`)**: Duplicate recording races when `RefreshTimers`/`RefreshSeriesTimers` overlaps with `TimerCallback` firing, and `TimerManager.StartTimer` throwing `ArgumentOutOfRangeException` when `dueTime` exceeds `uint.MaxValue - 1` ms (~49.7 days).
- **End-to-end WebSocket client reconnect & message ordering**: `BasePeriodicWebSocketListener` ignoring `InitialDelayMs` (`dueTimeMs`) and never pushing an initial snapshot upon `StartType` when no domain event subsequently fires.
