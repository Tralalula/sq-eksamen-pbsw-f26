[← Property Catalogue Index](../property-catalog.md) · [← PROP-19](PROP-19-quickconnect-redemption-replay-authorization-atomicity.md) · [PROP-21 →](PROP-21-administrator-survival-lockout-concurrent-mutations.md)

# `PROP-20` — QuickConnect Token Issuance Policy Parity (Disabled User & Parental Schedule)

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `1`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-01-P03 (Anthropic claude-opus-5-5)](../discovery/submissions/researcher-01.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-20
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Policy enforcement parity across authentication entry points
provenance:
  independent_origins:
    - RESEARCHER-01-P03 (Anthropic claude-opus-5-5)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 narrowed per critic-openai-a: elevated Disabled-User QuickConnect token issuance as the
    primary invariant (remote-access parity is weaker because AuthorizeRequest lacks the initiating
    device's RemoteEndPoint), and made the "lift restriction and probe pre-minted token" check mandatory.
source_evidence:
  - 'Emby.Server.Implementations/Session/SessionManager.cs :: AuthenticateDirect / AuthenticateNewSessionInternal(enforcePassword: false) (L1711-1782) — skips UserManager.AuthenticateUser (IsDisabled, EnableRemoteAccess, IsParentalScheduleAllowed), checking only CanAccessDevice and MaxActiveSessions'
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: AuthenticateUser (L623-650)
  - Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: AuthorizeRequest (L154-161) — does not populate RemoteEndPoint
  - Emby.Server.Implementations/HttpServer/Security/AuthService.cs :: Authenticate (L21-41)
  - Jellyfin.Api/Auth/DefaultAuthorizationPolicy/DefaultAuthorizationHandler.cs (L41-94)
expectation: >
  (1) Disabled-User Guard (Primary): QuickConnect authorization (`POST /QuickConnect/Authorize?userId=U`)
  MUST NOT mint a persistent Device row or return an AccessToken for a user U with `IsDisabled == true`
  (where `AuthenticateByName` refuses login on disabled-user policy). In particular, no token
  pre-minted while U was disabled may silently become valid when an admin later re-enables U.
  (2) Parental-Schedule Guard (Secondary): QuickConnect authorization for a user U outside their
  permitted `AccessSchedules` MUST NOT mint a dormant token that activates without re-approval
  when the schedule window opens or works on `ValidateParentalSchedule=false` endpoints.
basis: inferred
alternative: >
  Because `AuthService.Authenticate` rejects disabled users on subsequent requests, minting a token
  while disabled might be viewed as harmless until the user is re-enabled. However, creating a
  persisted Device row, logging session activity, consuming a `MaxActiveSessions` slot, and
  activating an unapproved dormant token upon re-enablement violates login policy parity.
priority_and_reason: >
  High (5/6). Plain access-control parity gap reachable by routine admin approval of a QuickConnect
  code for a disabled or schedule-restricted child account.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 2, total: 5 }
recommended_skills: [hegel]
preconditions: >
  QuickConnect enabled; Admin A logged in; User U configured with IsDisabled=true (primary) or
  closed AccessSchedules (secondary); client C initiates QuickConnect.
generator: >
  For each policy restriction in {IsDisabled=true, AccessSchedules_closed, unrestricted_control}:
  first verify AuthenticateByName(U, correctPassword) fails on policy (proving restriction active),
  then Admin A authorizes QuickConnect for userId=U, client C redeems, then Admin lifts restriction
  and client C probes GET /Users/Me with redeemed token.
input_partitions:
  - "Disabled user (IsDisabled=true) -> Authorize -> Redeem -> re-enable U -> probe /Users/Me"
  - "Parental schedule closed -> Authorize -> Redeem -> open schedule -> probe /Users/Me"
  - "Unrestricted user control -> both AuthenticateByName and QuickConnect succeed"
trigger_evidence: >
  AuthenticateByName(U, validPassword) returned 401/403 with policy rejection BEFORE QuickConnect
  Authorize was invoked for U.
oracle: >
  Violation if QuickConnect Authorize returns true and creates a Device row / AccessToken for a
  disabled (or schedule-blocked) user, OR if that token returns HTTP 200 on GET /Users/Me once the
  restriction is later lifted without a new authorization.
smallest_plausible_counterexample: >
  (Hypothetical) U.IsDisabled=true -> AuthenticateByName fails -> Admin POST /QuickConnect/Authorize?code=c&userId=U
  returns true -> Redeem returns AccessToken T -> Admin sets U.IsDisabled=false -> GET /Users/Me
  with T returns HTTP 200 without re-authorization.
positive_control: >
  Current AuthenticateNewSessionInternal(enforcePassword:false) skipping AuthenticateUser must be
  flagged when Redeem yields a Device token that later works upon re-enabling U.
negative_control: >
  Unrestricted user U succeeds on both AuthenticateByName and QuickConnect; oracle accepts.
disconfirming_test: >
  Run the Disabled-User sequence end-to-end and verify whether Authorize rejects and 0 Device rows
  are created for U.
exclusion_criteria: >
  Exclude remote-access parity unless RemoteEndPoint is explicitly propagated on a documented path;
  exclude trials where AuthenticateByName did not fail first (restriction not active).
reproduction: >
  Integration test via JellyfinApplicationFactory configuring U via UpdateUserPolicy then running
  QuickConnect Initiate -> Authorize -> Redeem -> lift policy -> GET /Users/Me.
results: []
review: pending
```
