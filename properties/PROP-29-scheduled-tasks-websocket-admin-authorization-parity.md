[← Property Catalogue Index](../property-catalog.md) · [← PROP-28](PROP-28-live-stream-consumer-refcount-conservation.md) · [PROP-30 →](PROP-30-crash-safe-atomic-config-persistence-enospc-sigkill.md)

# `PROP-29` — HTTP vs WebSocket Admin Authorization Parity for `ScheduledTasksWebSocketListener`

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `1`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$nixos-chaos-lab`
- **Independent origin(s)**: [RESEARCHER-04-P05 (Part 1, Google Gemini research subagent #1)](../discovery/submissions/researcher-04.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-29
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Cross-transport authorization parity between HTTP REST controllers and WebSocket listeners
provenance:
  independent_origins:
    - RESEARCHER-04-P05 (Part 1, Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 split out cleanly from PROP-04 (non-mutating TranscodingInfo redaction) per
    critic-openai-a so this authorization parity check has a single clean oracle with a mandatory
    paired admin control connection proving the task event actually broadcast.
source_evidence:
  - Jellyfin.Api/Controllers/ScheduledTasksController.cs (L15-16) — class-level `[Authorize(Policy = Policies.RequiresElevation)]` restricts even read-only `GET /ScheduledTasks` to administrators
  - Jellyfin.Api/WebSocketListeners/ScheduledTasksWebSocketListener.cs (L15-89) — inherits BasePeriodicWebSocketListener with NO `Start` override checking `PermissionKind.IsAdministrator`
  - Jellyfin.Api/WebSocketListeners/ActivityLogWebSocketListener.cs (L70-81) — overrides `Start` to reject non-admin, non-API-key users with `AuthenticationException`
expectation: >
  Because `GET /ScheduledTasks` is restricted to administrators (`Policies.RequiresElevation`) and
  `TaskInfo` exposes internal server schedules and `LastExecutionResult.LongErrorMessage` stack
  traces, a WebSocket authenticated as a non-administrator user `U_std` sending
  `ScheduledTasksInfoStart` MUST be rejected (or receive 0 `ScheduledTasksInfo` frames) when
  scheduled tasks run or complete — matching `ActivityLogWebSocketListener`'s admin enforcement.
basis: inferred
alternative: >
  Exposing scheduled-task progress over WebSocket to non-admins might have been an intentional
  legacy convenience for showing library-scan progress bars; if so, the product should explicitly
  document why WebSocket bypasses `ScheduledTasksController`'s `RequiresElevation` policy and
  strip internal `LongErrorMessage` stack traces.
priority_and_reason: >
  High (5/6). Simple WebSocket authorization bypass exposing admin-only schedules and server
  exception stack traces to any standard user account.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 2, total: 5 }
recommended_skills: [hegel, nixos-chaos-lab]
preconditions: >
  Running Jellyfin test server (JellyfinApplicationFactory) with U_admin (admin token) and U_std
  (non-admin token) both connected to `/socket`.
generator: >
  Connect U_std and U_admin simultaneously; both send `{"MessageType":"ScheduledTasksInfoStart","Data":"0,100"}`;
  trigger a scheduled task execution (including one that fails and populates `LongErrorMessage`).
input_partitions:
  - "Non-admin U_std subscribes to ScheduledTasksInfoStart while task executes/completes"
  - "Admin U_admin control subscribes simultaneously (must receive >= 1 ScheduledTasksInfo frame)"
  - "Control comparison: U_std sends ActivityLogEntryStart (must receive 0 frames / auth error)"
trigger_evidence: >
  U_std's WebSocket upgrade succeeded, `ScheduledTasksInfoStart` was processed, AND paired U_admin
  WebSocket received >= 1 `ScheduledTasksInfo` frame for the triggered task event (proving the
  listener actively broadcast).
oracle: >
  - U_admin control MUST receive >= 1 `ScheduledTasksInfo` frame (otherwise inconclusive / missed trigger).
  - U_std MUST receive 0 `ScheduledTasksInfo` frames (or subscription rejected with error). Receiving
    any `ScheduledTasksInfo` payload on U_std's socket is a VIOLATION.
smallest_plausible_counterexample: >
  (Hypothetical) Non-admin U_std gets HTTP 403 on `GET /ScheduledTasks`, then opens `/socket` and
  sends `ScheduledTasksInfoStart ("0,100")` -> immediately receives `ScheduledTasksInfo` frames
  listing all non-hidden tasks, triggers, and `LongErrorMessage` stack traces.
positive_control: >
  Current `ScheduledTasksWebSocketListener` lacking an `IsAdministrator` override delivers frames
  to U_std; oracle must flag VIOLATION.
negative_control: >
  `ActivityLogWebSocketListener` rejects U_std (0 frames) while delivering to U_admin; oracle accepts.
disconfirming_test: >
  Run paired U_std + U_admin WebSocket clients against `/socket`, send `ScheduledTasksInfoStart`,
  trigger any scheduled task, and count received `ScheduledTasksInfo` frames per client.
exclusion_criteria: >
  Exclude trials where U_admin control also received 0 frames (event did not fire).
reproduction: >
  Integration test modeled on `tests/Jellyfin.Server.Integration.Tests/Controllers/WebSocketTests.cs`.
results: []
review: pending
```
