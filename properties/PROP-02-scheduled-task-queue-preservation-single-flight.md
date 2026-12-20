[← Property Catalogue Index](../property-catalog.md) · [← PROP-01](PROP-01-cross-user-session-isolation-device-id.md) · [PROP-03 →](PROP-03-atomic-rejection-delete-user.md)

# `PROP-02` — Scheduled Task Queue Preservation Across Unrelated Completions & Single-Flight Exclusion

- **Tier**: Tier 1 — Primary Round-2 Execution Shortlist
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$rewindvm`
- **Independent origin(s)**: [RESEARCHER-04-P04 (Google Gemini research subagent #1)](../discovery/submissions/researcher-04.md); [RESEARCHER-06-P06 (Google Gemini research subagent #2)](../discovery/submissions/researcher-06.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5) & critic-openai-b (OpenAI gpt-5.4) ([critic-openai-a](../discovery/critiques/critic-openai-a.md), [critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-02
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Concurrency & stateful orchestration in Scheduled Tasks (work preservation & mutual exclusion)
provenance:
  independent_origins:
    - RESEARCHER-04-P04 (Google Gemini research subagent #1)
    - RESEARCHER-06-P06 (Google Gemini research subagent #2)
  peer_critique: critic-openai-a (OpenAI gpt-5.5) & critic-openai-b (OpenAI gpt-5.4)
  revision_notes: >
    Rev 2 merged RESEARCHER-04-P04 and RESEARCHER-06-P06 (independent convergence).
    Split trigger-validation atomicity out to Deferred/Split Ledger (separate failure class).
    Replaced arbitrary wall-clock wait with event-driven settlement and required forbidding
    incidental re-queues so run k+1 is strictly attributable to the original queued request.
source_evidence:
  - Emby.Server.Implementations/ScheduledTasks/TaskManager.cs :: CancelIfRunningAndQueue (L52-65), QueueScheduledTask (L157-172), OnTaskCompleted (L227-232), ExecuteQueuedTasks (L238-261) — ExecuteQueuedTasks drains the entire shared _taskQueue on ANY task completion and drops entries whose worker is not currently Idle
  - Emby.Server.Implementations/ScheduledTasks/ScheduledTaskWorker.cs :: State (L151-164), Execute (L284-299), ExecuteInternal (L301-356), CancelIfRunning (L390-396) — Task.Run launch creates an async window before CurrentCancellationTokenSource is assigned
  - Jellyfin.Api/Controllers/ScheduledTasksController.cs :: StartTask (L98-116)
expectation: >
  Given a TaskManager managing two or more distinct enabled scheduled tasks {TaskA, TaskB}:
  (1) Queued Work Preservation: Whenever TaskA is queued via QueueScheduledTask<TaskA> or
  CancelIfRunningAndQueue<TaskA> while TaskA is Running or Cancelling, and no subsequent
  queue/trigger call is issued for TaskA, TaskA MUST start one follow-up execution strictly after
  its in-flight run completes — even if one or more unrelated tasks TaskB != TaskA complete while
  TaskA is still Running or Cancelling.
  (2) Single-Flight Mutual Exclusion: Concurrent calls to QueueScheduledTask<T> or StartTask(T)
  from Idle MUST NEVER execute two overlapping invocations of T.ExecuteAsync concurrently and MUST
  NOT emit unhandled/unobserved InvalidOperationException ("Cannot execute a Task that is already running").
basis: inferred
alternative: >
  Coalescing multiple queued requests for the SAME task into a single follow-up execution is
  intentional and explicitly allowed by ExecuteQueuedTasks deduplication. However, silently
  dropping a queued TaskA to zero follow-up runs merely because an unrelated background task
  TaskB finished first has no legitimate rationale and breaks CancelIfRunningAndQueue callers
  (e.g., library rescans triggered during an active scan).
priority_and_reason: >
  Rank #2 (6/6, independent convergence). In real deployments, short periodic tasks routinely
  finish during long library or guide scans; draining _taskQueue globally silently drops queued
  rescans forever. Deterministic 5-step witness requires zero timing flakiness.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, rewindvm]
preconditions: >
  Fresh TaskManager with temp IApplicationPaths and 2+ instrumented fake enabled IScheduledTask
  workers (TaskA, TaskB) gated by TaskCompletionSources recording atomic enter/exit counts,
  max concurrent in-flight executions, and TaskScheduler.UnobservedTaskException events.
generator: >
  Generate interleaved schedules over {Start(TaskA), Start(TaskB), Queue(TaskA),
  CancelIfRunningAndQueue(TaskA), Complete(TaskB), Complete(TaskA), ConcurrentStartBurst(TaskA, k=2..5)}
  with no extra Queue(TaskA) calls after the tracked queue request.
input_partitions:
  - "TaskA running + TaskB running -> Queue(TaskA) -> Complete(TaskB) -> Complete(TaskA)"
  - "TaskA running + TaskB running -> CancelIfRunningAndQueue(TaskA) (slow cancel) -> Complete(TaskB) -> Complete(TaskA)"
  - "TaskA running -> Queue(TaskA) x3 (no TaskB) -> Complete(TaskA) (coalescing control: exactly 1 follow-up)"
  - "TaskA idle -> k in {2..5} barrier-synchronized concurrent QueueScheduledTask<TaskA> calls"
trigger_evidence: >
  For (1): TaskA was Running/Cancelling when Queue(TaskA) returned, TaskB fired TaskCompleted
  while TaskA was still Running/Cancelling, no second Queue(TaskA) occurred, and TaskA's first
  run subsequently completed.
  For (2): >= 2 concurrent threads entered QueueScheduledTask<TaskA> at a barrier while State == Idle.
oracle: >
  Observation point: Atomic EnterCount[TaskA], MaxConcurrent[TaskA], TaskCompleted event stream,
  and UnobservedTaskException collector.
  Independent rule:
  - For (1): After TaskA run #1 completes and dispatcher settles, EnterCount[TaskA] MUST be >= 2
    (specifically 2 when no later queue call occurred).
  - For (2): MaxConcurrent[T] MUST equal 1 for every task T, and zero unobserved
    InvalidOperationException("Cannot execute a Task that is already running") may occur.
smallest_plausible_counterexample: >
  (Hypothetical) Start(TaskA) [Running]; Start(TaskB) [Running]; QueueScheduledTask<TaskA>()
  [enqueues TaskA]; Complete(TaskB) -> OnTaskCompleted -> ExecuteQueuedTasks dequeues TaskA,
  sees State == Running, discards it; Complete(TaskA) -> _taskQueue is empty -> TaskA run #2
  NEVER starts (EnterCount == 1 instead of 2).
positive_control: >
  An implementation that clears _taskQueue and discards non-Idle items on unrelated completion
  (current code) must be caught with EnterCount == 1.
negative_control: >
  Start(TaskA) [Running]; QueueScheduledTask<TaskA>(); Complete(TaskA) (no TaskB completion
  in between) -> EnterCount reaches 2 and MaxConcurrent == 1; oracle accepts.
disconfirming_test: >
  Run the deterministic 5-step TCS-gated sequence Start(A), Start(B), Queue(A), Complete(B),
  Complete(A) and observe whether TaskA starts run #2.
exclusion_criteria: >
  Exclude coalescing of multiple queued requests for the SAME task into 1 follow-up run (permitted).
  Exclude disabled IConfigurableScheduledTask instances when triggered by scheduled timer triggers.
reproduction: >
  In-process TaskManager unit/integration harness with two TCS-gated IScheduledTask fakes (for
  queue loss) and a thread-barrier / RewindVM schedule sweep (for concurrent Start burst).
stateful_sequence:
  initial_model: "state[T] = Idle, queued[T] = false, starts[T] = 0 for T in {TaskA, TaskB}."
  guarded_transitions:
    - "Queue(T): if state[T] == Idle -> state[T] = Running, starts[T] += 1; else queued[T] = true."
    - "Finish(T) [state[T] == Running]: if queued[T] -> queued[T] = false, starts[T] += 1 (stays Running); else state[T] = Idle. Crucially queued[U] for U != T is NEVER cleared."
  reset: "Dispose TaskManager, complete/cancel all TCS gates, clean temp paths."
  first_observation_point: "After Finish(TaskA) event handler settles."
schedule_variation:
  permitted_outcomes: "For k concurrent Queue(TaskA) from Idle: 1 run (all coalesced) or 2 serial runs (1 immediate + 1 coalesced). MaxConcurrent > 1 or unobserved InvalidOperationException is forbidden."
  overlap_witness: "Barrier release timestamps confirming >= 2 threads entered QueueScheduledTask before CurrentCancellationTokenSource was set."
  replay_conditions: "Deterministic TCS ordering for Part (1); 200 barrier bursts or RewindVM single-vCPU schedule forks for Part (2)."
results: []
review: pending
```
