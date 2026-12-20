# Jellyfin 12.4.0 property proposals from researcher-01, Round 1

I'm proposing seven properties. Five are about authentication and sessions, one is about parental controls on library listings, and one is about how locking accounts after failed logins interacts with admin rules. I didn't run anything, so every result is empty and every review is pending. Each worksheet below gives the paths, symbols and line ranges I read in `target/`. The counterexamples are hypothetical.

The three that look most likely to matter:
- **QuickConnect secret replay (P01):** the server never deletes a secret after it is redeemed. Anyone holding the secret can fetch the same access token again for about 10 minutes.
- **Password reset leaves old tokens working (P07):** when an admin resets a user's password, that user's existing tokens are not revoked. A normal password change does revoke them.
- **Logout ends another user's session (P04):** logging a device out ends every live session with that device ID, whichever user owns it. A code comment says sessions are keyed per user specifically to keep users apart.

Coverage was uneven. I read QuickConnect, the login and token code, the session manager, the user controller and the authorization handlers in full. I only read part of the parental-control code, and I did not read SyncPlay, the item-access handlers or the API-key endpoints.

```yaml
id: RESEARCHER-01-P01
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Security / QuickConnect credential lifecycle
source_evidence:
  - target/Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: GetAuthorizedRequest (L173-184) – TryGetValue on _authorizedSecrets, never TryRemove
  - target/Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: AuthorizeRequest (L136-170) – stores (UtcNow, AuthenticationResult) keyed by secret
  - target/Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: ExpireRequests (L198-229) – only time-based removal (Timeout = 10 min)
  - target/Jellyfin.Api/Controllers/UserController.cs :: AuthenticateWithQuickConnect (L245-259) – unauthenticated endpoint returning the stored AuthenticationResult
  - target/Jellyfin.Api/Controllers/QuickConnectController.cs :: GetQuickConnectState (L77-94) – unauthenticated status lookup by secret
expectation: >
  Once an authorized QuickConnect secret has been redeemed via POST /Users/AuthenticateWithQuickConnect,
  any later redemption with the same secret must fail (404/401) and must not return an AccessToken.
  At most one AuthenticationResult (AccessToken) is ever handed out per authorized secret.
basis: inferred   # one-time "device code" semantics are implied by the flow; the code does not document reuse
alternative: >
  Redemption may be deliberately idempotent for 10 minutes so a client that lost the HTTP reply can retry.
  Under that reading the property shrinks to "redemption is bounded by the 10-minute window and always returns
  the same token". That bounded version is recorded under exclusion_criteria.
priority_and_reason: >
  High. The secret is a bearer credential sent in query strings (GET /QuickConnect/Connect?secret=), so it can
  end up in proxy and access logs. Replaying it within 10 minutes gives a full user AccessToken with no password
  and no second approval. There is no existing test on the reuse path
  (QuickConnectManagerTests covers only disabled and unknown-secret cases).
preconditions: QuickConnectAvailable=true; one non-admin user U exists; client C supplies full MediaBrowser auth header (DeviceId, Device, Client, Version).
generator: >
  Sequence generator over actions {Initiate, Poll(secret), Authorize(code as U), Redeem(secret), AdvanceClock(Δ)}
  with Δ drawn from {0, 30s, 9m59s, 10m01s, 11m01s}. Redeem is repeated k ∈ {1,2,5} times, from the same and from different source IPs and auth headers.
input_partitions:
  - single redeem (baseline)
  - repeated redeem from the same client headers
  - repeated redeem from a different DeviceId/IP (attacker replay)
  - redeem just before and just after the 10 min authorized-secret expiry
  - redeem after the original device has logged out (DELETE token)
stateful_sequence:
  initial_model: "{pending:{}, authorized:{}, redeemed:{}}"
  transitions:
    - "Initiate -> pending[code]=secret"
    - "Authorize(code) [code in pending, not authenticated] -> authorized[secret]=token"
    - "Redeem(secret) [secret in authorized, not in redeemed] -> return token; redeemed+=secret"
    - "Redeem(secret) [secret in redeemed] -> expect rejection"
  reset: restart server (in-memory dictionaries) and wipe the Devices table
  first_observation_point: HTTP response of the second Redeem
trigger_evidence: >
  The first Redeem returns 200 with an AccessToken T, and the server log shows
  "Authorizing device with code {Code} to login as user {UserId}". The rule is exercised only when a second Redeem with the
  identical secret is sent while the first is already acknowledged.
oracle: >
  Independent model: the set of secrets already redeemed, tracked by the harness. Verdict: violation if any Redeem
  whose secret is in the model's redeemed set returns 200 with a non-empty AccessToken. Tolerance: none.
  Additional check: GET /Users/Me with the replayed token returns U's DTO, which shows the token is live.
smallest_plausible_counterexample: "(hypothetical) Initiate -> Authorize -> Redeem => 200 {AccessToken:T}; Redeem (other IP) => 200 {AccessToken:T}"
positive_control: A mutated manager that returns the stored result for any secret prefix must be flagged on the second Redeem.
negative_control: Redeem with an unknown secret returns 404 "Unable to find request" and the check records it as a correct rejection.
disconfirming_test: Two consecutive Redeem calls at Δ=0. If the second returns 404 the property holds for this build.
exclusion_criteria: >
  Mark inconclusive if QuickConnect is disabled, if Authorize failed (for example MaxActiveSessions was hit), or if the clock
  advanced past 10 minutes between the calls (expiry then explains the rejection). If the product says idempotent redemption is intended,
  revise to "after the 10 min window redemption fails and the token is the same on every redeem".
reproduction: Integration test using JellyfinApplicationFactory (tests/Jellyfin.Server.Integration.Tests) with QuickConnectAvailable enabled.
results: []
review: pending
```

```yaml
id: RESEARCHER-01-P02
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Concurrency / QuickConnect authorization atomicity
source_evidence:
  - target/Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: AuthorizeRequest (L141-165) – check result.Authenticated, then await AuthenticateDirect, and only after that set Authenticated=true. No lock.
  - target/Emby.Server.Implementations/Session/SessionManager.cs :: GetAuthorizationToken (L1784-1813) – logs out existing device tokens for (DeviceId, UserId), then CreateDevice
  - target/Jellyfin.Api/Controllers/QuickConnectController.cs :: AuthorizeQuickConnect (L104-120)
expectation: >
  For one pending code, concurrent Authorize calls must produce exactly one successful authorization that mints a token.
  Every other call must fail with "Request is already authorized" (InvalidOperationException). After both calls settle,
  the token returned by Redeem(secret) must be a live device token, and exactly one Device row exists for the request's DeviceId.
basis: inferred   # the explicit "already authorized" guard shows intent to authorize once
alternative: >
  Both calls may succeed. The second call's GetAuthorizationToken logs out the first token, so only one token stays live.
  That could be treated as benign. It turns into a violation if the user IDs differ (admin authorizes as user X while user Y also
  authorizes): _authorizedSecrets is last-writer-wins, so the device logs in as whichever user wrote last.
priority_and_reason: >
  Medium-high. A check-then-act race across an await. The user the device ends up logged in as is decided by timing,
  and a token can be handed out that was already revoked.
preconditions: QuickConnect enabled. Two authenticated callers: admin A and user B, or two A sessions.
generator: Fire N∈{2,4,8} parallel POST /QuickConnect/Authorize?code=c with userId mixes {all same, A vs B}, then one Redeem.
input_partitions:
  - same user, parallel
  - different users (admin specifying userId=X vs user B self)
  - serial control (second call after first returns)
schedule_variation:
  permitted_outcomes: "exactly one 200 true; others 500/400 with 'already authorized'; Redeem returns token of the single winner; that token valid"
  overlap_witness: server log contains two "Creating new access token" lines for the same DeviceId inside one Authorize window, or client intervals overlap and both return 200
  replay_conditions: add an artificial delay inside AuthenticateDirect (test double for ISessionManager) to widen the window. Repeat 200 times per partition.
trigger_evidence: At least two Authorize requests whose client intervals overlap, with log evidence that both passed the Authenticated check (two AuthenticateDirect invocations).
oracle: >
  Count of 200-true responses (must equal 1). Number of Device rows for the DeviceId (must equal 1). Redeemed token accepted by GET /Users/Me
  (must be 200), and the returned user equals the user of the single successful Authorize.
smallest_plausible_counterexample: "(hypothetical) Two parallel Authorize(code) as A and as B both return true; Redeem yields B's token while A's call also reported success."
positive_control: With a mock AuthenticateDirect that delays 200 ms, a lock-free implementation must show two successes. The oracle must flag it.
negative_control: Serial Authorize, Authorize gives one success, one "already authorized", and a valid token.
disconfirming_test: 1,000 parallel trials with an injected delay, zero double successes, and a confirmed overlap witness in every trial.
exclusion_criteria: Trials with no overlap witness are excluded. MaxActiveSessions rejections are recorded separately.
reproduction: Unit-level using QuickConnectManager with a fake ISessionManager (pattern from QuickConnectManagerTests), plus an integration replay.
results: []
review: pending
```

```yaml
id: RESEARCHER-01-P03
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Policy enforcement parity between login paths
source_evidence:
  - target/Emby.Server.Implementations/Session/SessionManager.cs :: AuthenticateDirect / AuthenticateNewSessionInternal(enforcePassword:false) (L1711-1782) – skips UserManager.AuthenticateUser and checks only CanAccessDevice and MaxActiveSessions
  - target/Jellyfin.Server.Implementations/Users/UserManager.cs :: AuthenticateUser (L623-650) – IsDisabled, EnableRemoteAccess and IsParentalScheduleAllowed checks
  - target/Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs :: AuthorizeRequest (L154-161) – RemoteEndPoint not set
  - target/Jellyfin.Api/Helpers/RequestHelpers.cs :: GetUserId (L67-85) – admin may target any userId
  - target/Emby.Server.Implementations/HttpServer/Security/AuthService.cs :: Authenticate (L21-41) – later requests reject disabled users
  - target/Jellyfin.Api/Auth/DefaultAuthorizationPolicy/DefaultAuthorizationHandler.cs (L41-94)
expectation: >
  No login path issues an AccessToken (no Device row, no AuthenticationResult) for user U while password login for U would be
  refused on policy grounds (U disabled, U outside an allowed access schedule, or U remote without EnableRemoteAccess).
  QuickConnect (AuthenticateDirect) must refuse in exactly the cases where AuthenticateByName refuses for policy reasons.
basis: inferred   # parity between login paths; nothing documents QuickConnect as a policy bypass
alternative: >
  Issuing the token may be harmless because every later request passes AuthService (disabled check) and DefaultAuthorizationHandler
  (remote and schedule checks). Under that view only the observable effects matter. But the token persists, the session is created
  (LogSessionActivity) and the user's MaxActiveSessions slot is consumed. The token also becomes usable as soon as the admin re-enables
  the user or the schedule window opens. The schedule is not checked on handlers with ValidateParentalSchedule=false.
priority_and_reason: Medium-high. A plain access-control parity gap that a typical admin action (approving a code on behalf of a child account) can reach.
preconditions: Admin A logged in. User U with one of {IsDisabled=true, AccessSchedules excluding now, EnableRemoteAccess=false}. QuickConnect enabled. Client C initiates.
generator: Cross product of policy restriction × login path {AuthenticateByName with correct password, QuickConnect authorized by admin with userId=U, QuickConnect authorized by U itself where U can authenticate}.
input_partitions:
  - disabled user
  - parental schedule closed
  - remote-access-disabled user with client from non-LAN IP
  - unrestricted user (control)
trigger_evidence: For each restricted U, AuthenticateByName with the correct password returns 401/403 with the policy message (proves the restriction is active). The QuickConnect Authorize call is then sent with userId=U.
oracle: >
  Independent verdict table: allowed(U, path) = allowed(U, AuthenticateByName). Violation if QuickConnect Authorize returns true and Redeem returns an
  AccessToken, or a Device row for U is created, while AuthenticateByName was refused for the same policy. Then check whether that token
  starts working once the restriction is lifted, without any new approval.
smallest_plausible_counterexample: "(hypothetical) U.IsDisabled=true; admin POST /QuickConnect/Authorize?code=c&userId=U -> true; Redeem -> 200 AccessToken; admin re-enables U; GET /Users/Me with token -> 200."
positive_control: A build that removes the IsDisabled check from AuthenticateUser must make AuthenticateByName succeed. The harness then classifies the trigger as missing, not as a pass.
negative_control: Unrestricted U, both paths succeed and the check accepts.
disconfirming_test: For every restricted partition the QuickConnect Authorize returns an error and no Device row is created.
exclusion_criteria: Inconclusive if AuthenticateByName did not refuse (restriction not set up), or if Authorize failed for an unrelated reason (MaxActiveSessions, device access).
reproduction: Integration test, admin token + UpdateUserPolicy to set restrictions, then the QuickConnect flow.
results: []
review: pending
```

```yaml
id: RESEARCHER-01-P04
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Multi-user isolation of live sessions
source_evidence:
  - target/Emby.Server.Implementations/Session/SessionManager.cs :: GetSessionKey (L478-482) – comment says the user is part of the key so one user cannot take over another's client/device pair
  - target/Emby.Server.Implementations/Session/SessionManager.cs :: Logout(Device) (L1836-1859) – ends all Sessions whose DeviceId matches, with no UserId filter
  - target/Emby.Server.Implementations/Session/SessionManager.cs :: GetAuthorizationToken (L1784-1813) – re-login of the same user on a DeviceId calls Logout(existing)
  - target/Emby.Server.Implementations/Session/SessionManager.cs :: RevokeUserTokens (L1862-1878)
  - target/Jellyfin.Api/Controllers/UserController.cs :: UpdateUserPolicy (L442-452) and DeleteUser (L163) – call RevokeUserTokens
expectation: >
  Logout, re-login or token revocation for user B on DeviceId D must not end, remove or reset the live session of a different
  user A that uses the same DeviceId D. A's session (same Session.Id, PlayState, NowPlayingItem) stays in GET /Sessions.
basis: inferred   # the code comment on GetSessionKey asserts per-user session identity
alternative: >
  Device-wide termination could be intended. A shared TV that "logs out" might be meant to end every user on it. If so,
  that contradicts the per-user key design and should be documented. Clients that randomize DeviceId per user never share D.
priority_and_reason: >
  Medium-high. One user can end another user's playback and session state (including closing live streams through OnSessionEnded)
  by reusing a DeviceId, which travels in a header and is not bound to the token. Admin revocation of B also hits A on shared devices.
preconditions: Users A and B. Both authenticate with the same Client and DeviceId D but different tokens. A reports playback (PlayState populated).
generator: Action menu for B {Login(D), Relogin(D), POST /Sessions/Logout, admin disables B, admin changes B's password, admin deletes B}. A stays idle or playing.
input_partitions:
  - same Client+DeviceId, different users
  - same DeviceId, different Client
  - distinct DeviceIds (control)
stateful_sequence:
  initial_model: "sessions = {(A,D): playing item I}, {(B,D)}"
  transitions:
    - "B.Relogin(D) -> (B,D) replaced; (A,D) unchanged"
    - "B.Logout -> (B,D) removed; (A,D) unchanged"
  reset: restart server and clear the Devices table
  first_observation_point: GET /Sessions (admin) immediately after B's action, before A sends any request
trigger_evidence: Server log "Logging out access token" for B's device while A's session Id is present in GET /Sessions just before the action.
oracle: >
  Using an admin token, snapshot A's session (Id, UserId, NowPlayingItem.Id, PlayState.PositionTicks) before and after B's action.
  Violation if A's Session.Id disappears or PlayState is reset while A did nothing. A's own token must still return 200 on /Users/Me.
smallest_plausible_counterexample: "(hypothetical) A plays item I on D; B logs in on D twice; second login calls Logout(B's device) which ReportSessionEnded(A's session) -> A missing from /Sessions."
positive_control: In the distinct-DeviceId control, removing A's session would be a violation the oracle must flag. Use a mutant Logout that ends all sessions.
negative_control: B's own session disappears after B logs out, which the oracle accepts.
disconfirming_test: All partitions with a shared DeviceId keep A's session intact across 50 sequences.
exclusion_criteria: Exclude cases where A's session expired from inactivity (idle timeout) during the window. Record the session-activity timestamps.
reproduction: Integration test with two users and an explicit Authorization header DeviceId.
results: []
review: pending
```

```yaml
id: RESEARCHER-01-P05
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Admin-availability invariants under the lockout path
source_evidence:
  - target/Jellyfin.Api/Controllers/UserController.cs :: UpdateUserPolicy (L427-452) – "Administrators cannot be disabled", "at least one enabled user"
  - target/Jellyfin.Server.Implementations/Users/UserManager.cs :: AuthenticateUser lockout branch (L678-704) – SetPermission(IsDisabled,true) with no admin or last-enabled guard
  - target/Jellyfin.Server.Implementations/Users/UserManager.cs :: UpdatePolicyAsync (L862-877) – 0 becomes 3, -1 becomes null
  - target/Jellyfin.Server.Implementations/Users/UserManager.cs :: DeleteUserAsync (L388-408) – last-admin guard
expectation: >
  The invariants the API enforces ("an administrator is never disabled" and "at least one enabled administrator exists") hold
  after any sequence of public actions, including failed logins. Secondary rule: after the lockout fires,
  InvalidLoginAttemptCount equals the actual number of consecutive failures.
basis: inferred   # the invariants are enforced at the policy endpoint; the lockout path is a second writer of IsDisabled
alternative: >
  Locking out admins may be deliberate security hardening, with recovery through the CLI or database. Then the first rule only covers
  the API's policy path, and the product needs to document the recovery path. The counter part (expected n, may observe n+1 because
  the in-memory ++ is persisted by SaveChanges and then ExecuteUpdate adds +1) stands either way.
priority_and_reason: >
  High consequence. An unauthenticated remote attacker who knows the admin username can permanently lock the only administrator
  with a few bad passwords, if the admin has a lockout threshold set (UpdatePolicyAsync maps 0 to 3).
preconditions: A single admin with LoginAttemptsBeforeLockout = k (set through the policy, with 0 meaning 3). No other admins.
generator: Sequence of AuthenticateByName with a wrong password repeated m ∈ {k-1, k, k+1}, optionally interleaved with correct logins.
input_partitions:
  - sole admin, threshold set
  - non-admin user (control, lockout expected)
  - admin with threshold -1 (null, no lockout expected)
  - two admins, lock one
stateful_sequence:
  initial_model: "failures=0, disabled=false, admins_enabled=1"
  transitions:
    - "BadLogin -> failures+=1; if failures>=k and user is not the sole admin then disabled=true"
    - "GoodLogin [not disabled] -> failures=0"
  reset: fresh database
  first_observation_point: GET /Users/{id} with an API key after each attempt (Policy.IsDisabled, InvalidLoginAttemptCount)
trigger_evidence: The k-th failed attempt is logged ("Disabling user ... due to ... unsuccessful login attempts") or the counter reaches k.
oracle: >
  Model-based: after each step, count admins with IsDisabled=false (API-key read of /Users). Violation if it drops to 0. Separately compare
  InvalidLoginAttemptCount with the model's failures (exact).
smallest_plausible_counterexample: "(hypothetical) sole admin, threshold 3: three bad passwords -> admin IsDisabled=true; zero enabled admins; counter reads 4."
positive_control: The non-admin partition must show disabled=true after k failures. If it doesn't, the trigger never fired.
negative_control: An admin with threshold -1 stays enabled after many failures, and the oracle accepts that.
disconfirming_test: The sole admin stays enabled after k+1 failures and the counter equals the number of failures.
exclusion_criteria: Inconclusive if a custom IAuthenticationProvider is installed, or if the threshold was not persisted (check the policy readback first).
reproduction: Integration test with an API key for observation.
results: []
review: pending
```

```yaml
id: RESEARCHER-01-P06
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Parental controls – SQL filter vs in-memory visibility agreement
source_evidence:
  - target/Jellyfin.Api/Controllers/ItemsController.cs :: GetItems (L592-629) – result from folder.GetItems/GetChildren, then GetBaseItemDtos(skipVisibilityCheck: true)
  - target/MediaBrowser.Controller/Entities/InternalItemsQuery.cs :: SetUser (L525-550) – strips "Other" from BlockUnratedItems; tags normalized with RemoveDiacritics+ToLowerInvariant
  - target/Jellyfin.Server.Implementations/Item/BaseItemRepository.QueryBuilding.cs :: ApplyParentalRestrictions (L587-646) – uses persisted InheritedParentalRatingValue/UnratedType and GetCleanValue tags; Person always passes AllowedTags
  - target/MediaBrowser.Controller/Entities/BaseItem.cs :: IsParentalAllowed / IsVisibleViaTags (L1898-2031) – live rating, sub-score tie rule, GetCleanValue, early "return true" when the parent is a UserRootFolder/UserView
  - target/src/Jellyfin.Extensions/StringExtensions.cs :: GetCleanValue (L159-176)
expectation: >
  For any restricted user U and any /Items query (ids, searchTerm, parentId, recursive, filters), every returned item i satisfies
  i.IsVisible(U) (the in-memory policy), and, for a recursive query of a library, every item with i.IsVisible(U) and matching the
  other filters is returned. The SQL path and the in-memory path agree.
basis: inferred   # the controller skips the in-memory visibility check because it assumes the SQL path is equivalent
alternative: >
  The two paths may legitimately differ for some categories (People exempt from AllowedTags, plain folders exempt from unrated blocking,
  library-level IsVisibleViaTags shortcut). Those are allowed differences and are listed in exclusion_criteria rather than counted as violations.
  The persisted rating (InheritedParentalRatingValue) can also lag behind a metadata edit until a refresh, which would be a staleness issue, not a policy disagreement.
priority_and_reason: High. A child account seeing restricted content is a direct failure of a user-visible safety feature, and the agreement is an assumption the code makes but never checks.
preconditions: Library with items carrying varied OfficialRating/CustomRating (including sub-ratings and unknown strings), tags with punctuation and diacritics ("Horror!", "Gewalt-ä"), tags on Series and CollectionFolder only. User U with MaxParentalRating, BlockedTags, AllowedTags and BlockUnratedItems drawn per trial.
generator: Random policy × random query shape. Generate tag pairs whose GetCleanValue collides but raw strings differ. Edit an item's rating through the API and query immediately (staleness partition).
input_partitions:
  - blocked tag with punctuation or diacritics variant
  - tag inherited only via a collection folder or series
  - rating equal to the max with a sub-score above or below the limit
  - unrecognized rating string with BlockUnratedItems
  - rating edited without a library refresh
  - searchTerm path (searchResultScores) vs plain path
trigger_evidence: At least one item in the fixture is hidden under U's policy by the in-memory oracle (non-trivial restriction), and the query's candidate set contains it before policy.
oracle: >
  Differential: for each result item load BaseItem via an admin/API-key call and evaluate IsParentalAllowed(U,false) in a test harness
  (independent of the SQL path). Separately use a hand-written expected visibility table for the fixture. Violation = a returned item
  that is not visible by the table (leak), or a missing visible item in a recursive full listing (over-block).
smallest_plausible_counterexample: "(hypothetical) U.MaxParentalRating=PG-13 score; episode rating edited from TV-PG to TV-MA via API; /Items?recursive=true still returns it because InheritedParentalRatingValue not recomputed."
positive_control: Inject a fixture item tagged exactly with the blocked tag. It must be absent, and a mutant without ApplyParentalRestrictions must be flagged.
negative_control: Unrestricted user, results match the fixture count.
disconfirming_test: 500 random policy and query pairs with zero disagreements, and every partition reached.
exclusion_criteria: People and item-by-name types under AllowedTags; folders under BlockUnratedItems; trials where the restriction hid nothing (trigger not reached).
reproduction: Integration test with a seeded library (tests/Jellyfin.Server.Integration.Tests) plus a direct BaseItem evaluation.
results: []
review: pending
```

```yaml
id: RESEARCHER-01-P07
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Credential change → token revocation consistency
source_evidence:
  - target/Jellyfin.Api/Controllers/UserController.cs :: UpdateUserPassword (L270-319) – ResetPassword branch (L291-294) does not call RevokeUserTokens; the change branch revokes all but the caller's token (L313-315)
  - target/Jellyfin.Server.Implementations/Users/UserManager.cs :: ResetPassword / ChangePassword (L419-449)
  - target/Emby.Server.Implementations/Session/SessionManager.cs :: RevokeUserTokens (L1862-1878)
  - target/Jellyfin.Api/Controllers/UserController.cs :: UpdateUserPolicy disabling path (L443-452) and DeleteUser (L163)
expectation: >
  After any successful credential change for user U (password change or reset, by U or by an admin), every AccessToken for U issued
  before the change, except the token of the request that made the change, is rejected (401) on the next authenticated request.
basis: inferred   # the change branch revokes tokens, which shows the intended rule; the reset branch is the outlier
alternative: >
  A reset might be considered a "help the user log in" action that should not kick active devices. Then the rule should be
  restricted to the change branch, and the reset behaviour documented. Also, the change branch keeps the caller's token, so an
  admin changing U's password keeps the admin's own token, which is correct because it doesn't belong to U.
priority_and_reason: High. When an account is compromised, an admin resetting the password expects the attacker's sessions to end. If they don't, the attacker keeps access.
preconditions: User U with tokens T1 (device X) and T2 (device Y). Admin A.
generator: Action ∈ {U changes own password with T1, admin changes U's password, admin resets U's password (ResetPassword=true), U resets own password if allowed} followed by probes with T1, T2.
input_partitions:
  - self change (control expected to revoke T2 and keep T1)
  - admin change
  - admin reset
  - QuickConnect-issued token as T2
stateful_sequence:
  initial_model: "tokens(U)={T1,T2}"
  transitions:
    - "CredentialChange(by token c) -> tokens(U) = tokens(U) ∩ {c}"
  reset: fresh database
  first_observation_point: GET /Users/Me with each old token, immediately after a 204 from /Users/Password
trigger_evidence: /Users/Password returns 204 and U's password hash changed (AuthenticateByName with the old password now fails).
oracle: Probe each old token against /Users/Me. Expected 401 for every token not equal to the caller's token. Any 200 is a violation.
smallest_plausible_counterexample: "(hypothetical) admin POST /Users/Password?userId=U {ResetPassword:true} -> 204; GET /Users/Me with T2 -> 200."
positive_control: In the self-change partition, T2 must become 401. If T2 still returns 200 there, the harness or the observation point is broken.
negative_control: The caller's own token stays valid after a self change, and the oracle accepts that.
disconfirming_test: Every partition, including admin reset, yields 401 for every old token of U.
exclusion_criteria: Inconclusive if the change returned a non-204, or if a custom auth provider ignores ChangePassword.
reproduction: Integration test with two logins for U on distinct DeviceIds.
results: []
review: pending
```

## Open Product Questions
1. **QuickConnect replay:** Is redeeming a QuickConnect secret meant to work only once, or to be repeatable for 10 minutes (P01)? Should `/QuickConnect/Connect` take the secret in the query string, where it can end up in logs?
2. **QuickConnect and user restrictions:** Should an admin be able to approve a QuickConnect code for a user who is disabled, outside their allowed hours, or blocked from remote access (P03)?
3. **Shared device IDs:** Is "log out device D" supposed to end every user's session on D? The `GetSessionKey` comment says sessions are isolated per user (P04).
4. **Admin lockout:** Should failed logins be able to lock out the only administrator? If yes, what is the supported recovery path (P05)?
5. **Password reset:** Should an admin password reset revoke the user's tokens, as a password change does (P07)?
6. **Stale ratings:** Is it acceptable that SQL filtering uses a stored inherited rating that may be out of date until a refresh (P06)?

## Coverage Gaps
- `QuickConnectManagerTests` only covers the disabled, unknown-secret and unknown-code paths. Nothing tests secret reuse, concurrent Authorize calls, or code collisions. `GenerateCode` gives 900,000 possible values, and `_currentRequests[code] = result` overwrites any pending request with the same code without a check.
- Streaming routes (`VideosController.GetVideoStream`, `AudioController.GetAudioStream`) have no `[Authorize]`. `StreamingHelpers.GetStreamingState` (L110, L129) loads items without a user-visibility check. This may be a legacy design choice, so I didn't propose it, but no test in the packet covers per-user access on this path.
- `GET /Users/{userId}` is guarded only by `Policies.IgnoreParentalControl`, with no check that the caller is that user or an admin. I didn't check whether the policy handler restricts this, so cross-user reads of user details (including the user's Policy) are unverified.
- The lockout counter appears to be persisted twice when lockout fires (an in-memory increment saved by `SaveChanges`, then `ExecuteUpdate` adds 1). No test covers the counter's value after lockout.
- `GetPublicUsers`' device and network filtering, and the API-key "unrestricted" shortcut in `DefaultAuthorizationHandler`, have no property tests in the packet.
- Not explored, which limits this round's coverage: SyncPlay group isolation, `AnonymousLanAccessHandler`, `LocalAccessOrRequiresElevationHandler`, and the Library and Item-access handlers.
