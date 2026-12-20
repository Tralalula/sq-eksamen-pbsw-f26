[← Property Catalogue Index](../property-catalog.md) · [← PROP-17](PROP-17-concurrent-user-creation-internal-id-cache-isolation.md) · [PROP-19 →](PROP-19-quickconnect-redemption-replay-authorization-atomicity.md)

# `PROP-18` — SyncPlay `WaitingGroupState` Rejection Retention & Exit Broadcast Consistency

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `2`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$hegel`, `$bombadil`
- **Independent origin(s)**: [RESEARCHER-04-P01 (Google Gemini research subagent #1)](../discovery/submissions/researcher-04.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-18
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Collaborative state-machine integrity & broadcast consistency in SyncPlay
provenance:
  independent_origins:
    - RESEARCHER-04-P01 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 incorporated critic-openai-a's nuance: relaxed the playback-command broadcast requirement
    to allow the documented ReadyGroupRequest optimization where `Unpause` is sent to
    `AllExceptCurrentSession` when the triggering client is already playing, while preserving the
    two sharp bug-exposing invariants (no silent Waiting->Idle drop on rejected navigation; no
    silent Waiting->Paused exit with zero Pause/StateUpdate when InitialState == Idle).
source_evidence:
  - Emby.Server.Implementations/SyncPlay/Group.cs :: CreateGroup, SessionLeave, HandleRequest, SetPlayQueue, HandleGroupWaitTimeout
  - MediaBrowser.Controller/SyncPlay/GroupStates/WaitingGroupState.cs :: SessionLeaving (L97-129), PlayGroupRequest (L132-169), SetPlaylistItemGroupRequest (L172-208), ReadyGroupRequest (L408-576), NextItemGroupRequest (L579-623), PreviousItemGroupRequest (L626-670)
  - tests/Jellyfin.Server.Implementations.Tests/SyncPlay/WaitingGroupStateTests.cs :: SessionJoined_GroupWasPaused_TimeoutLeavesTheGroupPaused
expectation: >
  Given a SyncPlay group with >= 1 active participant currently in GroupStateType.Waiting and
  holding a non-empty play queue:
  (1) Rejection Retention: Submitting a rejected or no-op navigation/queue request while already in
  Waiting (NextItem at end of queue under RepeatNone, PreviousItem at index 0 under RepeatNone,
  SetPlaylistItem for unknown Guid, or PlayGroupRequest denied by library access) MUST keep the
  group in Waiting with unchanged queue and buffering barrier — NEVER silently dropping to Idle.
  (2) Exit Broadcast Consistency: Whenever the group leaves Waiting into target state S in
  {Playing, Paused} with remaining participants R != empty (including when Waiting was entered from
  Idle and ResumePlaying became false via PauseGroupRequest), every participant in R MUST receive
  a SyncPlayStateUpdate matching S, and every participant not already locally in S MUST receive
  the corresponding playback command (Pause for Paused; Unpause for Playing, allowing
  AllExceptCurrentSession when the triggering Ready client is already playing).
basis: documented
alternative: >
  Clients could attempt periodic polling of GroupInfoDto to recover from missed state updates;
  however, WaitingGroupStateTests explicitly asserts SyncPlayStateUpdate(Paused) broadcast on
  leaving Waiting, and Group.cs defines Idle as "no media is playing and clients should be idle",
  contradicting silent Waiting->Idle drops on no-op NextItem.
priority_and_reason: >
  High (5/6). Silent Waiting->Idle or unbroadcast Waiting->Paused transitions permanently wedge
  collaborative SyncPlay rooms into stalled buffering spinners or desynchronized states.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [hegel, bombadil]
preconditions: >
  SyncPlay Group / SyncPlayManager harness (pattern of WaitingGroupStateTests.GroupHarness) with
  2+ sessions and mock ISessionManager recording all SendSyncPlayCommand and SendSyncPlayGroupUpdate calls.
generator: >
  Stateful histories using classical swarm testing over SyncPlay actions (omitting Stop/Unpause in
  swarm subsets to spend deeper steps inside Waiting): {Play(valid|denied), SetPlaylistItem(valid|invalid),
  NextItem, PreviousItem, Pause, Unpause, Seek, Buffer, Ready, SetIgnoreWait, RemoveFromPlaylist,
  SessionLeave, GroupWaitTimeout}.
input_partitions:
  - "Idle -> Play([item1]) -> Waiting -> NextItem (at end, RepeatNone) while still Waiting"
  - "Idle -> Play([item1]) -> Waiting -> Pause (ResumePlaying=false) -> all Ready (InitialState == Idle)"
  - "Waiting with ResumePlaying=false -> sole buffering member leaves (SessionLeave)"
  - "Already Waiting -> SetPlaylistItem(unknown Guid) or denied PlayGroupRequest"
  - "Control: Playing -> Buffer -> Waiting (InitialState=Playing) -> Pause -> all Ready -> Paused broadcast"
trigger_evidence: >
  Pre-step Group.GetInfo().State == Waiting AND either (a) navigation/queue handler returned false
  while prevState == Waiting, or (b) post-step State transitioned Waiting -> {Playing, Paused} with |R| >= 1.
oracle: >
  Inspect Group.GetInfo().State, queue items/index, and per-session outbound messages emitted by
  the step:
  - On rejected/no-op navigation while Waiting: post-state MUST remain Waiting and queue unchanged.
  - On Waiting -> Paused (|R| >= 1): every r in R MUST receive SyncPlayStateUpdate(Paused) AND
    Pause command.
  - On Waiting -> Playing (|R| >= 1): every r in R MUST receive SyncPlayStateUpdate(Playing), and
    every r in R (except triggering session if Ready reported IsPlaying=true) MUST receive Unpause.
smallest_plausible_counterexample: >
  (Hypothetical) (a) Idle -> Play([item1]) -> Waiting -> NextItem -> PlayQueue.Next() returns false
  -> switch(prevState=Waiting) hits `_ => new IdleGroupState`, silently dropping group to Idle.
  (b) Idle -> Play([item1]) -> Pause -> Ready -> enters PausedGroupState skipping both
  `InitialState == Playing` and `InitialState == Paused` branches -> 0 StateUpdate / Pause messages.
positive_control: >
  Current WaitingGroupState on sequences (a) and (b) must be flagged on Idle drop and 0 messages.
negative_control: >
  Playing -> Buffer -> Waiting -> Pause -> all Ready emits Pause + StateUpdate(Paused) to all
  members; oracle accepts.
disconfirming_test: >
  Run sequences (a) and (b) directly in WaitingGroupStateTests.GroupHarness and inspect post-state
  and captured ISessionManager sends.
exclusion_criteria: >
  Exclude last-participant SessionLeave (group deleted), intentional StopGroupRequest, and
  RemoveFromPlaylist emptying the queue.
reproduction: >
  Unit/property harness extending WaitingGroupStateTests.GroupHarness under deterministic seed.
classical_swarm:
  feature_universe: [Play_valid, Play_denied, SetPlaylistItem_valid, SetPlaylistItem_invalid, NextItem, PreviousItem, Pause, Unpause, Stop, Seek, Buffer, Ready, IgnoreWait, RemoveFromPlaylist, SessionLeave, GroupWaitTimeout]
  mandatory_actions: [CreateGroup/SessionJoin, Play_valid (to reach Waiting), independent Group.GetInfo + message-log oracle]
  subset_policy: "Fair coin (p=0.5) per optional feature fixed per trial; omitting Stop and Unpause increases time spent in Waiting to reach nested Waiting transitions; compare against all-enabled baseline."
  baseline: "All 16 features enabled, 40 steps/trial."
  budget: "500 trials per arm, separate subset-RNG and step-RNG seeds."
results: []
review: pending
```
