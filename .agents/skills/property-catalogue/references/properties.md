# Finding properties

**Start with a consequence a user relies on.** Find one example in a contract, caller or existing test. Underline what could vary. Write the smallest general claim that still explains why the example matters.

> Given **domain and prior state**, when **action** happens, **observer** must see **relation** by **checkpoint**, except when **documented exception** applies.

Record the basis. A branch in the implementation tells you what to investigate. A caller relying on its behaviour supplies different evidence. If they disagree, retain both interpretations.

## Turn examples into candidate laws

| Signal in the target | Ask | Check before claiming it |
|---|---|---|
| Convert and restore | Which information must survive the round trip? | Identify lossy fields and allowed normalization. |
| Repeat an action | Does applying it twice have the same observable effect as once? | Compare side effects as well as final values. |
| Reorder operations | Which independent actions may trade places? | Look for shared resources, timestamps and ordering guarantees. |
| Split and combine | Should processing chunks agree with processing the whole? | Check boundaries, carry state and finalization. |
| Edit a component | What must change and what must remain untouched? | Identify explicitly permitted secondary changes. |
| Reject a request | Which error and which state must the caller observe? | Check whether partial success is allowed. |

Prefer behaviours with a simple observable promise and several implementation paths. Include difficult high-impact promises when the evidence supports them. Avoid manufacturing one candidate per row.

**Exit check.** Give the smallest plausible contradiction and one nearby input where the rule should not apply. If the distinction is unclear, record the missing product decision.

*Basis — Goldstein et al., Property-Based Testing in Practice, §§4.3 and 5.1. Maaz et al., Agentic Property-Based Testing, §2 and Appendix A. Zeller et al., The Fuzzing Book, chapter on dynamic invariants.*
