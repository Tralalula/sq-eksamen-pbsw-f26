# Reduction and replay

**Preserve the reason for failure.** During discovery propose the smallest input that could contradict the rule. Label it hypothetical. After execution keep the original witness immutable and reduce a copy.

## Define the acceptance test first

Preserve the domain, property revision, trigger and failed observation. For a timing-dependent failure also specify the intervention or overlap evidence. Restore the fixture between attempts.

| Candidate outcome | Decision |
|---|---|
| Same preconditions, trigger and mismatch | Keep the reduction. |
| Trigger reached and property holds | Save as a nearby passing case. |
| Different exception or assertion | Record separately. |
| Invalid setup, missed trigger or ambiguous readback | Mark unresolved. |

Remove unrelated actions in chunks, then shorten individual values. Preserve dependencies such as creation before use. Prefer shrinking generator choices when hand-edited inputs would break constraints. For intermittent behaviour use the agreed repeat budget and retain successes as well as failures. A seed alone cannot recreate a thread schedule.

## Ask what actually mattered

Find the closest passing example you can. Bring the passing and failing cases closer by removing differences while preserving each verdict. Report the shared setup and the smallest remaining difference you found.

If a reduction ends at `(0, 0)`, vary each coordinate separately. A failure at `(0, 7)` and pass at `(7, 0)` suggest a role for the first coordinate. Try fresh values before generalizing. For structured inputs, replace one subtree with other valid instances of the same grammar category. A passing substitution limits the proposed pattern.

**Exit check.** Save the original, reduced case, nearby pass, changed fields and replay outcome. Challenge the correction with held-out members of the suspected family. A small witness alone cannot establish cause.

*Basis — Goldstein et al., Property-Based Testing in Practice, §§4.5 and 5.2. Andreas Zeller, The Debugging Book, chapters DeltaDebugger and DDSetDebugger.*
