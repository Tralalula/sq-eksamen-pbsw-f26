[← Property Catalogue Index](../property-catalog.md) · [← PROP-20](PROP-20-quickconnect-token-issuance-policy-parity.md) · [PROP-22 →](PROP-22-credential-change-password-reset-token-revocation.md)

# `PROP-21` — Administrator Survival Under Lockout Thresholds & Concurrent Admin Mutations

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `1`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$rewindvm`
- **Independent origin(s)**: [RESEARCHER-01-P05 (Anthropic claude-opus-5-5 — lockout disabling sole admin & counter double-increment)](../discovery/submissions/researcher-01.md); [RESEARCHER-06-P05 (Part 2, Google Gemini research subagent #2 — concurrent delete/demote of last two admins)](../discovery/submissions/researcher-06.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5) & critic-openai-b (OpenAI gpt-5.4) ([critic-openai-a](../discovery/critiques/critic-openai-a.md), [critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-21
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: System availability / anti-lockout invariants across login lockout & concurrent user admin APIs
provenance:
  independent_origins:
    - RESEARCHER-01-P05 (Anthropic claude-opus-5-5 — lockout disabling sole admin & counter double-increment)
    - RESEARCHER-06-P05 (Part 2, Google Gemini research subagent #2 — concurrent delete/demote of last two admins)
  peer_critique: critic-openai-a (OpenAI gpt-5.5) & critic-openai-b (OpenAI gpt-5.4)
  revision_notes: >
    Rev 2 unified the two independent admin-survival paths (failed-login lockout and concurrent
    delete/demote of last two admins) while cleanly distinguishing:
    (a) Concurrent admin delete/demote (strong documented invariant: 2/2);
    (b) Sole-admin failed-login lockout (product-decision nuance vs hardening, 1/2) plus separate
        exact sequential InvalidLoginAttemptCount counter check (double-increment bug in source).
source_evidence:
  - Jellyfin.Api/Controllers/UserController.cs :: UpdateUserPolicy (L417-452) — checks GetUsers().Count(IsAdministrator) == 1 and enabled-user count == 1 OUTSIDE any lock; enforces "Administrators cannot be disabled"
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: DeleteUserAsync (L388-408) — locks only per-user `_userLock.LockAsync(userId)` before checking last-admin CountAsync
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: UpdatePolicyAsync (L848-928) — locks only per-user `_userLock`, maps LoginAttemptsBeforeLockout 0 -> 3 and -1 -> null
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: AuthenticateUser lockout branch (L678-704) — sets IsDisabled=true with NO admin/last-admin guard AND increments InvalidLoginAttemptCount in-memory (saved via SaveChanges) AND again via ExecuteUpdate (+1 double-count)
expectation: >
  (1) Concurrent Admin Survival (Documented): Given exactly two enabled administrators A and B,
  any concurrent combination of DELETE /Users/{A|B} and POST /Users/{A|B}/Policy (IsAdministrator=false)
  MUST allow at most one to succeed so the committed SQLite database ALWAYS retains >= 1 enabled
  administrator (and >= 1 enabled user).
  (2) Lockout Availability & Counter Accuracy (Inferred): Sequential failed password attempts
  against the sole administrator (with LoginAttemptsBeforeLockout = k > 0) MUST NOT leave the
  system with zero enabled administrators (unless a documented CLI/recovery path is accepted), AND
  after m sequential non-concurrent failed logins (before reset), InvalidLoginAttemptCount MUST
  equal m (never m+1 from double-incrementing on the lockout attempt).
basis: inferred
alternative: >
  For Part (2), locking out admins after k failed passwords could be defended as brute-force
  hardening assuming operator DB/CLI recovery (flagged in Open Product Questions); however, the
  double-increment of InvalidLoginAttemptCount (m+1 after m failures) and Part (1) concurrent
  elimination of the last two administrators have no legitimate rationale.
priority_and_reason: >
  High (5/6). Permanent administrative lockout requiring raw SQLite surgery — triggered either by
  unauthenticated remote wrong passwords (Part 2) or concurrent admin edits (Part 1).
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 2, total: 5 }
recommended_skills: [hegel, rewindvm]
preconditions: >
  (a) For Part 1: 2 enabled admin users A, B and 0 other admins;
  (b) For Part 2: 1 sole enabled admin A with LoginAttemptsBeforeLockout = k in {1, 3, 5}, plus API
      key for independent observation.
generator: >
  (a) Concurrent barrier pairs: {DELETE A || DELETE B}, {Demote A || Demote B}, {DELETE A || Demote B};
  (b) Sequential wrong-password bursts of length m in {k-1, k, k+1} against sole admin A and against
      a non-admin control user U, interleaved with successful logins verifying reset to 0.
input_partitions:
  - "Concurrent DELETE A || DELETE B when A, B are the only admins"
  - "Concurrent Policy(A, IsAdmin=false) || Policy(B, IsAdmin=false)"
  - "Concurrent DELETE A || Policy(B, IsAdmin=false)"
  - "Sequential k bad passwords against sole admin A (LoginAttemptsBeforeLockout=3)"
  - "Control: sequential k bad passwords against non-admin U (must lock out, counter == k)"
  - "Control: admin with LoginAttemptsBeforeLockout = -1 (null -> never locks out)"
trigger_evidence: >
  Part 1: overlapping wall-clock intervals for both admin-removing requests with >= 1 returning 204.
  Part 2: k-th failed AuthenticateByName returns 401 and lockout log fires (or counter >= k).
oracle: >
  Independent SQLite / API-key observation after each step:
  - Part 1: COUNT(*) of enabled administrators in DB MUST be >= 1.
  - Part 2a: Enabled administrator count >= 1 (if lockout-protection policy holds).
  - Part 2b: After m sequential failures (no concurrency), `InvalidLoginAttemptCount == m` exactly.
smallest_plausible_counterexample: >
  (Hypothetical) (1) Concurrent Demote(A) || Demote(B) both see adminCount==2 outside any global
  lock and both commit IsAdministrator=false -> 0 admins left.
  (2) Sole admin with threshold=3 receives 3 wrong passwords -> IsDisabled=true (0 enabled admins)
      AND InvalidLoginAttemptCount reads 4 instead of 3.
positive_control: >
  Non-admin control with threshold=3 MUST disable after 3 wrong passwords (proving lockout fires);
  unpatched double-write counter produces 4 instead of 3.
negative_control: >
  Sequential DELETE A then DELETE B rejects B leaving 1 admin; admin with threshold -1 stays enabled;
  oracle accepts.
disconfirming_test: >
  Run 3 wrong passwords on sole admin (threshold 3) and inspect Policy.IsDisabled +
  InvalidLoginAttemptCount via API key; run 200 barrier pairs / RewindVM forks for Part 1.
exclusion_criteria: >
  Exclude custom IAuthenticationProvider plugins overriding password checks; exclude concurrent
  bad-login bursts from exact counter check (Part 2b is sequential).
reproduction: >
  Integration test with API key for Part 2; RewindVM / barrier harness for Part 1.
schedule_variation:
  permitted_outcomes: "For concurrent Part 1 pairs: {A succeeds & B fails}, {B succeeds & A fails}, or {both fail}. {both succeed} leaving 0 admins is FORBIDDEN."
  overlap_witness: "Overlapping wall-clock intervals [start, end] for both admin-removing requests."
  replay_conditions: "Fresh 2-admin DB per trial; RewindVM deterministic single-vCPU schedule forks."
results: []
review: pending
```
