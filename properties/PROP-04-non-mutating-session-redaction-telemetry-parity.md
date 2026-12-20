[← Property Catalogue Index](../property-catalog.md) · [← PROP-03](PROP-03-atomic-rejection-delete-user.md) · [PROP-05 →](PROP-05-userdata-retired-key-precedence-cache-coherence.md)

# `PROP-04` — Non-Mutating Read Redaction & Cross-Transport Telemetry Parity on `/Sessions`

- **Tier**: Tier 1 — Primary Round-2 Execution Shortlist
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-04-P05 (Part 2, Google Gemini research subagent #1)](../discovery/submissions/researcher-04.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-04
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Read-only API side-effect freedom & cross-user telemetry integrity across HTTP and WebSocket
provenance:
  independent_origins:
    - RESEARCHER-04-P05 (Part 2, Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 split the unambiguous in-place read-mutation bug in SessionManager.GetSessions (PROP-04)
    from ScheduledTasksWebSocketListener admin-auth parity (PROP-29). Highlighted critic-openai-a's
    finding that SessionInfoWebSocketListener bypasses GetSessions and calls ToSessionInfoDto directly,
    creating a dual anomaly (HTTP mutates live state; WebSocket skips redaction).
source_evidence:
  - Emby.Server.Implementations/Session/SessionManager.cs :: GetSessions (L2160-2171) — for non-admin callers, executes `r.TranscodingInfo.HardwareAccelerationType = HardwareAccelerationType.none;` in-place on the live SessionInfo object
  - Jellyfin.Api/WebSocketListeners/SessionInfoWebSocketListener.cs :: GetDataToSendForConnection (L62-82) — filters non-admin to own sessions then calls _sessionManager.ToSessionInfoDto directly without redacting HardwareAccelerationType
  - Jellyfin.Api/Controllers/SessionController.cs :: GetSessions (GET /Sessions)
expectation: >
  Given an active transcoding session S belonging to non-admin user U_std whose live
  TranscodingInfo has HardwareAccelerationType == H (where H != HardwareAccelerationType.none,
  e.g., vaapi, nvenc, qsv):
  (1) Read-Only Non-Mutation (Primary): When U_std calls GET /Sessions, the read MUST NOT mutate
  server-side SessionInfo.TranscodingInfo in place; a subsequent GET /Sessions (or WebSocket
  Sessions push) observed by an administrator U_admin while S continues transcoding MUST still
  report HardwareAccelerationType == H (never overwritten to none).
  (2) Transport Redaction Parity (Secondary): Whatever redaction policy applies to U_std over HTTP
  GET /Sessions (hiding H as none) MUST match what U_std receives over WebSocket SessionsStart.
basis: documented
alternative: >
  A product owner might debate whether non-admins should see their own session's hardware
  acceleration type (Part 2). However, there is ZERO legitimate explanation for a read-only
  HTTP GET /Sessions call by a non-admin user to permanently destroy live server-side
  HardwareAccelerationType telemetry visible to administrators (Part 1).
priority_and_reason: >
  Rank #4 (6/6). Pure read-mutates-shared-state bug with a trivial 3-request deterministic
  reproduction (Admin GET -> Non-Admin GET -> Admin GET) and zero ambiguity on Part 1.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  Running Jellyfin server (or SessionManager + SessionController + SessionInfoWebSocketListener
  harness) with U_admin (IsAdministrator=true) and U_std (IsAdministrator=false), where U_std has
  an active session S with TranscodingInfo.HardwareAccelerationType == H != none.
generator: >
  Enumerate all non-none HardwareAccelerationType enum values (vaapi, nvenc, qsv, videotoolbox,
  amf, rkmpp, v4l2m2m); run sequences interleaving Admin GET /Sessions, U_std GET /Sessions,
  and U_std WebSocket SessionsStart frames while S stays active.
input_partitions:
  - "Admin GET /Sessions -> U_std GET /Sessions -> Admin GET /Sessions (for each H != none)"
  - "U_std WebSocket SessionsStart before and after U_std HTTP GET /Sessions"
  - "Control: repeated Admin GET /Sessions without non-admin read (H stays unchanged)"
trigger_evidence: >
  Admin pre-check GET /Sessions returns 200 with S.TranscodingInfo.HardwareAccelerationType == H
  (H != none); U_std GET /Sessions returns 200 containing S; no playback stop or DirectPlay
  transition occurred between pre-check and post-check.
oracle: >
  Observation point: HTTP 200 JSON responses to Admin GET /Sessions before and after U_std's GET,
  plus U_std's HTTP and WebSocket SessionInfoDto payloads.
  Independent rule:
  - Primary: Admin post-check S.TranscodingInfo.HardwareAccelerationType MUST equal H (identical
    to Admin pre-check). Observing `none` is a VIOLATION.
  - Secondary (recorded separately): U_std HTTP and U_std WebSocket HardwareAccelerationType values
    for S MUST agree (both `none` if redaction is intended).
smallest_plausible_counterexample: >
  (Hypothetical) Session S has HardwareAccelerationType=vaapi.
  1. Admin GET /Sessions -> returns `vaapi`.
  2. U_std GET /Sessions -> SessionManager.GetSessions mutates `r.TranscodingInfo.HardwareAccelerationType = none` in place and returns `none`.
  3. Admin GET /Sessions -> now returns `none` instead of `vaapi`.
positive_control: >
  Current SessionManager.GetSessions mutating r.TranscodingInfo in place must be caught when
  step 3 returns `none`.
negative_control: >
  Cloning TranscodingInfo (or redacting on the DTO copy in ToSessionInfoDto) preserves `vaapi`
  for Admin in step 3 while returning `none` to U_std; oracle accepts.
disconfirming_test: >
  Execute the 3-request sequence (Admin GET -> U_std GET -> Admin GET) on a session with
  TranscodingInfo.HardwareAccelerationType = vaapi and compare pre vs post Admin responses.
exclusion_criteria: >
  Exclude trials where S stopped transcoding or ClearTranscodingInfo was legitimately invoked
  between Admin pre-check and post-check.
reproduction: >
  Unit/integration test calling SessionManager.ReportTranscodingInfo(D, infoWithVaapi), then
  GetSessions(admin), GetSessions(nonAdmin), GetSessions(admin) and asserting equality of
  HardwareAccelerationType.
results: []
review: pending
```
