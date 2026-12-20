---
name: property-catalogue
description: Derive and critique testable properties from requirements, implementation and tests. Use for independent discovery, catalogue extension, or merging sealed proposals.
---

# Build a property catalogue

1. **Fix the scope.** Identify the supplied revision, permitted evidence, audience and budget. Start from the target unless explicitly extending an existing catalogue. During independent discovery keep submissions separate, results empty and review pending.
2. **Trace one behaviour.** Follow a public action through callers, state and observable effects. Cite a path and symbol or contract section. Label the expectation documented, inferred or speculative.
3. **Propose a check.** Fill one [worksheet](references/worksheet.md) per rule. Use the relevant topic below when a design choice is unresolved. The examples illustrate methods. Derive candidates from the supplied target.
4. **Challenge it.** Name a wrong implementation that could pass and a legitimate behaviour that could fail. Strengthen the oracle or narrow the domain. Preserve each material revision.
5. **Deliver** the requested format or `property-catalog.md` with stable IDs, priority reasons, open questions and coverage gaps. When merging sealed submissions, link equivalent rules, retain distinct triggers and apply the agreed scoring and tie-break rules.

## Choose a reference by the question

| Question | Read |
|---|---|
| What could the system promise? | [Finding properties](references/properties.md) |
| What if several answers are valid or the expected value is expensive? | [Designing the oracle](references/oracles.md) |
| Which inputs reach the rule and which are getting filtered out? | [Generators and coverage](references/generators.md) |
| Does the rule depend on a sequence, deadline, disturbance or overlap? | [Stateful histories](references/histories.md) |
| Could omitting actions expose deeper states? | [Classical swarm testing](references/swarm.md) |
| How can a failure be reduced without changing its meaning? | [Reduction and replay](references/reduction.md) |
| Does the observation justify a report or fix? | [Triage and review](references/triage.md) |

During discovery, describe planned checks. Run, reduce or adjudicate cases only when that phase is requested.
