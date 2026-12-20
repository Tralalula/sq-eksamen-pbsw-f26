# Designing the oracle

An oracle turns an observation into a verdict. Start with what the contract permits. Specify the observation point and what data can be trusted independently of the code under test.

| Situation | Check | Common false confidence |
|---|---|---|
| One exact result | Compute it using a small model or a known fixture. | Calling the same helper twice repeats its mistake. |
| Several acceptable results | Validate constraints on each result. | A single expected answer rejects valid alternatives. |
| Complex optimized operation | Compare a bounded input with a simpler independent algorithm. | A disagreement alone cannot tell which side is wrong. |
| No affordable exact answer | Transform the input and predict a relation between the two outputs. | A constant result can satisfy a weak relation. |
| Claimed impossibility | Construct a case with a known witness or exhaust a tiny domain. | Checking only returned witnesses accepts an implementation that always gives up. |

## Challenge both directions

- **Too weak.** A sort that returns nothing passes a check for nondecreasing order. Require the same multiplicity of each element as well. If stability is promised, use distinguishable records with equal keys and check their relative order.
- **Too strict.** Two routes can have the same cost. Verify endpoints, legal edges and the promised cost independently. Compare the exact route only if the contract specifies tie-breaking.
- **Metamorphic check.** If the specification says an aggregate ignores order, permute a varied input. Verify the input actually changed, then compare the results. Pair this with a small known answer. Check whether rounding or order-sensitive semantics invalidate the relation.

**Exit check.** Record one correct observation the oracle accepts, one plausible wrong observation it rejects, and when it must return inconclusive.

*Basis — Tim Nelson, Logic for Systems, ch. 1. Marco T. Morazán, Animated Program Design, ch. 5. Goldstein et al., Property-Based Testing in Practice, §4.3.*
