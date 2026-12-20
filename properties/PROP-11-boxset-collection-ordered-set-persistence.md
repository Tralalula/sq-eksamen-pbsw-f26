[← Property Catalogue Index](../property-catalog.md) · [← PROP-10](PROP-10-backup-creation-fail-fast-active-scan.md) · [PROP-12 →](PROP-12-backup-restore-manifest-path-confinement.md)

# `PROP-11` — Manual Box-Set Collection Ordered-Set Semantics & Reload Persistence

- **Tier**: Tier 2 — High-Impact Core Properties
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`
- **Independent origin(s)**: [RESEARCHER-02-P05 (OpenAI gpt-5.5-2026-04-23)](../discovery/submissions/researcher-02.md)
- **Round 1b peer critique**: critic-deepseek (DeepSeek deepseek-v4-pro) ([critic-deepseek](../discovery/critiques/critic-deepseek.md))

## Property Worksheet

```yaml
id: PROP-11
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Stateful set-membership durability for manual BoxSet collections
provenance:
  independent_origins:
    - RESEARCHER-02-P05 (OpenAI gpt-5.5-2026-04-23)
  peer_critique: critic-deepseek (DeepSeek deepseek-v4-pro)
  revision_notes: >
    Rev 2 incorporated critic-deepseek's strengthening: required fresh repository reload after
    mutations (not only inspecting in-memory LinkedChildren) and cleanly separated no-op remove
    event firing as an explicit documented nuance rather than a false failure.
source_evidence:
  - Emby.Server.Implementations/Collections/CollectionManager.cs :: CreateCollectionAsync, AddToCollectionAsync, RemoveFromCollectionAsync, CollapseItemsWithinBoxSets (L158-392)
  - Jellyfin.Api/Controllers/CollectionController.cs :: CreateCollection, AddToCollection, RemoveFromCollection (L49-110)
expectation: >
  Manual BoxSet collection membership behaves as an insertion-ordered set of item IDs that survives
  repository persistence and reload:
  (1) Adding IDs already in the collection is idempotent (no duplicate LinkedChildren persisted);
  (2) Adding multiple new IDs (including duplicates within the same request) appends only the
      not-yet-linked IDs in first-occurrence request order;
  (3) Removing present IDs deletes exactly those IDs while preserving remaining order; removing
      absent IDs leaves persisted membership unchanged;
  (4) Public AddToCollectionAsync fires ItemsAddedToCollection ONLY when >= 1 new item was added
      (whereas CreateCollectionAsync initial add passes fireEvent: false and fires no add event).
basis: documented
alternative: >
  RemoveFromCollectionAsync currently fires ItemsRemovedFromCollection (with empty list) and calls
  UpdateToRepositoryAsync even when all requested IDs are absent; this side-effect nuance is
  excluded from the membership oracle and tracked as a product question.
priority_and_reason: >
  High (6/6). Collections drive library grouping (`CollapseItemsWithinBoxSets`) and user curation;
  duplicate links or lost membership after reload corrupt library browsing.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel]
preconditions: >
  Fresh SQLite repository + CollectionManager + pool of 5..10 persisted media items.
generator: >
  Generate stateful action sequences over {CreateCollection(ids), AddToCollection(col, ids_with_dups),
  RemoveFromCollection(col, ids_present_and_absent), ReloadCollection(col)}.
input_partitions:
  - "Add duplicate of existing item (idempotent, no ItemsAddedToCollection event)"
  - "Add batch [A, B, A, C] where A already exists (appends [B, C] only)"
  - "Remove absent IDs only (membership unchanged after reload)"
  - "Remove subset then re-add removed ID (appends at end)"
  - "Reload from SQLite after each mutation"
trigger_evidence: >
  At least one duplicate add, one multi-item add, one absent remove, and one full repository
  reload executed in the sequence.
oracle: >
  Independent Python/C# ordered-set model `M`:
  - After every mutation AND after fresh repository reload of the BoxSet, persisted
    `LinkedChildren.Select(c => c.ItemId)` MUST equal `M` exactly (element identity, multiplicity=1,
    and insertion order).
  - Public AddToCollectionAsync event count increments iff `M_after != M_before`.
smallest_plausible_counterexample: >
  (Hypothetical) Add [A, B], then Add [B, C] -> reload from SQLite yields [A, B, B, C] (duplicate
  link persisted) or drops A.
positive_control: >
  Mutant that omits deduplication in AddToCollectionAsync or drops SortOrder on reload must fail.
negative_control: >
  Create [A], Add [A, B], Remove [X], Reload -> persisted order is [A, B] and 1 add event fired;
  oracle accepts.
disconfirming_test: >
  Run 200 random Create/Add/Remove/Reload sequences of length 15 and assert exact equality between
  reloaded SQLite LinkedChildren and the ordered-set model.
exclusion_criteria: >
  Exclude concurrent collection edits and exclude automatic metadata-provider box-set mutations.
reproduction: >
  Stateful test against CollectionManager + SQLite BaseItemRepository with fresh reload checks.
stateful_sequence:
  initial_model: "ordered_set M = []"
  guarded_transitions:
    - "Add(xs): for x in xs: if x not in M: M.append(x)"
    - "Remove(xs): M = [m for m in M if m not in xs]"
    - "Reload(): DB LinkedChildren == M"
  reset: "Fresh SQLite DB per trial."
  first_observation_point: "After each mutation and immediately after fresh repository reload."
results: []
review: pending
```
