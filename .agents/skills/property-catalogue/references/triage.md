# Triage and developer review

**Keep the observation, interpretation and decision separate.** A reproducible disagreement can still be a bad assumption. A valid defect may be too minor to justify a permanent test.

## Challenge a candidate

| Question | Evidence to obtain | If uncertain |
|---|---|---|
| Did the test reach the intended behaviour? | Effective inputs, fixture identity, trigger and actual readback | Rework the harness or mark inconclusive. |
| Can another person reproduce it? | Clean setup, minimal steps, expected and actual output | Separate replay of one recording from a fresh reproduction. |
| Is the expectation justified? | Contract, caller assumptions, tests, accepted domain and credible alternatives | Record the product decision needed. |
| Does it warrant a change? | Consequence for a real caller, likelihood, severity and maintenance burden | Preserve the evidence and explain any deferral. |

Challenge hidden assumptions about normalization, accepted input types, comparison precision, partial success and when a result becomes visible. Try the strongest legitimate interpretation of the observed behaviour. If that defeats the rule, retain the original proposal and revise it explicitly.

## Count the right things

Record attempted trials, reached triggers, qualified checks and violations per condition. Report both violations per attempt and violations per qualified trial. A zero denominator is undefined. Separate unique properties, distinct reports and developer decisions. Link related reports before merging them. A shared error message alone is weak evidence of a shared cause.

For independent review, preserve each initial verdict before discussion. If only a ranked sample was reviewed, report how it was selected, its denominator and how many cases remain unreviewed. Never extrapolate its acceptance rate to every candidate.

**Exit check.** Return the narrowest justified claim, a disconfirming control and a reasoned disposition. Leave developer review pending until a developer supplies it.

*Basis — Maaz, DeVoe, Hatfield-Dodds and Carlini, [Agentic Property-Based Testing: Finding Bugs Across the Python Ecosystem](https://arxiv.org/abs/2510.09907), §§2–5 and Appendix A. Goldstein et al., [Property-Based Testing in Practice](https://harrisongoldste.in/papers/icse24-pbt-in-practice.pdf), §§4.5–4.7.*
