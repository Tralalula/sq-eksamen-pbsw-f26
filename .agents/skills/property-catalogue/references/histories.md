# Stateful histories

**Choose a history when identical inputs can produce different legitimate results after different prefixes.** Write two short prefixes and predict how the same next action should differ. This identifies the state your model needs.

## Model the minimum state

For each action write a guard, arguments, observable result, model transition and unchanged fields. Keep symbolic handles for created objects. Resolve them against each fresh fixture. Avoid copying the production algorithm.

Example for a bounded queue with a contract that rejects overflow:

| Action | Guard | Model and observation |
|---|---|---|
| Put x | Space remains | Append x and verify acceptance. |
| Take | Queue has an item | Return the oldest item and check the remaining order. |
| Attempt put | Queue is full | Require rejection and unchanged contents. |

Skipping a disabled put exercises no rejection path. Give the rejection its own action. Check invariants after every relevant transition and save the first violating prefix. Reset both model and system between trials and shrink attempts.

## When timing matters

- **Eventually visible.** Define the starting event, independent observer, deadline, polling interval and any later event that cancels the expectation. Record pending and terminal states. A missing completion must have its own verdict.
- **Overlapping work.** Run each permitted serial order on clean state. If the contract requires a serializable outcome, compare the concurrent result to the set of permitted outcomes. Record acknowledgements and client intervals. Client overlap alone does not establish internal ordering.
- **Disturbance.** Pair a clean run with one measured intervention. Record when it hit the target relative to the operation. Separate a lost reply from a confirmed failed action. A missed window cannot establish recovery.

**Exit check.** Identify a reachable prefix, a control prefix and the exact observation that separates them.

*Basis — Aniche, Effective Software Testing, §5.4. The timing checks are experimental design guidance for this workflow.*
