[← Property Catalogue Index](../property-catalog.md) · [← PROP-21](PROP-21-administrator-survival-lockout-concurrent-mutations.md) · [PROP-23 →](PROP-23-websocket-async-disposal-send-serialization-cleanup.md)

# `PROP-22` — Credential Change & Admin Password Reset Session/Token Revocation Consistency

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `5/6` (Impact `2`, Strength `1`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-01-P07 (Anthropic claude-opus-5-5)](../discovery/submissions/researcher-01.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-22
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security / session & token invalidation consistency across credential-mutation paths
provenance:
  independent_origins:
    - RESEARCHER-01-P07 (Anthropic claude-opus-5-5)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 incorporated critic-openai-a's two refinements:
    (1) Narrowed admin reset partition to non-admin target users (UserManager.ChangePassword
        intentionally throws when resetting an administrator to an empty password at L438-440);
    (2) Strengthened oracle to verify BOTH token rejection (401 on /Users/Me) AND Device row
        removal in SQLite/Devices table.
source_evidence:
  - Jellyfin.Api/Controllers/UserController.cs :: UpdateUserPassword (L270-319) — ResetPassword=true branch (L291-294) calls ResetPassword WITHOUT RevokeUserTokens, whereas normal password-change branch (L311-315) calls _sessionManager.RevokeUserTokens(user.Id, currentToken)
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: ResetPassword, ChangePassword (L419-449)
  - Emby.Server.Implementations/Session/SessionManager.cs :: RevokeUserTokens (L1862-1878)
expectation: >
  After any successful (HTTP 204) credential change or reset on POST /Users/Password for a
  non-admin user U (whether self password change, admin password change, or admin
  ResetPassword=true), every AccessToken issued for U prior to the change — except the caller's
  own token if U performed a self-change — MUST be rejected (HTTP 401) on subsequent authenticated
  requests AND its corresponding Device row MUST be removed from the Devices store.
basis: inferred
alternative: >
  An admin password reset (`ResetPassword=true`, setting an empty password so the user can set a
  new one) could intentionally preserve active sessions as a convenience; however, during account
  compromise incident response, admins routinely reset credentials expecting attacker tokens to be
  revoked immediately, matching the password-change, disable, and delete branches.
priority_and_reason: >
  High (5/6). Compromised tokens survive an admin password reset completely intact, leaving an
  attacker logged in indefinitely.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 2, total: 5 }
recommended_skills: [hegel]
preconditions: >
  Non-admin user U holding two live tokens T1 (DeviceId D1) and T2 (DeviceId D2, including
  QuickConnect-issued token partition); Admin A holding token T_admin.
generator: >
  Vary credential-mutation action in {U self-change using T1, Admin change U's password using T_admin,
  Admin ResetPassword=true for U using T_admin}; probe T1, T2, and Devices table before and after.
input_partitions:
  - "Self password change by U with T1 (control: T2 revoked -> 401 & deleted, T1 kept -> 200)"
  - "Admin password change for U (both T1 and T2 revoked -> 401 & deleted; T_admin kept)"
  - "Admin ResetPassword=true for non-admin U (both T1 and T2 probed -> suspected violation)"
  - "QuickConnect-issued token as T2 under Admin ResetPassword=true"
trigger_evidence: >
  POST /Users/Password returned HTTP 204 AND AuthenticateByName(U, oldPassword) now fails (401),
  proving credentials actually mutated.
oracle: >
  Probe every pre-existing token of U (excluding caller token on self-change) against GET /Users/Me
  AND inspect Devices table:
  - Every non-caller token of U MUST return HTTP 401;
  - Every non-caller Device row for U MUST be absent from Devices;
  - On self-change, caller token T1 MUST still return HTTP 200.
smallest_plausible_counterexample: >
  (Hypothetical) Non-admin U has live tokens T1, T2. Admin calls POST /Users/Password?userId=U
  {"ResetPassword": true} -> returns 204. GET /Users/Me with T1 and T2 both still return HTTP 200
  and both Device rows remain in SQLite.
positive_control: >
  Self-change partition MUST revoke T2 (401); if T2 stays 200 there, harness is broken.
negative_control: >
  Self-change preserves caller token T1 (200) while revoking T2 (401); oracle accepts.
disconfirming_test: >
  Run Admin ResetPassword=true for non-admin U holding tokens T1, T2, then probe /Users/Me and
  Devices table for T1 and T2.
exclusion_criteria: >
  Exclude admin target users on ResetPassword=true (empty admin password intentionally throws);
  exclude custom auth providers overriding ChangePassword.
reproduction: >
  Integration test logging U in on two distinct DeviceIds, executing POST /Users/Password with
  ResetPassword=true as Admin, and probing old tokens + Devices table.
results: []
review: pending
```
