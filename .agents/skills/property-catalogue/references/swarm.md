# Classical swarm testing

**Use when a broad action menu keeps the generator in shallow states.** Hold the system and property fixed. Vary which features a generator may use for an entire test. One process can run every configuration in sequence.

| What changes? | Technique |
|---|---|
| Values, order or lengths drawn from the same menu | Ordinary generated testing |
| Features available throughout each test | Classical swarm testing |
| Which expectations are proposed or challenged | Agent collaboration |
| Conditions during an operation | Fault injection |

## Decide whether omission can help

Suppose a stack grows through push, shrinks through pop and can be inspected with peek. A depth-dependent check rarely fires.

- **Suppression.** Pop undoes progress toward depth. Omitting it allows longer growth.
- **Competition.** Peek consumes steps without changing depth. Omitting it leaves more chances to push.
- **Interaction risk.** A push-only test cannot expose a failure that requires popping at depth. Retain an all-enabled baseline. If the property requires pop, consider a separate targeted configuration with push and pop enabled.

## Design the configurations

1. List selectable features such as commands, input forms or grammar alternatives. Keep reset, mandatory setup, independent observations and oracle checks outside the selectable menu.
2. Start with one fair coin per optional feature. Keep the chosen subset fixed for the test. Draw actions only from enabled features whose current guards hold. Resampling the subset at every step loses sustained omission.
3. Define how to handle empty or impossible subsets before the campaign. Record proposed and effective subsets, any dependency repair, discarded configurations and stop reasons. Avoid silently falling back to the full menu.
4. Either choose a fresh subset per test or allocate equal resources to each configuration in a fixed pool. Keep the subset seed separate from the seed used to generate values and steps.

## Compare fairly

Use the same revision, initial state, property, action definitions, step limit and total resource budget in both arms. Record the budget unit. Equal CPU time and equal trial counts answer different questions. Keep interventions and agent collaboration fixed. Report any targeted configurations separately.

For every attempt save the enabled subset, actual sequence, trigger evidence, eligible checks and outcome. Compare attempts, qualified histories, reachable states gained **and lost**, and distinct reduced failures. Report misses as well as violations. Enabling an action does not guarantee it ran.

For one specified interaction of k optional features, n independent fair-coin configurations miss co-enabling them with probability `(1 − 2⁻ᵏ)ⁿ`. With three required optional features and eight draws the chance is about 34%. This calculation assumes no resampling or repair. It predicts availability only. Order, values and guards still matter.

**Exit check.** Name the state omission should make easier to reach, the interaction it might exclude and the observation that would distinguish those effects.

*Basis — Groce, Zhang, Eide, Chen and Regehr, [Swarm Testing](https://users.cs.utah.edu/~regehr/papers/swarm12.pdf), §2 on configurations and trade-offs, §§3.1 and 3.1.3 on allocation and alternatives, §3.4 on limitations. The logging and control choices above are practical adaptations.*
