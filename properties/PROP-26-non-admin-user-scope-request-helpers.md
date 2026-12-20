[← Property Catalogue Index](../property-catalog.md) · [← PROP-25](PROP-25-hls-keyframe-segmentation-mkv-clamp-fmp4-init.md) · [PROP-27 →](PROP-27-parental-control-sql-vs-visibility-leak-prevention.md)

# `PROP-26` — Non-Admin User-Scope Enforcement Across `RequestHelpers.GetUserId` Controller Paths

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-05-P06 (OpenAI gpt-5.4-2026-03-05)](../discovery/submissions/researcher-05.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

```yaml
id: PROP-26
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Horizontal privilege-escalation prevention across user-scoped API endpoints
provenance:
  independent_origins:
    - RESEARCHER-05-P06 (OpenAI gpt-5.4-2026-03-05)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated critic-deepseek's recommendation: split pure helper assertions from
    representative controller propagation checks (enumerating specific controllers like
    ItemsController, FilterController, UserLibraryController, SearchController) and narrowed to
    authenticated non-admin non-API-key users (excluding API-key Guid.Empty ambiguity).
source_evidence:
  - Jellyfin.Api/Helpers/RequestHelpers.cs :: GetUserId (L67-85) — throws SecurityException when a non-admin caller requests a userId differing from their authenticated claim
  - Jellyfin.Api/Controllers/ItemsController.cs, FilterController.cs, UserLibraryController.cs — callers flowing userId through RequestHelpers.GetUserId
  - tests/Jellyfin.Api.Tests/Helpers/RequestHelpersTests.cs
expectation: >
  For any authenticated non-administrator, non-API-key user U_self calling a user-scoped endpoint
  routed through RequestHelpers.GetUserId (specifically GET /Items, GET /Items/Filters,
  GET /Items/Filters2, GET /UserItems/{itemId}/UserData, GET /Search/Hints):
  (1) Supplying `userId == U_other` (where `U_other != U_self` and `U_other != Guid.Empty`) MUST
      fail with a security rejection (SecurityException / HTTP 403/401) and MUST NEVER invoke
      downstream query managers with `U_other`;
  (2) Supplying `userId == null`, `Guid.Empty`, or `U_self` MUST resolve strictly to `U_self`.
basis: documented
alternative: >
  API keys intentionally have unrestricted user scoping (including `Guid.Empty` for library-wide
  queries) and are explicitly excluded; administrators may legitimately target any `userId`.
priority_and_reason: >
  Important baseline security invariant (6/6 rubric; placed in Tier 3 because RequestHelpersTests
  already covers the helper directly, while controller-level wiring still warrants differential audit).
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Controller integration/unit harness for enumerated endpoints with non-admin principal U_self,
  distinct user U_other, and admin principal U_admin (control).
generator: >
  Cross-product of {enumerated controllers} x {userId in {null, Guid.Empty, U_self, U_other}} x
  {caller in {U_self (non-admin), U_admin (control)}}.
input_partitions:
  - "Non-admin U_self passes userId = U_other (must reject; downstream manager never receives U_other)"
  - "Non-admin U_self passes userId = null or Guid.Empty (resolves to U_self)"
  - "Admin U_admin passes userId = U_other (control: allowed, downstream receives U_other)"
trigger_evidence: >
  Authenticated non-admin principal entered controller action with requested userId = U_other.
oracle: >
  For U_self + U_other: action throws SecurityException (or returns 401/403) AND spy/mock
  downstream manager records 0 calls containing U_other. For U_self + null/empty/U_self: downstream
  receives exactly U_self.
smallest_plausible_counterexample: >
  (Hypothetical) A controller accepts `[FromQuery] Guid? userId` and passes `userId ?? Guid.Empty`
  directly to `ILibraryManager` instead of `RequestHelpers.GetUserId(User, userId)`, allowing
  non-admin U_self to read U_other's watched items and filters.
positive_control: >
  Bypassing GetUserId in a controller action must be caught when downstream spy receives U_other.
negative_control: >
  Admin requesting U_other succeeds; non-admin requesting own ID succeeds; oracle accepts.
disconfirming_test: >
  Execute the controller matrix for all enumerated endpoints with U_self targeting U_other.
exclusion_criteria: >
  Exclude API-key principals (unrestricted by design) and endpoints intentionally documented as
  public/anonymous (e.g., `/Users/Public`).
reproduction: >
  Controller unit tests + JellyfinApplicationFactory integration test scanning enumerated routes.
results: []
review: pending
```
