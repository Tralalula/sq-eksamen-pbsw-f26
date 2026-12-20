# Generators and coverage

**Separate valid input from useful input.** A generator can produce valid cases all day without ever exercising the proposed rule.

1. **Choose the boundary.** A public parser can receive malformed text. A helper behind that parser may require a validated object. Test the documented rejection at the first boundary and construct valid objects at the second.
2. **Draw dependencies in order.** Generate a collection, then choose a valid index from its length. For the empty case, specify a separate behaviour. Generate an out-of-range index deliberately when testing rejection. Avoid repeatedly discarding independent draws until the relation holds.
3. **Partition by behaviour.** Identify cases where the implementation changes strategy or the rule changes meaning. Include ordinary traffic, near-boundary inputs and rare combinations. Specify the purpose and planned exposure of each group.
4. **Measure delivery.** Inspect representative values and count each partition at generation, acceptance, trigger and assertion. Inspect the distribution again after filters or model guards.

## Example · requesting a bounded range

Draw a total, a start position and a positive length. For a valid start choose lengths below, exactly at and just beyond the remaining extent where possible. Cover zero total and start at end separately. Check the contract before classifying a clipped result or explicit rejection.

| Symptom | Next action |
|---|---|
| Most inputs discarded | Encode the constraint in construction or use a narrower type. |
| Trigger never reached | Construct its prerequisites or split the campaign. |
| Only trivial outputs | Add a known nontrivial case and inspect emitted observations. |
| Many callbacks, few distinct cases | Count unique values or histories separately from retries and shrinks. |

**Exit check.** State which input class could be missing even after a green run and how the trial will reveal that gap.

*Basis — Goldstein et al., Property-Based Testing in Practice, §§4.4 and 4.6. Maurício Aniche, Effective Software Testing, §§5.3 and 5.6.2. Zeller et al., The Fuzzing Book, Introduction to Software Testing.*
