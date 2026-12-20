# Experiment protocol

## Working hypothesis

Agents can propose and challenge useful properties before developers resolve every requirement. A counterexample makes it possible to review the requirement, reproduce the observation and decide whether a permanent regression test and fix are warranted.

The primary outcome is the number of distinct candidate reports independently reproduced and accepted for regression work by both reviewers. Report it against all distinct candidate reports, including unreviewed ones. If there are no reports, give the count and leave the rate undefined. A single case study cannot establish general effectiveness or savings.

## Before discovery

Use a fresh campaign ID. Record the exact source revision corresponding to the tested image, image digest, allowed features, exclusions, tools, model configuration, time and compute limits, seed list and decision rules. Resolve missing fields before collecting data. The following defaults are proposals for the campaign sheet.

- Three independent researchers, 30 minutes and up to five proposals each. Each receives only the frozen target, discovery instructions and catalogue materials in a separate workspace and fresh conversation. Disable inherited project memory and cross-agent access for this phase.
- One 30-minute shared review. Preserve initial proposals unchanged. Merge equivalent rules, retain alternative triggers and record objections, revisions and authorship.
- Select up to six properties before execution. Rank by user impact, strength of the expected behaviour and feasibility of an independent check, each scored 0–2. Break ties by stable property ID. Retain the unselected list with reasons.
- Allow 45 minutes per selected property, including reduction. For paired conditions plan three fresh trials each with the same three seeds or concrete inputs. Alternate which condition goes first. Log partial completion and stop when the time or trial budget is exhausted. Set a separate cap for schedule forks and developer verification before starting.

## Independent discovery prompt

> Inspect the supplied system, tests and documented behaviour within the stated scope. Propose observable rules using the supplied worksheet. Cite evidence for each expectation, describe a credible alternative, identify a minimal contradicting observation and specify how to tell whether the trigger occurred. Work independently. Use only the supplied sources. Return proposals with empty results and pending review.

## Collaboration and execution

Preserve the independent submissions and timestamp their hashes before sharing them. Have a different researcher critique each selected rule and propose a test that could overturn it. Keep property revisions explicit. Record which ideas emerged independently and which emerged through discussion. This sequence alone cannot isolate a causal effect of collaboration.

Use a separate exploratory harness. Start from known clean state, test the oracle against a control and record the actual condition. Change one factor per comparison. Input generation varies values or histories. Classical swarm testing varies the enabled action subset. Chaos tests require a measured intervention. Agent collaboration varies the proposed rules and explanations.

For each attempted trial record the property revision, input, build, seed, environment, tool settings, run ID and timestamps. Classify setup errors, missed triggers, inconclusive outcomes, qualified passes and violations separately. Preserve the first violation before reduction. Recheck a reduced example on fresh state. Do not count shrink callbacks, video frames or replay of the same recording as independent trials.

## Evidence and developer review

Deduplicate by violated behaviour and mechanism where known. Keep links to all contributing property IDs. For visible failures capture the real application from before the trigger through the symptom and, where relevant, a reload. Preserve a minimal test and machine-readable observations for every report. Identify separate UI reproductions. Keep credentials, raw traces, VM state and unreviewed media private.

Two developers independently record reproduction, whether the expectation is justified, impact, confidence, time spent and disposition. Preserve disagreements before discussion. A disputed requirement can remain open. For accepted changes add a failing regression test to the target, apply the correction and rerun the example, controls and fresh cases. Record proposed changes separately from merged fixes.

Summarise the funnel from proposals through selected rules, reached triggers, reproducible reports, justified expectations, accepted changes and verified fixes. Report effort and rejected explanations. Distinguish repeated deterministic replay from independent reproduction. Preserve deviations and limitations even if no bug is found.
