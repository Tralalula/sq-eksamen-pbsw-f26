[← Property Catalogue Index](../property-catalog.md) · [← PROP-22](PROP-22-credential-change-password-reset-token-revocation.md) · [PROP-24 →](PROP-24-playlist-multiplicity-order-hidden-child-preservation.md)

# `PROP-23` — WebSocket Lock-Safe Async Disposal, Outbound Send Serialization & Subscription Cleanup

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `2`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$rewindvm`, `$hegel`
- **Independent origin(s)**: [RESEARCHER-04-P06 (Google Gemini research subagent #1)](../discovery/submissions/researcher-04.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-23
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Real-time transport concurrency safety, async lock discipline & subscription leak prevention
provenance:
  independent_origins:
    - RESEARCHER-04-P06 (Google Gemini research subagent #1)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 refined per critic-openai-a: required a strict test double enforcing .NET's
    single-concurrent-SendAsync rule (so permissive fake sockets cannot mask violations), and
    relaxed abrupt-disconnect cleanup from "immediate zero entries" to "zero retained entries after
    one Stop or HandleMessages/cleanup sweep" (since BasePeriodicWebSocketListener prunes on send failure).
source_evidence:
  - Emby.Server.Implementations/Session/WebSocketController.cs :: DisposeAsync (L159-185) — holds ReaderWriterLockSlim.EnterWriteLock across `await socket.DisposeAsync().ConfigureAwait(false)`, risking SynchronizationLockException when resumed on another threadpool thread
  - 'Emby.Server.Implementations/Session/WebSocketController.cs :: SendMessage (L98-128) & Emby.Server.Implementations/HttpServer/WebSocketConnection.cs :: SendAsync (L95-112) — no per-socket send lock around `_socket.SendAsync`'
  - MediaBrowser.Controller/Net/BasePeriodicWebSocketListener.cs :: Start (L122-143), HandleMessages (L150-198), Stop (L247-259), DisposeConnection (L264-290) — Start appends duplicates without dedup; Stop removes only FirstOrDefault; HandleMessages uses Task.WhenAll concurrently
expectation: >
  Given an active WebSocket connection W attached to WebSocketController and subscribed to a
  BasePeriodicWebSocketListener:
  (1) Lock-Safe Async Disposal: `await controller.DisposeAsync()` when `socket.DisposeAsync()`
  yields asynchronously onto a different threadpool thread MUST complete cleanly without throwing
  `SynchronizationLockException`, releasing its lock and disposing W.
  (2) Concurrent Outbound Send Serialization: Concurrent outbound calls to W (e.g., KeepAlive +
  SyncPlayCommand + periodic listener push, or duplicate subscription ticks) MUST NEVER invoke
  overlapping `_socket.SendAsync(...)` calls violating .NET WebSocket's single-concurrent-send
  contract (`InvalidOperationException`).
  (3) Subscription Cleanup: After sending `StartType` k >= 1 times and then sending one `StopType`
  (or disconnecting W followed by one periodic HandleMessages sweep), W MUST receive zero further
  pushes and retain zero leaked entries in `_activeConnections`.
basis: documented
alternative: >
  Duplicate `StartType` messages without intervening `StopType` might be considered non-standard
  client behavior; however, concurrent sends from independent server producers (KeepAlive +
  Sessions push + SyncPlay) and async thread-hopping during `DisposeAsync` occur during completely
  normal well-behaved client operation.
priority_and_reason: >
  High (5/6). `SynchronizationLockException` on session shutdown corrupts `ReaderWriterLockSlim`
  state, while concurrent `SendAsync` aborts live WebSockets under routine load.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [rewindvm, hegel]
preconditions: >
  Deterministic fake `WebSocket` / `IWebSocketConnection` enforcing:
  (a) `DisposeAsync` yields across threads via `Task.Run`/`Task.Yield`;
  (b) `SendAsync` uses `Interlocked.CompareExchange` to throw `InvalidOperationException` immediately
      if two `SendAsync` calls overlap (matching .NET `ManagedWebSocket` semantics).
generator: >
  (1) DisposeAsync under thread-hopping fake socket across 100 trials;
  (2) Concurrent producers firing 2..6 overlapping SendMessage / KeepAlive / HandleMessages pushes;
  (3) Duplicate `StartType` (k in 1..4) -> single `StopType` -> trigger HandleMessages sweep;
  (4) Abrupt socket close -> trigger HandleMessages sweep -> inspect `_activeConnections`.
input_partitions:
  - "WebSocketController.DisposeAsync with thread-hopping socket.DisposeAsync()"
  - "2..4 concurrent SendMessage / WebSocketConnection.SendAsync calls on same open socket"
  - "Duplicate StartType x2 followed by single StopType, then periodic tick"
  - "Abrupt socket close without StopType followed by periodic tick"
trigger_evidence: >
  (1) Thread ID before `await socket.DisposeAsync()` differed from thread ID after resume;
  (2) >= 2 send producers entered SendAsync within overlapping intervals;
  (3) HandleMessages sweep executed after Stop/disconnect.
oracle: >
  - (1) `DisposeAsync()` completes with zero `SynchronizationLockException` and `socket.Disposed == true`.
  - (2) Strict fake WebSocket observes `MaxConcurrentSends == 1` (zero `InvalidOperationException`).
  - (3) After Stop or post-disconnect sweep, listener retains 0 active entries for W and sends 0 frames.
smallest_plausible_counterexample: >
  (Hypothetical) (a) `controller.DisposeAsync()` enters `_lock.EnterWriteLock()` on thread T1,
  awaits `socket.DisposeAsync().ConfigureAwait(false)`, resumes on thread T2, calls
  `_lock.ExitWriteLock()` -> throws `SynchronizationLockException`.
  (b) Two producers call `WebSocketConnection.SendAsync` concurrently -> second call enters
      `_socket.SendAsync` before first completes -> `InvalidOperationException` aborts socket.
positive_control: >
  Unpatched `WebSocketController.DisposeAsync` (holding ReaderWriterLockSlim across await) and
  unsynchronized `WebSocketConnection.SendAsync` must trigger exceptions on the strict fake socket.
negative_control: >
  Using `SemaphoreSlim` (or copying sockets out of the lock before awaiting) and serializing
  `SendAsync` with a per-connection `SemaphoreSlim(1,1)` passes all partitions; oracle accepts.
disconfirming_test: >
  Run the deterministic thread-hopping DisposeAsync test and barrier-overlapping SendAsync test
  against WebSocketController and WebSocketConnection.
exclusion_criteria: >
  Exclude real-network TCP reset flakes unrelated to concurrent SendAsync or lock ownership.
reproduction: >
  Unit/concurrency test with strict fake `System.Net.WebSockets.WebSocket` subclass enforcing
  single-concurrent-send and cross-thread DisposeAsync yield.
schedule_variation:
  permitted_outcomes: "All sends serialized in any valid linear order; DisposeAsync completes cleanly."
  overlap_witness: "Strict fake socket records concurrent entry attempt or thread-ID change across await."
  replay_conditions: "Deterministic via TaskCompletionSource barrier in fake socket (no timing flakes)."
results: []
review: pending
```
