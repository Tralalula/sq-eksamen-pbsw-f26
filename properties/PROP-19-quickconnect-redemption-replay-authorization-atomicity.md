[← Property Catalogue Index](../property-catalog.md) · [← PROP-18](PROP-18-syncplay-waiting-state-retention-broadcast.md) · [PROP-20 →](PROP-20-quickconnect-token-issuance-policy-parity.md)

# `PROP-19` — QuickConnect Single-Use / Bounded-Replay Redemption & Concurrent Authorization Atomicity

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `2`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$hegel`, `$rewindvm`
- **Independent origin(s)**: [RESEARCHER-01-P01 (Anthropic claude-opus-5-5)](../discovery/submissions/researcher-01.md); [RESEARCHER-01-P02 (Anthropic claude-opus-5-5)](../discovery/submissions/researcher-01.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-19
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security & concurrency atomicity in QuickConnect secret lifecycle
provenance:
  independent_origins:
    - RESEARCHER-01-P01 (Anthropic claude-opus-5-5)
    - RESEARCHER-01-P02 (Anthropic claude-opus-5-5)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 merged QuickConnect replay and concurrent authorization under one domain workflow while
    incorporating critic-openai-a's two essential fixes:
    (1) Count Device rows per `(UserId, DeviceId)` (not bare `DeviceId`, since distinct users may
        legitimately share a DeviceId);
    (2) Always probe returned tokens against `/Users/Me` and explicitly distinguish one-time
        redemption vs idempotent same-token retry vs duplicate token minting.
source_evidence:
  - Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: AuthorizeRequest (L136-169) — lock-free check-then-act on `result.Authenticated` across `await _sessionManager.AuthenticateDirect`, writing `_authorizedSecrets[result.Secret]` last-writer-wins
  - Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: GetAuthorizedRequest (L173-184), ExpireRequests (L198-229) — reads `_authorizedSecrets.TryGetValue` without removing the secret; only expires after 10 min
  - Jellyfin.Api/Controllers/UserController.cs :: AuthenticateWithQuickConnect (L245-253)
  - Jellyfin.Api/Controllers/QuickConnectController.cs :: AuthorizeQuickConnect (L104-120), GetQuickConnectState (L77-85)
expectation: >
  For any pending QuickConnect code C with secret S:
  (1) Authorization Atomicity: When k >= 2 concurrent POST /QuickConnect/Authorize?code=C calls
  race (same user or different users, e.g., admin specifying userId=X vs user Y self), at most
  ONE call may invoke AuthenticateDirect and succeed; all competing calls MUST fail as already
  authorized, only the single winning user's identity may be bound to S, and at most one Device
  row may be created for `(WinnerUserId, DeviceId)`.
  (2) Redemption Replay Safety: Once S is redeemed via POST /Users/AuthenticateWithQuickConnect
  returning a live AccessToken T (verified via GET /Users/Me -> 200), a subsequent redemption of
  S MUST fail (404/401) rather than handing out a live token again (or, if product explicitly
  designates idempotent retry within 10 minutes, must NEVER mint a second token/Device row and
  must fail once expired).
basis: inferred
alternative: >
  For Part (2), idempotent redemption within the 10-minute window could be an intentional retry
  aid for flaky networks (tracked in Open Product Questions). For Part (1), there is no legitimate
  rationale for two concurrent Authorize calls on one code to both report success while silently
  racing last-writer-wins on which user the device logs into.
priority_and_reason: >
  High (5/6). Secret replay extends credential exposure window (especially when `/QuickConnect/Connect`
  passes secret in query strings); check-then-act authorization race lets timing decide which user
  account a device is logged into.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 1, total: 5 }
recommended_skills: [hegel, rewindvm]
preconditions: >
  QuickConnect enabled; two authenticated callers (Admin A and User B); unauthenticated client C
  calling POST /QuickConnect/Initiate.
generator: >
  (a) Replay suite: Initiate -> Authorize -> Redeem(S) -> Redeem(S) at delta=0s and after expiry,
      probing every returned token with GET /Users/Me;
  (b) Concurrency suite: k in {2, 4} parallel Authorize(code=C) calls with user mixes {same user,
      Admin targeting X vs User B self}, followed by Redeem(S) and GET /Users/Me.
input_partitions:
  - "Initiate -> Authorize -> Redeem(S) -> immediate second Redeem(S) (same & different IP)"
  - "2..4 parallel Authorize(code=C) as Admin(userId=X) vs User B"
  - "2..4 parallel Authorize(code=C) as same user A"
  - "Serial control: Authorize -> Authorize (second fails with already authorized)"
trigger_evidence: >
  (a) First Redeem returned 200 with live token verified on GET /Users/Me before second Redeem;
  (b) >= 2 parallel Authorize calls overlapped in wall-clock time (or passed line 146 under barrier/delay).
oracle: >
  - Concurrency: count of successful Authorize calls == 1; AuthenticateDirect invocation count == 1;
    Redeemed token accepted by GET /Users/Me returning the exact single winning UserId; Device row
    count for `(WinnerUserId, DeviceId)` == 1.
  - Replay: second Redeem returns 404/401 (no live token); record explicitly if 200 returns same
    live token vs newly minted token.
smallest_plausible_counterexample: >
  (Hypothetical) (a) Initiate -> Authorize -> Redeem => 200 {Token:T}; second Redeem => 200 {Token:T}
  (live on /Users/Me). (b) Parallel Authorize(code) as User A and User B both pass `if (result.Authenticated)`
  before await completes, both return 200 true, and Redeem returns B's token while A's call claimed success.
positive_control: >
  (a) Current GetAuthorizedRequest using TryGetValue without removal returns 200 live token twice;
  (b) Fake ISessionManager.AuthenticateDirect with 200ms barrier causes lock-free AuthorizeRequest
      to invoke AuthenticateDirect twice.
negative_control: >
  Serial Authorize then Authorize rejects the second call; unknown secret on Redeem returns 404;
  oracle accepts.
disconfirming_test: >
  Run 200 parallel Authorize trials with a 200ms barrier in fake ISessionManager plus immediate
  double-Redeem probe against /Users/Me.
exclusion_criteria: >
  Exclude trials with no overlap witness in the concurrency suite, trials where QuickConnect is
  disabled, or trials exceeding the 10-minute expiry window.
reproduction: >
  QuickConnectManager unit harness with barrier-delayed fake ISessionManager (Part 1) +
  JellyfinApplicationFactory integration test (Part 2).
schedule_variation:
  permitted_outcomes: "Exactly 1 Authorize succeeds; others fail as already authorized; Redeem yields winner's valid token."
  overlap_witness: "Two AuthenticateDirect calls active concurrently for the same code (or overlapping HTTP intervals)."
  replay_conditions: "Deterministic barrier in fake ISessionManager or RewindVM single-vCPU schedule fork."
results: []
review: pending
```
