---
name: hegel
description: Use Hegel for property-based tests of functions or APIs, dependent generators, stateful action sequences, shrinking and replay of counterexamples.
---

# Hegel

1. **Choose the oracle.** For a new harness, follow the [setup and replay recipe](references/calibration.md) with Node 20.11+ and optional platform packages enabled. Write one provisional rule, its preconditions and a concrete violation. Use a simple independent model, known fixture, round trip or relation between executions. Check the original implementation on a known input before trusting a passing property.
2. **Generate valid cases.** Use `h.test` for direct functions and `await h.testAsync` for APIs. Draw dependent fields in order with `g.composite`. Reserve `tc.assume` for exceptions before side effects. Include boundaries, repetitions and empty inputs explicitly. Inspect frequencies with `tc.event` and statistics. A health check such as FilterTooMuch invalidates the run.
3. **For histories**, create a fresh model and target per callback, including shrink attempts. Define enabled actions, reusable handles and invariants. Use `alwaysCheck: true` for transient violations. The TypeScript stateful runner can restrict the rule set per case. Record which actions actually ran. Async rules are sequential. Launch concurrent requests explicitly and measure overlap.
4. **Execute and shrink.** Record seed, versions, budgets, reached states, failures and shrink callbacks separately. Preserve the first violation, reduced actions and replay blob. Verify the same preconditions and assertion on replay. A generator seed cannot replay OS scheduling.
5. **Check a correction** with the direct example and fresh generated cases. A divergent replay alone is inconclusive. Return both outcomes, settings and reproduction steps. For a schedule-sensitive failure, preserve the fixed operations and overlap evidence separately from the generator seed.
