[← Property Catalogue Index](../property-catalog.md) · [← PROP-26](PROP-26-non-admin-user-scope-request-helpers.md) · [PROP-28 →](PROP-28-live-stream-consumer-refcount-conservation.md)

# `PROP-27` — Parental-Control SQL Query Filter vs Independent Visibility Table Leak-Prevention Agreement

- **Tier**: Tier 3 — Security, Concurrency, Media & Adverse-Condition Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `inferred` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `4/6` (Impact `2`, Strength `1`, Feasibility `1`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-01-P06 (Anthropic claude-opus-5-5)](../discovery/submissions/researcher-01.md)
- **Round 1b peer critique**: critic-openai-a (OpenAI gpt-5.5-2026-04-23) ([critic-openai-a](../discovery/critiques/critic-openai-a.md))

## Property Worksheet

```yaml
id: PROP-27
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Parental-control safety & SQL-vs-domain visibility equivalence
provenance:
  independent_origins:
    - RESEARCHER-01-P06 (Anthropic claude-opus-5-5)
  peer_critique: critic-openai-a (OpenAI gpt-5.5-2026-04-23)
  revision_notes: >
    Rev 2 narrowed per critic-openai-a: elevated a hand-coded independent visibility table over
    reusing production `BaseItem.IsParentalAllowed` (avoiding shared-bug blindness in `GetCleanValue`
    and rating lookups); narrowed primary rule to leak prevention on recursive unpaginated library
    queries without search scoring, treating completeness/over-blocking as a secondary check.
source_evidence:
  - 'Jellyfin.Api/Controllers/ItemsController.cs :: GetItems (L591-629) — fetches via folder.GetItems then converts with `GetBaseItemDtos(skipVisibilityCheck: true)`, relying entirely on SQL filtering'
  - MediaBrowser.Controller/Entities/InternalItemsQuery.cs :: SetUser (L525-550)
  - Jellyfin.Server.Implementations/Item/BaseItemRepository.QueryBuilding.cs :: ApplyParentalRestrictions (L587-646) — filters on persisted InheritedParentalRatingValue / UnratedType and GetCleanValue tags
  - MediaBrowser.Controller/Entities/BaseItem.cs :: IsParentalAllowed, IsVisibleViaTags (L1898-2031)
  - src/Jellyfin.Extensions/StringExtensions.cs :: GetCleanValue (L159-176)
expectation: >
  Given a restricted non-admin user U (with MaxParentalRating, BlockedTags, AllowedTags, and/or
  BlockUnratedItems) querying `GET /Items?recursive=true` (unpaginated, no searchTerm) over a
  seeded library of media items:
  (1) Zero Restricted Leaks (Primary): Every returned non-folder, non-Person media item MUST be
  permitted by an independent hand-coded parental visibility table for U's policy — including
  immediately after an item's OfficialRating/CustomRating or tags are edited via the API
  (testing stale `InheritedParentalRatingValue` leaks) and across punctuation/diacritic tag
  variants (`"Horror!"`, `"Gewalt-ä"`).
  (2) Differential Agreement (Secondary): Flag any disagreement between SQL `GetItems` and
  in-memory `BaseItem.IsParentalAllowed(U, false)` outside documented exceptions.
basis: inferred
alternative: >
  Persisted `InheritedParentalRatingValue` may legitimately lag behind raw DB edits until a
  refresh, though API metadata updates (`POST /Items/{itemId}`) are expected by parents to restrict
  newly-rated content promptly. People exempt from AllowedTags and plain folders exempt from
  BlockUnratedItems are explicitly excluded.
priority_and_reason: >
  High user-safety stakes (4/6 due to complex fixture setup and Staleness product nuance). Because
  `ItemsController.GetItems` explicitly sets `skipVisibilityCheck: true`, any SQL/domain mismatch
  or stale inherited rating leaks restricted content directly to child accounts.
rubric_score: { user_impact: 2, strength_of_expectation: 1, feasibility_of_check: 1, total: 4 }
recommended_skills: [hegel]
preconditions: >
  Seeded library of 8-12 distinct media items with known ratings (PG, PG-13, R, TV-MA, sub-scores,
  unknown rating), tags (ASCII + punctuation + diacritics), and series/episode hierarchy, plus an
  independent hand-coded visibility table for each generated policy.
generator: >
  Generate user policies over {MaxParentalRating (with sub-scores), BlockedTags, AllowedTags,
  BlockUnratedItems} x query shapes (recursive library listing, IDs lookup) + an API metadata-edit
  partition updating an episode's rating from TV-PG to TV-MA without running a full library scan.
input_partitions:
  - "Blocked tag with punctuation/diacritics variant vs GetCleanValue normalization"
  - "Series-level tag inherited by child Episode"
  - "Rating equal to MaxParentalRating with sub-score above vs below limit"
  - "Unrecognized rating string with BlockUnratedItems enabled"
  - "Metadata edit raising item rating TV-PG -> TV-MA via API followed by immediate GET /Items?recursive=true"
trigger_evidence: >
  Independent table hides >= 1 fixture item for U (non-trivial restriction) and admin listing of
  the same query returns those hidden items.
oracle: >
  For every non-Person, non-Folder item returned to U, independent hand-coded table MUST classify
  item as visible. Any restricted item appearing in U's response is a VIOLATION (leak).
smallest_plausible_counterexample: >
  (Hypothetical) U has MaxParentalRating = PG-13. Admin edits episode rating from TV-PG to TV-MA
  via API without full library scan. `GET /Items?recursive=true` for U still returns the episode
  because `InheritedParentalRatingValue` in SQL was not recomputed and `skipVisibilityCheck: true`
  bypassed in-memory `IsParentalAllowed`.
positive_control: >
  Mutant omitting `ApplyParentalRestrictions` leaks a fixture item tagged with U's exact blocked tag.
negative_control: >
  Unrestricted user receives all fixture media items; oracle accepts.
disconfirming_test: >
  Edit an item's rating via API from PG to TV-MA and immediately query `GET /Items?recursive=true`
  as a PG-13-restricted child user.
exclusion_criteria: >
  Exclude Person / item-by-name types under AllowedTags, plain folders under BlockUnratedItems,
  and trials where policy hides 0 items.
reproduction: >
  JellyfinApplicationFactory integration test with small deterministic 10-item library and
  independent Python/C# visibility oracle table.
results: []
review: pending
```
