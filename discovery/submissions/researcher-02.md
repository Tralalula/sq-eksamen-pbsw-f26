# Round 1 Property Discovery — Jellyfin Server 12.4.0

Target revision: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`  
Researcher: `researcher-02`  
Perspective: stateful lifecycles, library scanning/refresh, metadata/NFO, collections, playlists, user data, database persistence.

```yaml
id: RESEARCHER-02-P01
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Stateful user data persistence across metadata key changes and library refresh/re-add lifecycles.
source_evidence:
  - path: target/Emby.Server.Implementations/Library/UserDataManager.cs
    symbols:
      - UserDataManager.SaveUserData(User, BaseItem, UserItemData, UserDataSaveReason, CancellationToken)
      - UserDataManager.ResolveUserDataRow(BaseItem, IEnumerable<UserData>?)
      - UserDataManager.GetUserData(User, BaseItem)
      - UserDataManager.GetUserDataBatch(IReadOnlyList<BaseItem>, User)
    lines: "50-109, 197-257, 369-404"
  - path: target/tests/Jellyfin.Server.Implementations.Tests/Library/UserDataManagerTests.cs
    symbols:
      - GetUserData_RowsUnderCurrentAndRetiredKeys_PrefersCurrentKeyRow
      - GetUserData_NoPrimaryKeyRow_UsesNextCurrentKeyRow
      - GetUserData_OnlyRetiredKeyRows_ReturnsRetiredKeyRow
      - GetUserDataBatch_DatabaseFallback_ResolvesRowsByKeyOrder
      - SaveUserData_RowUnderRetiredKey_IsKeptInAgreement
    lines: "97-247"
expectation: >
  For a single user and item, user-data rows retained under retired custom data keys must never outrank rows
  under the item's current GetUserDataKeys() order, but a write through SaveUserData must keep every existing
  row for that same item/user in semantic agreement for playback/favorite/rating fields rather than leaving stale
  retired-key rows that can later reattach with contradictory state.
basis: inferred
alternative: >
  Retired-key rows may be treated as historical recovery records whose stale values are allowed to survive until
  the old key becomes current again; under that design, only current keys would be updated and reattached rows
  might intentionally restore old progress.
priority_and_reason: >
  High. Resume state, watched status, favorites, and ratings are user-visible and durable. The implementation
  explicitly keeps retired-key rows to survive incomplete refresh and deleted/re-added items, so stale disagreement
  can resurrect incorrect Continue Watching or watched state after metadata changes.
preconditions:
  - A persisted item has at least one current user-data key and at least one previously persisted retired key row for the same user and same item id.
  - The item type's GetUserDataKeys() can change across metadata edits or can include multiple keys, such as AudioBook in the existing tests.
  - The operation is scoped to one user; rows for other users are not part of the oracle.
generator:
  type: stateful item/user-data history generator
  item_classes:
    - AudioBook with album/album artist/index/name variations affecting GetUserDataKeys()
    - Video or other BaseItem types with stable id-key fallbacks, where constructible
  histories:
    - create item with metadata A and save user data
    - mutate metadata to metadata B so prior custom key becomes retired
    - optionally seed current-key and retired-key rows in either insertion order
    - save new user data through UserDataManager.SaveUserData
    - read through GetUserData and GetUserDataBatch with and without item.UserData preloaded
input_partitions:
  - only current-key row exists
  - current-key row and retired-key row both exist, retired row inserted first
  - no primary current-key row but a later current key exists
  - only retired-key rows exist
  - rows for multiple users exist
  - saved data has Played=true and PlaybackPositionTicks=0
  - saved data has IsFavorite/Likes/Rating/LastPlayedDate/stream-index changes
trigger_evidence: >
  The check must log the item id, user id, exact ordered GetUserDataKeys() before assertion, the custom keys
  present in item.UserData or the database, whether the in-memory path or database fallback path was used, and
  that SaveUserData committed for the target user/item.
oracle: >
  Independently group rows by (UserId, ItemId). For reads, choose the first row whose CustomDataKey equals the
  earliest matching current key in item.GetUserDataKeys(); if none match, choose the first existing candidate row;
  if no rows exist, return a default UserItemData with Key equal to the first current key. For writes, every row
  in the group, including retired-key rows, must equal the saved UserItemData for AudioStreamIndex, IsFavorite,
  LastPlayedDate, Likes, PlaybackPositionTicks, PlayCount, Played, Rating, and SubtitleStreamIndex. Rows for
  other users must be unchanged.
smallest_plausible_counterexample: >
  hypothetical: An AudioBook has current key "Author-Series-0001Book Title" and a retired row
  "Author-Old Album-0001Old File Name" with PlaybackPositionTicks=111. Saving Played=true with
  PlaybackPositionTicks=0 creates/updates the current keys but leaves the retired row at 111; after metadata
  later reverts or only the retired row is loaded, GetUserData returns the stale resume position.
positive_control: >
  A deliberately wrong implementation that picks the first candidate row regardless of current key order must be
  rejected when a retired row is inserted before a current row.
negative_control: >
  An item with no persisted rows must be accepted when GetUserData returns a default row keyed by
  item.GetUserDataKeys()[0] with zero/false user-data fields.
intervention:
  type: measured metadata-key churn
  measured_hit: >
    Confirm the generated metadata edit actually changes at least one non-id custom key while preserving item.Id
    and user.Id.
  matched_control: >
    Repeat the same save/read sequence without changing metadata keys; no retired row should exist and current
    read/write semantics should still pass.
disconfirming_test: >
  If product owners state that retired-key rows are intentionally historical and may retain stale playback
  values, then the write-agreement part of this property is invalid; retain only the read-precedence portion as a
  narrower property.
exclusion_criteria:
  - Item.GetUserDataKeys() returns an empty list, making the default key undefined for the existing implementation.
  - The item id or user id changes during the history, because then rows no longer model metadata-key churn.
  - SaveUserData throws or is cancelled before transaction commit.
  - The generated database violates uniqueness constraints unrelated to user-data key semantics.
reproduction:
  initial_model: >
    Model state is a map from (userId,itemId,customKey) to user-data fields plus the current ordered key list for
    the item.
  guarded_transitions:
    - save_user_data: guard item and user exist; transition sets/creates rows for current keys and updates all
      same-user same-item retired rows to the saved fields.
    - mutate_metadata_key: guard item id remains fixed; transition changes current key list and preserves rows.
    - read_single_or_batch: guard user exists; observation uses key-precedence oracle above.
  reset: Fresh in-memory SQLite database and fresh UserDataManager/cache per trial.
  first_observation_point: Immediately after SaveUserData transaction commit and after cache/item.UserData rehydration.
results: []
review: pending
```

```yaml
id: RESEARCHER-02-P02
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Multi-version media resume and watched-state consistency across DTO, resume tile, and selector paths.
source_evidence:
  - path: target/Emby.Server.Implementations/Library/UserDataManager.cs
    symbols:
      - UserDataManager.GetResumeUserData(User, BaseItem)
      - UserDataManager.GetResumeUserDataBatch(IReadOnlyList<BaseItem>, User)
      - UserDataManager.GetUserDataDto(BaseItem, BaseItemDto?, User, DtoOptions)
    lines: "263-356, 407-426"
  - path: target/MediaBrowser.Controller/Library/VersionPlaybackSelector.cs
    symbols:
      - VersionPlaybackSelector.SelectMostRecentlyPlayed<T>
    lines: "7-57"
  - path: target/MediaBrowser.Controller/Library/VersionResumeData.cs
    symbols:
      - VersionResumeData.ApplyTo(UserItemDataDto)
    lines: "7-39"
  - path: target/Emby.Server.Implementations/Dto/DtoService.cs
    symbols:
      - DtoService.GetBaseItemDtos
      - DtoService.AttachUserSpecificInfo
    lines: "171-180, 671-681"
  - path: target/tests/Jellyfin.Controller.Tests/Library/VersionResumeDataTests.cs
    symbols:
      - ApplyTo_CompletedOtherVersion_PropagatesCompletionAndClearsStaleResume
      - ApplyTo_PrimaryOwnProgress_KeepsResumePosition
      - ApplyTo_InProgressOtherVersion_KeepsPrimaryResumePosition
      - ApplyTo_DoesNotUnsetExistingPlayedOrRegressLastPlayed
    lines: "11-88"
expectation: >
  For a primary video with alternate versions, the version chosen to drive aggregate resume/completion must be
  the eligible version with the greatest LastPlayedDate, where eligibility for UserDataManager.GetResumeUserDataBatch
  is PlaybackPositionTicks > 0 or Played. Applying that version to the primary DTO must propagate Played and the
  most recent LastPlayedDate, but it must clear the primary's stale resume position only when a different version
  is completed and has no resume position of its own.
basis: documented
alternative: >
  A legitimate product design could choose the primary version's own user data whenever present, or prefer an
  in-progress resume over a newer completed alternate so that resume tiles never disappear after a different
  version is watched to completion.
priority_and_reason: >
  High. Multi-version movies are common; inconsistent aggregate watched/resume state can make clients resume the
  wrong file, show watched-and-resumable contradictions, or hide the user's most recent activity.
preconditions:
  - The queried item is a Video without PrimaryVersionId and has at least one alternate version.
  - The primary and alternate versions are returned by Video.GetAllVersions().
  - User data exists or defaults can be resolved for each version through GetUserDataBatch.
  - At least one version is eligible by PlaybackPositionTicks > 0 or Played.
generator:
  type: model-based multi-version user-data generator
  versions:
    min_count: 2
    max_count: 5
  fields:
    - VersionId
    - PlaybackPositionTicks
    - Played
    - LastPlayedDate including null
    - primary_or_alternate marker
  construction_notes:
    - Include both linked alternate versions already in memory and local alternate versions discoverable through LinkedChildren where feasible.
    - Vary order returned by GetAllVersions() to exercise exact-tie first-encountered semantics.
input_partitions:
  - primary in progress, alternate unplayed
  - alternate in progress newer than primary
  - alternate completed newer than primary stale in-progress state
  - primary completed newer than alternate in progress
  - all LastPlayedDate values null, requiring first eligible tie behavior
  - no eligible versions, where no VersionResumeData should be returned
  - queried item has PrimaryVersionId set and therefore must not aggregate
trigger_evidence: >
  The trial must record the queried primary id, each version id in GetAllVersions() order, each version's
  PlaybackPositionTicks, Played, LastPlayedDate, whether it satisfied the eligibility predicate, and whether the
  batch or single DTO path applied VersionResumeData.
oracle: >
  Independently compute the eligible set as versions where PlaybackPositionTicks > 0 or Played. Select the first
  version with maximal LastPlayedDate, treating null as DateTime.MinValue. The returned VersionResumeData.VersionId
  must equal that selected version. After ApplyTo, dto.Played must be original dto.Played OR selected.Played;
  dto.LastPlayedDate must be the max of original and selected dates; dto.PlaybackPositionTicks and
  dto.PlayedPercentage must be cleared only if selected.VersionId != dto.ItemId, selected.Played is true, and
  selected.PlaybackPositionTicks <= 0.
smallest_plausible_counterexample: >
  hypothetical: Primary video has PlaybackPositionTicks=500 and LastPlayedDate=2026-01-01. Alternate video has
  Played=true, PlaybackPositionTicks=0, LastPlayedDate=2026-01-02. The primary DTO still reports
  PlaybackPositionTicks=500 and PlayedPercentage=50 after GetBaseItemDto, producing a watched-and-resumable tile
  even though the newer alternate was completed.
positive_control: >
  A selector that uses list order instead of LastPlayedDate must fail when an older eligible version appears
  before a newer eligible version.
negative_control: >
  If the queried video has no alternate versions or GetAllVersions() contains fewer than two versions,
  GetResumeUserDataBatch returning no entry must be accepted.
intervention: null
disconfirming_test: >
  A focused test should set up two or three versions with controlled user data and compare both
  UserDataManager.GetResumeUserDataBatch and DtoService/GetUserDataDto output against the independent selector
  model. If a newer completed alternate intentionally should not clear stale primary resume, this property must
  be revised to reflect that product decision.
exclusion_criteria:
  - Non-video items.
  - Alternate version relationships not visible to Video.GetAllVersions().
  - UserDataManager.GetUserDataBatch cannot resolve the version ids due to invalid fixture setup.
  - DTO options disable user data, because no user-data merge is expected then.
reproduction:
  initial_model: >
    A primary video handle, ordered version handles, and per-version user-data fields.
  guarded_transitions:
    - add_alternate_version: guard primary has no PrimaryVersionId; transition appends a version to GetAllVersions.
    - set_user_data: guard version exists; transition updates model fields for that version.
    - query_resume_batch: guard at least one candidate primary; observation is returned VersionResumeData.
    - build_dto: guard options.EnableUserData; observation is UserItemDataDto after ApplyTo.
  reset: Fresh library/user-data fixture per generated version graph.
  first_observation_point: Immediately after GetResumeUserDataBatch returns and immediately after DTO user data is attached.
results: []
review: pending
```

```yaml
id: RESEARCHER-02-P03
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Playlist duplicate entries, order preservation, and persistence after add/update/read lifecycles.
source_evidence:
  - path: target/Emby.Server.Implementations/Playlists/PlaylistManager.cs
    symbols:
      - PlaylistManager.AddToPlaylistInternal
      - PlaylistManager.UpdatePlaylist
      - PlaylistManager.RemoveItemFromPlaylistAsync
    lines: "216-274, 276-302, 604-638"
  - path: target/Jellyfin.Api/Controllers/PlaylistsController.cs
    symbols:
      - PlaylistsController.GetPlaylist
      - PlaylistsController.GetPlaylistItems
      - PlaylistsController.AddItemToPlaylist
      - PlaylistsController.RemoveItemFromPlaylist
    lines: "163-182, 373-395, 450-490, 513-567"
  - path: target/MediaBrowser.Controller/Playlists/Playlist.cs
    symbols:
      - Playlist.GetManageableItems
      - Playlist.GetChildren
      - Playlist.GetRecursiveChildren
    lines: "142-170"
  - path: target/src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/Migrations/20260723111547_AllowDuplicatePlaylistChildren.cs
    symbols:
      - AllowDuplicatePlaylistChildren.Up
      - AllowDuplicatePlaylistChildren.Down
    lines: "11-89"
  - path: target/src/Jellyfin.Database/Jellyfin.Database.Implementations/ModelConfiguration/LinkedChildConfiguration.cs
    symbols:
      - LinkedChildConfiguration.Configure
    lines: "13-18"
expectation: >
  A playlist must preserve the exact multiplicity and relative order of linked children supplied by add/update
  operations, including repeated occurrences of the same media item, until a specific remove/update operation
  changes them. Reading a playlist through manageable items or playlist item DTOs must not collapse duplicate
  child entries merely because their ItemId values are equal.
basis: inferred
alternative: >
  Playlists could be defined as sets of media ids rather than ordered multisets. Under that design duplicate
  additions would be intentionally collapsed, and the migration allowing duplicate children might only exist for
  compatibility with imported files or transient database constraints.
priority_and_reason: >
  High. User playlists are expected to be ordered queues. Duplicate tracks in music playlists are common, and
  loss of multiplicity/order is destructive persistent data loss.
preconditions:
  - The playlist exists and is visible/editable to the acting user.
  - Every generated item id resolves to a BaseItem whose SupportsAddingToPlaylist is true and IsVisible(user) is true.
  - The underlying linked-child persistence is available, with primary key semantics compatible with ParentId and SortOrder.
generator:
  type: stateful ordered-multiset playlist command generator
  commands:
    - create_playlist with optional initial ids
    - add ids at null position
    - add ids at position <= 0
    - add ids at middle position
    - add ids at position >= current length
    - update_playlist_ids replacing all items
    - read_playlist_manageable_items
    - read_playlist_items_dto_page
  values:
    item_pool_size: 1-8
    playlist_length: 0-40
    duplicate_frequency: deliberately include same item id multiple times
input_partitions:
  - empty playlist then duplicate add of one item twice
  - existing playlist then insert duplicate block at front
  - existing playlist then insert duplicate block in middle
  - update request with Ids containing duplicates
  - paged read using startIndex and limit crossing duplicate boundaries
  - duplicate item ids with different surrounding neighbors
trigger_evidence: >
  Record each command, requested ids and position, pre-command LinkedChildren ItemId sequence, post-command
  LinkedChildren ItemId sequence, persisted SortOrder/order if observable, and the ItemIds returned by
  GetManageableItems/GetPlaylistItems including PlaylistItemId values.
oracle: >
  Maintain an independent ordered list of item ids. Add inserts all resolved, addable ids exactly as supplied at
  the clipped position rules visible in AddToPlaylistInternal: position null appends, <=0 prepends, >=length
  appends, otherwise inserts before the item at that index. Update with Ids replaces the model list with the
  supplied resolved/addable ids in order. A read must return exactly the corresponding slice of this list with
  the same length and per-position item id values. Duplicate adjacent equal ids are distinct expected entries.
smallest_plausible_counterexample: >
  hypothetical: Starting from an empty playlist, adding [songA, songA] succeeds, but GetPlaylistItems returns a
  single DTO for songA or the database stores only one linked child because equality or a ParentId/ChildId key
  collapsed the duplicate.
positive_control: >
  A deliberately set-like implementation that de-duplicates ItemId values must fail for the sequence add
  [A, A, B, A], which should read back four entries.
negative_control: >
  Adding [A, B] to an empty playlist and reading all items as [A, B] must be accepted.
intervention: null
disconfirming_test: >
  If maintainers define Jellyfin playlists as sets and duplicate rows as unsupported, this property is invalid;
  otherwise add a targeted duplicate playlist test spanning AddToPlaylistInternal, repository persistence, and
  GetPlaylistItems paging.
exclusion_criteria:
  - Items that do not support adding to playlists.
  - Items invisible to the acting user, because Playlist.GetPlaylistItems filters visibility.
  - Remove operations that identify entries only by ItemId are excluded from this duplicate-specific claim unless
    the product specifies per-entry identifiers distinct from ItemId.
  - Imported playlist files with unresolved paths are excluded; this property concerns resolved linked children.
reproduction:
  initial_model: Empty ordered list for a fresh playlist.
  guarded_transitions:
    - add: guard playlist editable; insert resolved addable ids according to clipped position.
    - update_ids: guard playlist editable and request.Ids not null; replace list.
    - read_page: guard playlist visible; compare returned item id sequence for requested page.
  reset: Fresh playlist and item pool per trial; persist and reload playlist before at least one read.
  first_observation_point: After UpdatePlaylistInternal completes and before queued metadata refresh side effects are required.
results: []
review: pending
```

```yaml
id: RESEARCHER-02-P04
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Playlist edits by shared users under visibility filtering and hidden-child preservation.
source_evidence:
  - path: target/Emby.Server.Implementations/Playlists/PlaylistManager.cs
    symbols:
      - PlaylistManager.MoveItemAsync
      - PlaylistManager.DetermineAdjustedIndex
    lines: "304-361"
  - path: target/Jellyfin.Api/Controllers/PlaylistsController.cs
    symbols:
      - PlaylistsController.MoveItem
      - PlaylistsController.GetPlaylistItems
    lines: "408-435, 513-567"
  - path: target/MediaBrowser.Controller/Playlists/Playlist.cs
    symbols:
      - Playlist.IsVisible
      - Playlist.GetManageableItems
    lines: "159-170, 234-258"
  - path: target/tests/Jellyfin.Server.Implementations.Tests/Playlists/PlaylistManagerTests.cs
    symbols:
      - DetermineAdjustedIndexMoveToFirstPositionNoPriorInAllList
      - DetermineAdjustedIndexPriorInMiddleOfAllList
      - DetermineAdjustedIndexMoveMiddleOfPlaylist
    lines: "8-39"
expectation: >
  When an authorized user who can see only a subset of a playlist moves one visible entry to a visible newIndex,
  the resulting playlist must be equivalent to moving that entry within the user's visible projection while
  preserving every hidden entry exactly once and preserving the hidden entries' relative order. The operation
  must not delete, duplicate, or reorder hidden entries as a side effect of projection-based indexing.
basis: inferred
alternative: >
  The API may define newIndex in the full playlist order rather than in the caller-visible projection. Under that
  design hidden entries may affect placement in ways that do not match the visible projection, though hidden
  entries still should not be lost.
priority_and_reason: >
  High. Shared playlists interact with parental/user visibility restrictions. A shared editor moving a visible
  song should not corrupt or unexpectedly reorder content they cannot see.
preconditions:
  - Playlist has at least one hidden child and at least two visible children for the acting user.
  - The acting user is owner or has a share with CanEdit=true.
  - entryId identifies a visible child, using the same N-format ItemId string expected by MoveItemAsync.
  - newIndex is within the visible projection bounds unless testing documented rejection behavior separately.
generator:
  type: stateful playlist visibility projection generator
  data:
    full_sequence: ordered linked children labeled visible or hidden for the acting user
    move_entry: a visible entry from the full sequence
    newIndex: integer in 0..visible_count-1
  setup:
    - Construct playlist.LinkedChildren in full_sequence order.
    - Configure item visibility so only labeled visible items return IsVisible(user)=true.
input_partitions:
  - hidden entries before all visible entries
  - hidden entries between the moved item and destination
  - hidden entries after all visible entries
  - move visible item to first visible position
  - move visible item to last visible position
  - no-op move where old visible index equals newIndex
  - duplicate ItemId entries excluded unless each entry can be uniquely addressed
trigger_evidence: >
  Record full pre-move linked-child sequence with visibility labels, visible projection before move, entryId,
  requested newIndex, computed oldIndexAll/oldIndexAccessible/newPriorItemIndexOnAllChildren/adjustedNewIndex if
  instrumented or reconstructible, and full post-move linked-child sequence.
oracle: >
  Independently remove the selected visible entry from the visible projection and insert it at newIndex. The
  post-move visible projection must equal that model. The multiset of hidden child identities must be unchanged,
  and their relative order in the full sequence must be identical before and after. No visible item other than
  the moved entry may change relative order in the visible projection.
smallest_plausible_counterexample: >
  hypothetical: Full playlist [H1, V1, H2, V2, V3]. User moves V3 to visible index 0. The visible projection
  becomes [V3, V1, V2], but H2 moves before H1 or is dropped, so the editor has corrupted hidden content.
positive_control: >
  A naive implementation that rebuilds LinkedChildren only from accessibleChildren must fail because all hidden
  children disappear after a move.
negative_control: >
  With no hidden children, moving [V1, V2, V3] item V3 to index 0 and obtaining [V3, V1, V2] must be accepted.
intervention: null
disconfirming_test: >
  Ask whether MoveItem newIndex is specified over visible projection or full playlist. If it is full-order,
  revise the projection-placement part while retaining the hidden-preservation invariant.
exclusion_criteria:
  - newIndex outside the visible projection bounds, because current code indexes accessibleChildren and behavior
    may be exception/rejection rather than a valid move.
  - entryId not found or not visible to the acting user.
  - Playlists with duplicate identical ItemId entries, because entryId currently appears to be ItemId rather than
    a per-entry unique id in GetPlaylistItems.
  - Concurrent playlist edits.
reproduction:
  initial_model: Full ordered list of entry identities with visibility flag.
  guarded_transitions:
    - move_visible_entry: guard visible_count >= 2 and newIndex in range; update visible projection while
      preserving hidden order.
    - read_full_for_admin: observation of all linked children for hidden preservation.
    - read_visible_for_actor: observation of projection for requested placement.
  reset: Fresh playlist and visibility fixture per generated sequence.
  first_observation_point: Immediately after MoveItemAsync returns and playlist.LinkedChildren is persisted.
results: []
review: pending
```

```yaml
id: RESEARCHER-02-P05
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Collection membership as durable unique grouping with idempotent add/remove and metadata refresh side effects.
source_evidence:
  - path: target/Emby.Server.Implementations/Collections/CollectionManager.cs
    symbols:
      - CollectionManager.CreateCollectionAsync
      - CollectionManager.AddToCollectionAsync(Guid, IEnumerable<Guid>)
      - CollectionManager.RemoveFromCollectionAsync
      - CollectionManager.CollapseItemsWithinBoxSets
    lines: "158-224, 227-331, 333-392"
  - path: target/Jellyfin.Api/Controllers/CollectionController.cs
    symbols:
      - CollectionController.CreateCollection
      - CollectionController.AddToCollection
      - CollectionController.RemoveFromCollection
    lines: "49-110"
  - path: target/MediaBrowser.Controller/Collections/ICollectionManager.cs
    symbols:
      - ICollectionManager.AddToCollectionAsync
      - ICollectionManager.RemoveFromCollectionAsync
      - ICollectionManager.CollapseItemsWithinBoxSets
    lines: "36-58"
expectation: >
  Manual box-set collection membership must behave as a set of item ids: adding an item already linked to the
  collection must be idempotent, adding multiple new ids must append only the not-yet-linked ids in request order,
  and removing absent ids must not alter existing membership. Any actual membership change must persist to the
  repository and queue a forced metadata refresh; no-op duplicate additions must not fabricate added-item events.
basis: inferred
alternative: >
  Collections could allow duplicate manual links to represent custom ordering or repeated appearances. Under
  that product model, AddToCollectionAsync's current de-duplication would be an implementation choice rather
  than an invariant.
priority_and_reason: >
  Medium-high. Collections/box sets affect library grouping and collapse behavior. Duplicate or accidentally
  removed membership can hide movies or show multiple collection tiles.
preconditions:
  - The collection id resolves to a BoxSet.
  - Each added id resolves to an existing BaseItem unless testing documented rejection.
  - Removal ids may include absent ids, which should be tolerated according to logged-warning path.
  - No concurrent collection modifications.
generator:
  type: stateful collection-membership generator
  commands:
    - create_collection with zero or more initial ids
    - add ids including duplicates and already-linked ids
    - remove ids including absent ids
    - collapse query over a supplied item list
  values:
    item_pool_size: 1-20
    add_batch_size: 0-10
    remove_batch_size: 0-10
input_partitions:
  - add only new ids
  - add only existing ids
  - add mixture of existing and new ids
  - add same new id twice within one request
  - remove present id
  - remove absent id
  - remove mixture of present and absent ids
  - collapse items where multiple members of the same box set are present
trigger_evidence: >
  Record pre-command collection.LinkedChildren ItemId set/order, requested ids, which requested ids resolved to
  items, post-command LinkedChildren ItemId set/order, whether UpdateToRepositoryAsync was called, whether
  QueueRefresh was called with ForceSave=true, and whether ItemsAddedToCollection or ItemsRemovedFromCollection
  fired.
oracle: >
  Model membership as an ordered set. Add scans request ids in order and appends an id only if it is not already
  present and has not already been appended by this command. Remove deletes present ids and ignores absent ids.
  Post-state must match the model. Add events must contain exactly newly appended items and fire only when at
  least one item was appended. Remove must never change membership for absent ids; if the implementation fires a
  remove event for an all-absent request, record it separately for product review because code currently invokes
  ItemsRemovedFromCollection after every remove call.
smallest_plausible_counterexample: >
  hypothetical: Collection starts [A]. Add request [A, B, B] produces LinkedChildren [A, B, B], causing collapse
  queries or NFO collectionitem output to represent B twice.
positive_control: >
  A list-like implementation that blindly appends every requested id must fail when adding [A] to a collection
  already containing A.
negative_control: >
  Starting from [A], adding [B, C] and then removing [B] should be accepted when final membership is [A, C].
intervention:
  type: measured refresh side-effect
  measured_hit: >
    For a command that changes membership, observe exactly that a provider refresh is queued for the collection
    id with MetadataRefreshOptions.ForceSave=true.
  matched_control: >
    For an add command containing only already-linked ids, observe no membership change and no added-items event;
    refresh behavior should be recorded but not required unless product specifies no-op refresh semantics.
disconfirming_test: >
  If collections are intended to preserve duplicate links, this set-membership property is wrong and should be
  replaced with an ordered-multiset property similar to playlists.
exclusion_criteria:
  - Collection id does not resolve to BoxSet.
  - Add id does not resolve to an item; current implementation throws, so no idempotence oracle applies.
  - Concurrent scans or metadata refreshes that mutate LinkedChildren outside the tested command.
  - Automatic metadata-provider changes to collection membership.
reproduction:
  initial_model: Ordered set of item ids for one BoxSet.
  guarded_transitions:
    - add: guard all ids resolve; append unseen ids only.
    - remove: delete present ids and ignore absent ids.
    - collapse: replace visible member items with collection tile according to membership, preserving unrelated items.
  reset: Fresh BoxSet and item pool per trial.
  first_observation_point: After collection.UpdateToRepositoryAsync returns and before asynchronous provider refresh completes.
results: []
review: pending
```

```yaml
id: RESEARCHER-02-P06
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: NFO save/import round-trip boundaries for user data and custom metadata preservation.
source_evidence:
  - path: target/MediaBrowser.XbmcMetadata/Savers/BaseNfoSaver.cs
    symbols:
      - BaseNfoSaver.SaveAsync
      - BaseNfoSaver.Save
      - BaseNfoSaver.AddCommonNodes
      - BaseNfoSaver.AddUserData
      - BaseNfoSaver.AddCustomTags
    lines: "189-240, 254-306, 443-799, 861-926, 990-1039"
  - path: target/MediaBrowser.XbmcMetadata/Parsers/BaseNfoParser.cs
    symbols:
      - BaseNfoParser.Fetch
      - BaseNfoParser.FetchDataFromXmlNode
    lines: "88-222, 263-370"
  - path: target/tests/Jellyfin.XbmcMetadata.Tests/Parsers/MovieNfoParserTests.cs
    symbols:
      - parser test coverage for local movie NFO metadata fields
    lines: "file present in target/tests/Jellyfin.XbmcMetadata.Tests/Parsers/MovieNfoParserTests.cs"
expectation: >
  Saving an NFO must preserve unknown, non-common XML elements from an existing NFO while replacing Jellyfin-owned
  common/provider/user-data elements with current item state. For configured NFO user data, a save followed by
  parse may round-trip watched, playcount, and lastplayed, but must not be assumed to round-trip favorite,
  userrating, or resume position unless the parser implements those fields.
basis: inferred
alternative: >
  The NFO saver may intentionally be lossy for all unknown tags, or the parser may intentionally ignore some
  user-data fields because they are export-only for Kodi compatibility rather than Jellyfin import state.
priority_and_reason: >
  Medium-high. NFO files are durable local metadata. Overwriting unknown tags can destroy external tool data,
  while assuming unsupported user-data round-trips can silently lose favorites/ratings/resume during library
  rebuilds.
preconditions:
  - The item type has an NFO saver derived from BaseNfoSaver and parser derived from BaseNfoParser.
  - An existing NFO file is syntactically readable XML when testing custom-tag preservation.
  - XbmcMetadataOptions.UserId is set to an existing user id when testing user-data export/import.
  - The item is not a folder for AddUserData, because folders return without user-data output.
generator:
  type: NFO fixture generator
  item_fields:
    - title
    - overview
    - provider ids
    - genres/tags/studios
    - user data fields watched/playcount/lastplayed/isfavorite/rating/resume
  existing_nfo_elements:
    - unknown simple element outside common tag set
    - unknown nested element
    - common tag with stale value
    - provider-id tag with stale value
input_partitions:
  - existing NFO has unknown tags only
  - existing NFO has common tags only
  - existing NFO has both unknown and common tags
  - user id unset
  - user id set but user missing
  - user id set and user exists with watched/playcount/lastplayed
  - user data includes favorite/rating/resume position
trigger_evidence: >
  Record the pre-save XML, generated item fields, configured NFO user id, output XML element names/values, and
  parse-side calls to SaveUserData or final user-data row values for watched/playcount/lastplayed.
oracle: >
  Parse pre-save and post-save XML with an independent XML reader. Every unknown element whose name is neither
  in BaseNfoSaver's common tag set nor in the generated provider-tag set must appear in the post-save XML with
  equivalent subtree content. Common/provider elements must reflect current item state, not stale pre-save values.
  For user-data import, only watched, playcount, and lastplayed are required to update UserDataManager because
  BaseNfoParser handles those cases; isuserfavorite, userrating, and resume are export-only for this property and
  must not be asserted as imported.
smallest_plausible_counterexample: >
  hypothetical: Existing NFO contains <externaltool><id>abc</id></externaltool>. After SaveAsync, the output NFO
  contains Jellyfin's plot/title/provider tags but the externaltool element is gone, even though its tag name is
  not common and not generated by current provider ids.
positive_control: >
  A saver that omits AddCustomTags or treats every existing tag as common must fail when the input contains an
  unknown element.
negative_control: >
  A stale existing <title>Old</title> being replaced by the current item.Name is correct and must be accepted.
intervention: null
disconfirming_test: >
  If the product states that NFO save owns the whole document and may discard unknown tags, custom-tag
  preservation should be dropped. If parser support is added for isuserfavorite/userrating/resume, this property
  should be revised to require those fields to round-trip.
exclusion_criteria:
  - Existing NFO is malformed such that AddCustomTags logs XmlException and cannot read unknown tags.
  - Unknown tag name collides case-insensitively with BaseNfoSaver common tags or current provider id tag names.
  - SaveAsync is cancelled before SaveToFileAsync writes.
  - Folder items when asserting user-data export/import.
reproduction:
  initial_model: XML tree split into Jellyfin-owned tags and unknown external tags plus item/user-data model.
  guarded_transitions:
    - save_nfo: writes current Jellyfin-owned tags and copies unknown tags.
    - parse_nfo: imports only parser-supported user-data fields.
  reset: Fresh temporary NFO file and fake user-data manager per trial.
  first_observation_point: After SaveAsync completes and, for round-trip checks, after BaseNfoParser.Fetch completes.
results: []
review: pending
```

```yaml
id: RESEARCHER-02-P07
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Imported playlist file path resolution under encoding, Unicode normalization, and library-root containment.
source_evidence:
  - path: target/MediaBrowser.Providers/Playlists/PlaylistItemsProvider.cs
    symbols:
      - PlaylistItemsProvider.GetMetadata
      - PlaylistItemsProvider.GetItems
      - PlaylistItemsProvider.GetM3uItems
      - PlaylistItemsProvider.DetectEncoding
      - PlaylistItemsProvider.TryResolvePlaylistItem
      - PlaylistItemsProvider.TryNormalizePath
      - PlaylistItemsProvider.HasChanged
    lines: "61-100, 103-176, 212-279"
  - path: target/tests/Jellyfin.Providers.Tests/Playlists/PlaylistItemsProviderTests.cs
    symbols:
      - GetM3uItems_Utf8Entries_ResolvesAccentedPaths
      - GetM3uItems_LegacyCodepageEntries_ResolvesAccentedPaths
      - GetM3uItems_DecomposedEntries_ResolvesAccentedPaths
      - GetM3uItems_MissingFile_ResolvesNothing
    lines: "46-82, 92-109"
  - path: target/MediaBrowser.Controller/Playlists/Playlist.cs
    symbols:
      - Playlist.SupportedExtensions
      - Playlist.IsPlaylistFile
    lines: "26-33, 105-109"
expectation: >
  Importing a supported playlist file must resolve only entries that decode to existing files inside a non-ignored
  library root, including paths encoded as UTF-8, sufficiently confident detected legacy encodings, and Unicode
  canonical variants when a normalized existing file is present. Missing files, unsupported extensions, directory
  paths, and paths outside eligible library roots must not produce linked children.
basis: inferred
alternative: >
  Playlist import could intentionally allow links outside configured library roots as external media shortcuts,
  or could require strict UTF-8 only for security and determinism.
priority_and_reason: >
  High. Playlist imports cross filesystem, text encoding, Unicode normalization, and library containment
  boundaries. Wrong behavior can either drop many user playlist entries or link files outside the library scope.
preconditions:
  - The playlist path is a file with a supported extension .m3u, .m3u8, .pls, .wpl, or .zpl.
  - At least one eligible library root exists from user root collection folders excluding livetv, boxsets, and playlists.
  - The file-system abstraction MakeAbsolutePath and real File.Exists observations agree for generated paths.
generator:
  type: playlist-file resolver generator
  formats:
    - m3u
    - m3u8
    - pls
    - wpl
    - zpl
  encodings:
    - UTF-8 with and without BOM
    - UTF-16
    - Windows-1252 or another registered legacy codepage with confidence above threshold
  path_forms:
    - relative path under library root
    - absolute path under library root
    - path with accented characters in NFC
    - path with accented characters in NFD when disk file is NFC
    - missing file
    - path outside library root
input_partitions:
  - supported extension with resolvable entries
  - unsupported extension
  - path points to a directory whose name has an extension-like dot
  - low-confidence or undetected encoding fallback to UTF-8
  - library root prefix edge cases with similarly prefixed sibling paths
  - ignored collection types are the only roots
trigger_evidence: >
  Record playlist extension, detected encoding and confidence when available, raw entry text before and after
  decoding, absolute path computed by MakeAbsolutePath, whether File.Exists passed before/after normalization,
  matched library root, and final LinkedChild.ItemId values.
oracle: >
  Independently decode entries using the intended encoding for generated fixtures. For each entry, compute the
  absolute path relative to the playlist directory, then if no file exists try NFC and NFD normalized variants.
  A linked child is expected exactly when the resulting existing file is contained by an eligible library root
  boundary and ILibraryManager.FindByPath returns an item. The number and order of linked children must match
  the resolvable entries. Entries outside roots or missing on disk must be absent.
smallest_plausible_counterexample: >
  hypothetical: Library root is "/media/Music"; playlist contains "../Music Backup/song.mp3" and that file exists
  outside the library but shares a string prefix with "/media/Music". Import creates a LinkedChild even though the
  resolved file is not contained by the actual library root boundary.
positive_control: >
  A resolver that always decodes M3U as UTF-8 must fail on a Windows-1252 playlist containing "Música épica/Canción.mp3"
  when the file exists with those characters.
negative_control: >
  A UTF-8 M3U with one ASCII relative entry under the only eligible library root and FindByPath returning an item
  must resolve to exactly one linked child.
intervention: null
disconfirming_test: >
  If external playlist entries outside library roots are a supported product feature, the containment oracle must
  be relaxed and security expectations moved to a separate authorization property.
exclusion_criteria:
  - The encoding detector lacks registered codepage providers for generated legacy encodings in the test process.
  - The file exists but ILibraryManager.FindByPath intentionally returns null because the item is not indexed.
  - Case-sensitivity differences on non-Windows filesystems unless the oracle is parameterized by platform.
  - Symlink traversal semantics unless explicitly modeled.
reproduction:
  initial_model: Temporary filesystem with library roots, ignored roots, files, and playlist file bytes.
  guarded_transitions:
    - write_playlist: choose format/encoding/path entries and create bytes.
    - import_playlist: call provider GetMetadata or GetM3uItems for targeted M3U checks.
    - mutate_file_timestamp: for HasChanged checks, update playlist file last-write time and observe changed flag.
  reset: Fresh temp directory tree and mocked library manager per trial.
  first_observation_point: After PlaylistItemsProvider.GetMetadata returns MetadataResult and before any later library scan modifies items.
results: []
review: pending
```

## Open Product Questions

1. **Playlist duplicate identity:** `GetPlaylistItems` exposes `PlaylistItemId` as `LinkedChild.ItemId` (`PlaylistsController.cs` lines 557-560), which is not unique for duplicate entries. If duplicates are supported by the database migration, should API clients have a distinct per-entry id for move/remove?
2. **Playlist move index semantics:** `MoveItemAsync` computes indexes over `accessibleChildren`, but the public API text does not clarify whether `newIndex` is in the caller-visible projection or the full playlist.
3. **Collection duplicate policy:** `CollectionManager.AddToCollectionAsync` de-duplicates by item id, unlike playlists. Is collection membership intentionally a set, or should some collection types preserve duplicate/order semantics?
4. **NFO user-data import scope:** Saver exports `isuserfavorite`, `userrating`, and `resume`, while parser evidence found imports for `watched`, `playcount`, and `lastplayed` only. Is that export-only compatibility, or missing import support?
5. **Retired user-data row lifecycle:** `SaveUserData` intentionally keeps retired-key rows and updates them. Should cleanup tasks ever delete or merge retired rows, and what are the guarantees after item deletion/re-add?
6. **Playlist path containment:** `PlaylistItemsProvider.TryResolvePlaylistItem` checks `StartsWith(libraryPath, OrdinalIgnoreCase)`. Should containment be path-boundary aware and symlink-aware across platforms?

## Coverage Gaps

- I did not fully trace `BaseItem.UpdateToRepositoryAsync` and linked-child sort-order persistence, so playlist/collection properties rely on manager-level and migration evidence rather than repository implementation details.
- I did not read all concrete NFO savers/parsers; the NFO property is grounded in shared `BaseNfoSaver`/`BaseNfoParser` behavior and should be specialized per item type in later rounds.
- I did not inspect all authorization policies behind `Policies.CollectionManagement` or playlist route authentication helpers beyond the controller code cited.
- I did not exhaust library scan/refresh provider manager internals; refresh-related expectations are limited to queued-refresh side effects visible at manager call sites.
- I did not inspect every `BaseItem.GetUserDataKeys()` override; user-data properties should be exercised first on AudioBook because existing tests demonstrate multi-key/retired-key behavior there.
