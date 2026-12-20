[← Property Catalogue Index](../property-catalog.md) · [PROP-02 →](PROP-02-scheduled-task-queue-preservation-single-flight.md)

# `PROP-01` — Cross-User Session Isolation Under Shared or Client-Supplied `DeviceId`

- **Tier**: Tier 1 — Primary Round-2 Execution Shortlist
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-01-P04 (Anthropic claude-opus-5-5)](../discovery/submissions/researcher-01.md); [RESEARCHER-04-P02 (Google Gemini research subagent #1)](../discovery/submissions/researcher-04.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-01
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Multi-user isolation across session lifecycle, authentication tokens & client-supplied DeviceId headers
provenance:
  independent_origins:
    - RESEARCHER-01-P04 (Anthropic claude-opus-5-5)
    - RESEARCHER-04-P02 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 merged RESEARCHER-01-P04 and RESEARCHER-04-P02 (independent convergence).
    Removed overly strict exact PlayState.PositionTicks equality (position may legitimately advance);
    separated ReportTranscodingInfo/ClearTranscodingInfo cross-user overwrite into a secondary
    observation because TranscodingInfo is currently keyed by deviceId in source.
source_evidence:
  - Emby.Server.Implementations/Session/SessionManager.cs :: GetSessionKey (L478-482) — explicitly documents that Client/DeviceId headers are attacker-controlled and not bound to the access token, so sessions are keyed by (Client, DeviceId, UserId)
  - Emby.Server.Implementations/Session/SessionManager.cs :: Logout(Device) (L1836-1858) — filters Sessions by DeviceId (OrdinalIgnoreCase) WITHOUT checking UserId, calling ReportSessionEnded on other users' sessions
  - Emby.Server.Implementations/Session/SessionManager.cs :: GetAuthorizationToken (L1784-1813) & RevokeUserTokens (L1862-1878) — invoke Logout(Device) on re-login and admin revocation
  - Emby.Server.Implementations/Session/SessionManager.cs :: ReportTranscodingInfo (L2008-2016) & ClearTranscodingInfo (L2019-2023) — look up session solely by DeviceId
  - tests/Jellyfin.Server.Implementations.Tests/SessionManager/SessionManagerTests.cs :: LogSessionActivity_Should_NotReuseAnotherUsersSession (L162-172)
expectation: >
  Given two distinct authenticated users U1 and U2 holding active sessions S1 and S2 that share
  the same client-supplied DeviceId D (exact or case-variant, same or different Client name),
  when U2 performs Logout (POST /Sessions/Logout), re-authenticates on D, or has tokens revoked
  by an administrator (disable/delete/password change for U2), then S1 MUST remain present in
  SessionManager.Sessions (same S1.Id, intact NowPlayingItem identity, WebSocketController not
  disposed, SyncPlay membership retained), and SessionEnded MUST NOT fire for S1.
  Secondary check: U2 reporting DirectPlay start/stop on D must not clear U1's active TranscodingInfo.
basis: documented
alternative: >
  On a shared physical living-room TV, "log out of this device" could historically have been
  assumed to terminate every user session on that DeviceId. However, GetSessionKey (L478-482)
  and SessionManagerTests explicitly establish that DeviceId is an untrusted request header and
  sessions are isolated per (Client, DeviceId, UserId), making cross-user session termination an
  unintended privilege/availability flaw.
priority_and_reason: >
  Rank #1 (6/6, independent cross-model convergence). Any low-privilege authenticated user can
  forcibly disconnect any other user (including admins), terminate WebSockets, close live streams,
  and evict them from SyncPlay simply by logging in/out with the victim's DeviceId header.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  Fresh Jellyfin instance (or SessionManager harness) with two distinct non-admin users U1 and U2
  and a seeded media item I. Both U1 and U2 authenticate with explicit Authorization header
  DeviceId = D; U1 starts playback of item I (and optionally joins a SyncPlay group).
generator: >
  Generate pairs (U1, U2), shared DeviceId strings (identical and case-variant e.g. "tv-1"/"TV-1"),
  client-name pairs (identical and distinct), and an action sequence for U2 drawn from:
  {U2.Logout, U2.Relogin(D), Admin.RevokeUserTokens(U2), Admin.DisableUser(U2), U2.PlayDirectAndStop(D)}.
input_partitions:
  - "Same Client + identical DeviceId; U2 calls POST /Sessions/Logout"
  - "Same Client + identical DeviceId; U2 logs in a second time (triggers Logout(existing) in GetAuthorizationToken)"
  - "Different Client + case-variant DeviceId; Admin disables U2 (triggers RevokeUserTokens)"
  - "U1 active TranscodingInfo + U2 starts/stops DirectPlay on same DeviceId (secondary check)"
  - "Distinct DeviceIds control (D1 != D2); U2 logs out (S2 removed, S1 intact)"
trigger_evidence: >
  Before U2's action, GET /Sessions (admin) shows both S1 (UserId == U1.Id) and S2 (UserId == U2.Id)
  with S1.Id != S2.Id and equal DeviceId (OrdinalIgnoreCase), and server log confirms Logout/revocation
  executed for U2's device.
oracle: >
  Observation point: Admin GET /Sessions snapshot, SessionEnded event log (or WebSocket open state),
  and GET /Users/Me using U1's token immediately after U2's action.
  Independent rule:
  - S1.Id MUST remain in Sessions with UserId == U1.Id and unchanged NowPlayingItem.Id.
  - SessionEnded MUST NOT fire for S1.Id (only for S2.Id).
  - U1's access token MUST still return HTTP 200 on GET /Users/Me.
  - Note: Do NOT require exact unchanged PositionTicks (auto-progress may advance).
  - Secondary rule (reported separately): U1's TranscodingInfo MUST NOT be nulled by U2's DirectPlay.
smallest_plausible_counterexample: >
  (Hypothetical) U1 plays movie M with DeviceId="shared-tv" -> S1 active. U2 logs in twice with
  DeviceId="shared-tv" (or calls POST /Sessions/Logout). SessionManager.Logout(deviceU2) queries
  Sessions matching DeviceId without filtering UserId and calls ReportSessionEnded(S1.Id),
  terminating U1's session and WebSocket.
positive_control: >
  A mutant (or current unpatched Logout) that filters Sessions by DeviceId alone must be flagged
  when S1 disappears from GET /Sessions or SessionEnded fires for S1.
negative_control: >
  U2 logs out on distinct DeviceId D2 != D1: S2 disappears, S1 stays intact with NowPlayingItem M,
  and U1's token returns 200; oracle accepts. Same-user logout by U1 removes S1 (verified separately).
disconfirming_test: >
  Execute U1 login(D) + play(M), U2 login(D), U2 POST /Sessions/Logout, then admin GET /Sessions.
  If S1.Id remains active and SessionEnded fired only for S2.Id across all partitions, the suspected
  bug is disconfirmed.
exclusion_criteria: >
  Exclude trials where S1 expired via idle timeout during the test window (record LastActivityDate)
  or where an admin explicitly revoked U1's tokens.
reproduction: >
  Integration test against disposable Jellyfin fixture (or SessionManager unit harness) with two
  users sending explicit Authorization MediaBrowser headers sharing DeviceId; capture GET /Sessions
  before/after and SessionEnded events.
stateful_sequence:
  initial_model: "sessions = {S1(U1, D, item=M), S2(U2, D)}; tokens = {T1: U1, T2: U2}."
  guarded_transitions:
    - "U2.Logout() [T2 active]: remove S2 and T2; S1 and T1 unchanged."
    - "U2.Relogin(D): replace T2 and S2; S1 and T1 unchanged."
    - "Admin.Revoke(U2): remove S2 and T2; S1 and T1 unchanged."
  reset: "Fresh SQLite DB and SessionManager instance between trials."
  first_observation_point: "Immediately after U2's action returns HTTP 2xx, before U1 sends any request."
results: []
review: pending
```
