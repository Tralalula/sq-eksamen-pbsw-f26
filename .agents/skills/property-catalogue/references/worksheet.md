# One record per proposed property

Use a stable ID. A change to the domain, trigger or expected behaviour requires a new revision. Record the actual target symbol, test or contract behind each expectation. Method references can guide design but cannot establish a product requirement.

```yaml
id:
revision: 1
stage: proposed
target_revision:
perspective:
source_evidence: []
expectation:
basis:                 # documented, inferred or speculative
alternative:           # a legitimate explanation of the apparent failure
priority_and_reason:
preconditions:
generator:
input_partitions: []
trigger_evidence:      # what proves the behaviour was exercised?
oracle:                # observation point, independent rule and tolerance
smallest_plausible_counterexample:
positive_control:      # known wrong observation the check must catch
negative_control:      # known correct observation the check must accept
intervention:          # optional, include a measured hit and matched control
disconfirming_test:
exclusion_criteria:
reproduction:
results: []
review: pending
```

Add only the fields needed for the chosen design.

| When | Include |
|---|---|
| Stateful sequence | Initial model, guarded transitions, reset and first observation point |
| Bounded progress | Clock, start, deadline, cancellation and timeout verdict |
| Classical swarm | Feature universe, mandatory actions, subset policy, baseline and budget |
| Schedule variation | Permitted outcomes, overlap witness and replay conditions |

Before submission check that another person could distinguish a pass, a violation and an unexercised rule using the recorded observations. Keep the proposed counterexample separate from observed results.
