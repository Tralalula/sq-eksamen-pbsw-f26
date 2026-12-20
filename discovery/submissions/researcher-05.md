```yaml
id: RESEARCHER-05-P01
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: backup/restore path confinement and API restore safety
source_evidence:
  - path: target/Jellyfin.Api/Controllers/BackupController.cs
    lines: 57-70
    symbols:
      - Jellyfin.Api.Controllers.BackupController.StartRestoreBackup
  - path: target/Jellyfin.Api/Controllers/BackupController.cs
    lines: 119-125
    symbols:
      - Jellyfin.Api.Controllers.BackupController.SanitizePath
  - path: target/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs
    lines: 75-85
    symbols:
      - Jellyfin.Server.Implementations.FullSystemBackup.BackupService.ScheduleRestoreAndRestartServer
expectation: >
  Any restore request or manifest lookup that supplies a path outside the configured backup directory
  must be confined to a file under IApplicationPaths.BackupPath by stripping directory components and
  recombining only the basename; if the resulting in-directory file does not exist, the API must
  return 404 and must not schedule a restart.
basis: inferred
alternative: >
  Product owners may have intended these endpoints to accept absolute paths anywhere on disk for
  administrative restores; if so, basename confinement would be an intentional restriction rather
  than a correctness requirement.
priority_and_reason: >
  Consequential administrative safety invariant. These endpoints trigger restore/restart behavior.
  A path traversal or arbitrary-path acceptance mistake would let an elevated caller target
  unintended files or probe arbitrary filesystem locations.
preconditions:
  - Authenticated caller satisfies Policies.RequiresElevation.
  - BackupPath is configured.
generator:
  - Generate ArchiveFileName/path values across partitions: simple basename, nested relative path, absolute path, traversal path, sibling-prefix path, mixed separators.
  - Materialize only selected basenames inside BackupPath; keep all out-of-directory referents absent or present independently.
input_partitions:
  - existing basename already inside BackupPath
  - nonexistent basename
  - relative traversal such as ../../outside.zip
  - absolute path such as /tmp/outside.zip or C:\temp\outside.zip
  - nested in-backup relative path such as subdir/archive.zip
trigger_evidence: >
  Observe the actual path passed to IBackupService.ScheduleRestoreAndRestartServer or
  IBackupService.GetBackupManifest. It must equal Path.Combine(BackupPath, Path.GetFileName(Path.GetFullPath(input))).
  For restore, also observe whether NoContent vs NotFound was returned.
oracle: >
  Independent rule: the only admissible filesystem target is the basename-projected path under
  BackupPath, regardless of caller-supplied directories. Pass if restore/manifest lookups use only
  that confined path; return 404 when that confined file does not exist; and only schedule restore
  when that confined file exists.
smallest_plausible_counterexample:
  hypothetical: >
    BackupPath=/srv/jellyfin/backups, request ArchiveFileName='../../etc/passwd'. If the controller
    checks File.Exists on /etc/passwd or schedules restore for /etc/passwd instead of
    /srv/jellyfin/backups/passwd, the property is violated.
positive_control: >
  Stub File.Exists true for an out-of-directory absolute path and false for the confined basename
  path. A wrong implementation that trusts caller paths would return 204 or call
  ScheduleRestoreAndRestartServer with the absolute path; the property must reject that.
negative_control: >
  Place 'good.zip' in BackupPath and request 'good.zip'. The API should return 204 for restore and
  pass the exact confined in-directory path to the backup service.
disconfirming_test: >
  Demonstrate from code or behavior that the API intentionally accepts arbitrary absolute archive
  paths and passes them through unchanged. That would defeat the confinement claim.
exclusion_criteria:
  - Direct calls to BackupService.RestoreBackupAsync bypassing BackupController.
  - Failures caused by authorization, model binding absence, or mocked filesystem inconsistencies.
reproduction:
  - Instantiate BackupController with mocked IBackupService and IApplicationPaths.BackupPath.
  - Call StartRestoreBackup and GetBackup with crafted path strings.
  - Record returned status and captured service arguments.
results: []
review: pending
```

```yaml
id: RESEARCHER-05-P02
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: plugin image serving path confinement
source_evidence:
  - path: target/Jellyfin.Api/Controllers/PluginsController.cs
    lines: 217-258
    symbols:
      - Jellyfin.Api.Controllers.PluginsController.GetPluginImage
  - path: target/tests/Jellyfin.Api.Tests/Controllers/PluginsControllerTests.cs
    lines: 13-129
    symbols:
      - Jellyfin.Api.Tests.Controllers.PluginsControllerTests
expectation: >
  When a plugin manifest supplies ImagePath, the plugin image endpoint must only serve a file if the
  canonical resolved path is inside the plugin's own directory and the file exists. Traversal paths,
  absolute paths, missing files, and sibling-prefix directories must all yield 404 rather than a file.
basis: documented
alternative: >
  A plugin system could intentionally allow images from shared asset directories outside the plugin
  folder. In that product model, this confinement would be too strict.
priority_and_reason: >
  High-impact cross-component invariant between plugin manifests and HTTP file serving. Breaking it
  would expose arbitrary filesystem reads through a public-ish asset endpoint.
preconditions:
  - A LocalPlugin exists for the requested id/version.
  - Manifest.ImagePath is non-null/non-whitespace.
generator:
  - Generate plugin roots plus image paths: in-tree relative, missing in-tree relative, absolute path, ../ traversal, sibling-prefix escape.
  - Optionally generate manifest ImageResourceName for the non-path branch, but keep this property scoped to ImagePath.
input_partitions:
  - relative in-tree existing file
  - relative in-tree missing file
  - ../ traversal escaping plugin root
  - absolute filesystem path
  - sibling-prefix path resolving to '<pluginPath>-evil/...'
trigger_evidence: >
  Observe the controller result type. PhysicalFileResult proves the path-serving branch executed.
  NotFoundResult proves rejection. Capture the served path when a file is returned.
oracle: >
  Independent rule: canonicalized imagePath must start with pluginPath + directory separator and the
  file must exist. Only then may the endpoint return PhysicalFileResult; otherwise it must return 404.
smallest_plausible_counterexample:
  hypothetical: >
    plugin.Path='/plugins/A', manifest.ImagePath='../A-evil/logo.png', and '/plugins/A-evil/logo.png'
    exists. If the endpoint returns that file because it matches the string prefix '/plugins/A',
    the property is violated.
positive_control: >
  Intentionally substitute a buggy oracle implementation that checks StartsWith(pluginPath) without
  requiring the trailing separator; the sibling-prefix test from PluginsControllerTests should be caught.
negative_control: >
  Create '/plugins/A/logo.png' and set ImagePath='logo.png'. The endpoint should return
  PhysicalFileResult.
disconfirming_test: >
  Produce an accepted path outside plugin.Path that is nevertheless considered valid by explicit
  in-repo contract or tests. That would refute the confinement requirement.
exclusion_criteria:
  - Embedded-resource image branch using ImageResourceName.
  - Plugin-not-found cases unrelated to path validation.
reproduction:
  - Reuse the controller setup pattern in tests/Jellyfin.Api.Tests/Controllers/PluginsControllerTests.cs.
  - Vary only manifest.ImagePath and filesystem layout.
results: []
review: pending
```

```yaml
id: RESEARCHER-05-P03
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: configuration update preservation across API shapes
source_evidence:
  - path: target/Jellyfin.Api/Controllers/ConfigurationController.cs
    lines: 128-143
    symbols:
      - Jellyfin.Api.Controllers.ConfigurationController.UpdateBrandingConfiguration
  - path: target/Jellyfin.Api/Controllers/BrandingController.cs
    lines: 30-43
    symbols:
      - Jellyfin.Api.Controllers.BrandingController.GetBrandingOptions
  - path: target/MediaBrowser.Model/Branding/BrandingOptionsDto.cs
    lines: 3-25
    symbols:
      - MediaBrowser.Model.Branding.BrandingOptionsDto
  - path: target/MediaBrowser.Model/Branding/BrandingOptions.cs
    lines: 6-29
    symbols:
      - MediaBrowser.Model.Branding.BrandingOptions
  - path: target/Jellyfin.Api/Controllers/ImageController.cs
    lines: 1663-1668
    symbols:
      - Jellyfin.Api.Controllers.ImageController.GetSplashscreen
  - path: target/Jellyfin.Api/Controllers/ImageController.cs
    lines: 1739-1740
    symbols:
      - Jellyfin.Api.Controllers.ImageController.UpdateSplashscreen
  - path: target/Jellyfin.Api/Controllers/ImageController.cs
    lines: 1764-1768
    symbols:
      - Jellyfin.Api.Controllers.ImageController.DeleteSplashscreen
expectation: >
  Posting branding updates through System/Configuration/Branding must preserve the existing
  BrandingOptions.SplashscreenLocation exactly, because the API DTO intentionally excludes that field
  and the controller mutates only LoginDisclaimer, CustomCss, and SplashscreenEnabled before saving.
basis: documented
alternative: >
  The server might consider any branding update a full replacement that clears unmentioned fields,
  including splashscreen location, to avoid stale assets. That would be a valid but different product choice.
priority_and_reason: >
  High user impact and subtle cross-component invariant: splashscreen files are managed via
  ImageController, but branding text/CSS is managed via ConfigurationController. A mistaken full
  overwrite would silently orphan or disable custom splashscreens.
preconditions:
  - Named configuration store contains a BrandingOptions instance with a non-null SplashscreenLocation.
  - Caller satisfies Policies.RequiresElevation.
stateful_sequence:
  initial_model:
    branding:
      LoginDisclaimer: arbitrary
      CustomCss: arbitrary
      SplashscreenEnabled: arbitrary
      SplashscreenLocation: existing sentinel path
  guarded_transitions:
    - action: GET BrandingController.GetBrandingOptions
      guard: none
      model: exposes only LoginDisclaimer, CustomCss, SplashscreenEnabled
    - action: POST ConfigurationController.UpdateBrandingConfiguration
      guard: DTO omits SplashscreenLocation
      model: only the three DTO-backed fields may change
  reset: Recreate configuration manager/controller fixtures with fresh BrandingOptions.
  first_observation_point: After SaveConfiguration('branding', currentBranding) is invoked.
generator:
  - Generate starting BrandingOptions with varied SplashscreenLocation values, including null, file path, and unusual path strings.
  - Generate BrandingOptionsDto updates changing each exposed field independently and together.
input_partitions:
  - existing non-null SplashscreenLocation with changed text fields
  - existing non-null SplashscreenLocation with no-op update
  - null SplashscreenLocation
trigger_evidence: >
  Capture the object passed to IServerConfigurationManager.SaveConfiguration('branding', ...), or
  read back branding after update. Confirm UpdateBrandingConfiguration executed.
oracle: >
  Independent rule from DTO contract: because BrandingOptionsDto excludes SplashscreenLocation, the
  value saved after UpdateBrandingConfiguration must equal the prior stored SplashscreenLocation,
  while the three exposed fields equal the posted DTO values.
smallest_plausible_counterexample:
  hypothetical: >
    Existing branding has SplashscreenLocation='/config/branding/splash.png'. POSTing a DTO that only
    changes CustomCss results in saved branding with SplashscreenLocation=null. Splashscreen retrieval
    then falls back instead of serving the configured image.
positive_control: >
  Replace the controller logic with a naive deserialization into a new BrandingOptions object and save
  it directly. That would clear SplashscreenLocation and must be caught.
negative_control: >
  Start with SplashscreenLocation='/config/branding/splash.png', post new LoginDisclaimer/CustomCss
  values, and verify those fields change while SplashscreenLocation remains '/config/branding/splash.png'.
disconfirming_test: >
  Find an in-repo caller, contract, or test showing that branding POST is intended to clear hidden
  fields or replace the whole named configuration. That would invalidate the preservation claim.
exclusion_criteria:
  - Uploading or deleting splashscreen through ImageController, which intentionally mutates SplashscreenLocation.
  - Direct writes to the branding named configuration bypassing ConfigurationController.
reproduction:
  - Mock IServerConfigurationManager.GetConfiguration('branding') to return a seeded BrandingOptions.
  - Invoke UpdateBrandingConfiguration.
  - Assert on the saved BrandingOptions instance.
results: []
review: pending
```

```yaml
id: RESEARCHER-05-P04
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: backup creation under adverse concurrent library state
source_evidence:
  - path: target/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs
    lines: 269-277
    symbols:
      - Jellyfin.Server.Implementations.FullSystemBackup.BackupService.CreateBackupAsync
  - path: target/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs
    lines: 288-305
    symbols:
      - Jellyfin.Server.Implementations.FullSystemBackup.BackupService.CreateBackupAsync
  - path: target/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs
    lines: 309-486
    symbols:
      - Jellyfin.Server.Implementations.FullSystemBackup.BackupService.CreateBackupAsync
expectation: >
  Backup creation must fail fast with InvalidOperationException before any backup archive is created,
  any scheduled database optimization is run, or any backup side effects occur when ILibraryManager.IsScanRunning is true.
basis: inferred
alternative: >
  Product owners may permit backups during scans and accept a best-effort snapshot; in that design,
  the scan-running check would be advisory rather than a hard gate.
priority_and_reason: >
  Consequential consistency invariant under adverse conditions. The code comment explicitly cites
  snapshot inconsistency and contention with scans. Violating this would risk unusable or misleading backups.
preconditions:
  - BackupService is invoked through CreateBackupAsync.
  - ILibraryManager.IsScanRunning can be controlled in the fixture.
generator:
  - Toggle IsScanRunning between false and true.
  - Vary backup options, available free space, and presence of directories only after establishing the scan gate.
input_partitions:
  - scan not running
  - scan running
trigger_evidence: >
  Observe entry into CreateBackupAsync and capture calls to RunScheduledOptimisation, filesystem
  archive creation, and returned/raised result. The trigger is qualified only when IsScanRunning=true.
oracle: >
  Independent rule from the explicit scan comment and early guard: with IsScanRunning=true,
  CreateBackupAsync must throw InvalidOperationException and must not call
  IJellyfinDatabaseProvider.RunScheduledOptimisation, must not create/open the target zip file, and
  must not return a manifest.
smallest_plausible_counterexample:
  hypothetical: >
    ILibraryManager.IsScanRunning=true, yet CreateBackupAsync still runs database optimisation and
    creates 'jellyfin-backup-....zip' before later failing. That violates the fail-fast requirement.
positive_control: >
  Mutate the implementation to move the IsScanRunning guard after RunScheduledOptimisation or after
  opening the output file. The property must reject that.
negative_control: >
  With IsScanRunning=false and sufficient free space, backup creation may proceed to optimisation and
  archive creation; the property should not reject that path.
disconfirming_test: >
  Show a committed test or contract that expects successful backup creation while scans are active.
  That would defeat the inferred hard-gate property.
exclusion_criteria:
  - Failures caused solely by low free space or unrelated IO errors when IsScanRunning=false.
  - Restore operations.
reproduction:
  - Build BackupService with mocked ILibraryManager.
  - For IsScanRunning=true, assert InvalidOperationException and zero calls to optimisation/filesystem creation.
results: []
review: pending
```

```yaml
id: RESEARCHER-05-P05
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: backup robustness against localized database corruption
source_evidence:
  - path: target/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs
    lines: 322-376
    symbols:
      - Jellyfin.Server.Implementations.FullSystemBackup.BackupService.CreateBackupAsync
  - path: target/Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs
    lines: 383-402
    symbols:
      - Jellyfin.Server.Implementations.FullSystemBackup.BackupService.CreateBackupAsync
  - path: target/tests/Jellyfin.Server.Implementations.Tests/FullSystemBackup/BackupServiceTests.cs
    lines: 26-121
    symbols:
      - Jellyfin.Server.Implementations.Tests.FullSystemBackup.BackupServiceTests.CreateBackupAsync_WithCorruptKeyframeDataRow_SkipsRowAndCompletesBackup
expectation: >
  A corrupt row that causes async enumeration of a table to throw while moving to the next entity
  must be skipped and logged, and backup creation must still succeed with the remaining healthy rows
  from that table included in the archive.
basis: documented
alternative: >
  Some backup systems choose fail-stop semantics on any read corruption to avoid silently incomplete
  archives. If that were the intended contract, skipping would be too lenient.
priority_and_reason: >
  High operational impact. Administrators rely on backups even when one row is damaged; the included
  regression test shows this is an explicitly preserved recovery behavior.
preconditions:
  - At least one table can produce a MoveNextAsync exception for one row and valid entities for another.
  - Backup passes independent prechecks such as scan not running and free space.
generator:
  - Seed a tiny database with one healthy row and one directly-corrupted row in the same table.
  - Prefer KeyframeData because an in-repo test already demonstrates malformed JSON in KeyframeTicks.
input_partitions:
  - all rows healthy
  - one corrupt row followed by healthy row
  - one corrupt row with no healthy peers
trigger_evidence: >
  Observe that the enumerator path logs or otherwise experiences a MoveNextAsync exception for the
  target table, and that CreateBackupAsync nevertheless returns a manifest and writes the archive.
oracle: >
  Independent oracle from the archive contents: the table's JSON entry must be valid JSON array;
  healthy rows must still be present; the specific corrupt row may be absent; and overall backup
  creation must complete successfully.
smallest_plausible_counterexample:
  hypothetical: >
    Database has one valid KeyframeData row and one malformed row. Backup aborts with an exception or
    produces no archive at all, despite the healthy row being representable. That violates the property.
positive_control: >
  A fail-stop implementation that rethrows MoveNextAsync exceptions for corrupt rows must be caught.
negative_control: >
  A database containing only healthy rows should produce an archive with all rows present and still
  satisfy the oracle.
disconfirming_test: >
  Demonstrate that the checked corruption occurs during entity serialization rather than enumeration
  and that the product intentionally aborts in that case; this would narrow, not fully defeat, the property.
exclusion_criteria:
  - Corruption that occurs after the row is already materialized and causes JsonSerializer.SerializeToDocument to throw; current code rethrows there.
  - Backup failures caused by unrelated IO, free-space, or scan-state gates.
reproduction:
  - Follow the setup in tests/Jellyfin.Server.Implementations.Tests/FullSystemBackup/BackupServiceTests.cs.
  - Parse the resulting Database/<Table>.json entry and compare surviving rows.
results: []
review: pending
```

```yaml
id: RESEARCHER-05-P06
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: authenticated user scoping in search/filter APIs
source_evidence:
  - path: target/Jellyfin.Api/Helpers/RequestHelpers.cs
    lines: 67-85
    symbols:
      - Jellyfin.Api.Helpers.RequestHelpers.GetUserId
  - path: target/tests/Jellyfin.Api.Tests/Helpers/RequestHelpersTests.cs
    lines: 23-97
    symbols:
      - Jellyfin.Api.Tests.Helpers.RequestHelpersTests.GetUserId_IsAdmin
      - Jellyfin.Api.Tests.Helpers.RequestHelpersTests.GetUserId_IsApiKey_EmptyGuid
      - Jellyfin.Api.Tests.Helpers.RequestHelpersTests.GetUserId_IsApiKey_Null
      - Jellyfin.Api.Tests.Helpers.RequestHelpersTests.GetUserId_IsUser
  - path: target/Jellyfin.Api/Controllers/FilterController.cs
    lines: 55-64
    symbols:
      - Jellyfin.Api.Controllers.FilterController.GetQueryFiltersLegacy
  - path: target/Jellyfin.Api/Controllers/FilterController.cs
    lines: 114-129
    symbols:
      - Jellyfin.Api.Controllers.FilterController.GetQueryFilters
  - path: target/Jellyfin.Api/Controllers/ItemsController.cs
    lines: 263-274
    symbols:
      - Jellyfin.Api.Controllers.ItemsController.GetItems
expectation: >
  For non-administrator authenticated users, endpoints that flow userId through RequestHelpers.GetUserId
  must not allow querying another user's scope: supplying a different userId must raise a security
  failure rather than returning data for that other user. Administrators may use another userId, and
  API-key callers may omit userId.
basis: documented
alternative: >
  Some systems allow users to inspect shared-library views for another user by explicit userId without
  elevating. Under that product decision, the thrown SecurityException would be overly restrictive.
priority_and_reason: >
  High confidentiality impact across search and filtering surfaces. The invariant is subtle because
  multiple controllers reuse the helper and some endpoints accept optional userId.
preconditions:
  - Caller is authenticated.
  - Endpoint uses RequestHelpers.GetUserId to resolve scope.
generator:
  - Generate claims principals for ordinary user, administrator, and API key.
  - Generate requested userId equal to auth user, different from auth user, null, and Guid.Empty.
input_partitions:
  - ordinary user with same userId
  - ordinary user with different userId
  - administrator with different userId
  - API key with null/empty userId
trigger_evidence: >
  Observe RequestHelpers.GetUserId return value or raised exception, and on controller paths verify
  whether the request reaches downstream query construction versus failing early.
oracle: >
  Independent rule from helper logic and tests: non-admin + different non-empty requested userId must
  throw SecurityException; same-user requests must resolve to that userId; admin requests may resolve
  to another userId; API-key requests may resolve to Guid.Empty when unspecified.
smallest_plausible_counterexample:
  hypothetical: >
    A user authenticated as U1 calls Items or Filters2 with userId=U2 and receives U2-scoped results
    instead of a security failure. That violates the access-control invariant.
positive_control: >
  Stub or mutate the helper to return the requested userId unconditionally. Cross-user queries would
  then succeed and must be caught.
negative_control: >
  Authenticated user U1 requests with userId=U1 or omits it; the resolved scope should be U1 rather
  than causing a security failure.
disconfirming_test: >
  Find an in-repo endpoint contract explicitly permitting non-admin cross-user reads despite using
  RequestHelpers.GetUserId. That would refute the generalized claim.
exclusion_criteria:
  - Endpoints that do not use RequestHelpers.GetUserId.
  - API-layer translation differences between thrown SecurityException and final HTTP status code.
reproduction:
  - Unit-test RequestHelpers.GetUserId directly, then exercise representative controllers that call it.
results: []
review: pending
```

```yaml
id: RESEARCHER-05-P07
revision: 1
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: sorting/pagination and by-name search consistency
source_evidence:
  - path: target/Jellyfin.Api/Helpers/RequestHelpers.cs
    lines: 35-58
    symbols:
      - Jellyfin.Api.Helpers.RequestHelpers.GetOrderBy
  - path: target/tests/Jellyfin.Api.Tests/Helpers/RequestHelpersTests.cs
    lines: 16-20
    symbols:
      - Jellyfin.Api.Tests.Helpers.RequestHelpersTests.GetOrderBy_Success
  - path: target/tests/Jellyfin.Api.Tests/Helpers/RequestHelpersTests.cs
    lines: 99-137
    symbols:
      - Jellyfin.Api.Tests.Helpers.RequestHelpersTests.GetOrderBy_Success_TestData
  - path: target/Jellyfin.Api/Controllers/SearchController.cs
    lines: 103-127
    symbols:
      - Jellyfin.Api.Controllers.SearchController.GetSearchHints
  - path: target/Emby.Server.Implementations/Library/Search/SearchManager.cs
    lines: 246-260
    symbols:
      - Emby.Server.Implementations.Library.Search.SearchManager.GetSearchHintsAsync
expectation: >
  Search-hint pagination must be applied after global score ordering, so page concatenation is prefix-consistent:
  for a fixed query and stable library, requesting page 1 and page 2 separately should yield the same item order
  as taking the corresponding prefix and suffix from the unpaged result. This depends on StartIndex/Limit being
  applied only after candidate scoring and ordering.
basis: inferred
alternative: >
  The product could define each page as independently ranked or provider-truncated, allowing page-local
  reordering or instability across requests.
priority_and_reason: >
  User-visible query contract affecting autocomplete and incremental loading. Pagination bugs here are
  subtle and can duplicate, skip, or reshuffle results between pages.
preconditions:
  - Stable search corpus and scoring for repeated requests.
  - Same query parameters except pagination knobs.
bounded_progress:
  clock: none
  start: invocation of SearchController.GetSearchHints or SearchManager.GetSearchHintsAsync
  deadline: method return
  cancellation: none required for the proposed check
  timeout_verdict: inconclusive if backing search manager is made nondeterministic by the harness
generator:
  - Generate small corpora and search terms with multiple matches and nontrivial score ties.
  - Query with combinations of StartIndex in [0,1,n] and Limit in [1,2,n].
input_partitions:
  - unpaged full result
  - first page only
  - second page only
  - zero matches
trigger_evidence: >
  Confirm SearchManager.GetSearchHintsAsync reaches orderedResults construction and that StartIndex/Limit
  are non-null for paged runs. Capture returned ordered item ids.
oracle: >
  Independent relation oracle: for identical non-pagination inputs, concat(page(start=0,limit=k),
  page(start=k,limit=m)) must equal the first k+m ids of the unpaged result, and each paged result must
  equal the corresponding slice of the unpaged result.
smallest_plausible_counterexample:
  hypothetical: >
    Unpaged result ids are [A,B,C,D]. Querying limit=2 returns [A,B], but querying start=2,limit=2
    returns [D,C] or [B,C]. Either observation violates post-order pagination.
positive_control: >
  A wrong implementation that applies pagination before sorting/scoring or re-runs a provider-limited
  search independently per page should be rejected by the slice comparison.
negative_control: >
  A stable implementation with zero matches or a single page should satisfy the slice relation trivially.
disconfirming_test: >
  Evidence that the search provider itself intentionally exposes unstable per-page ranking semantics,
  documented in code/tests, would weaken or defeat this property.
exclusion_criteria:
  - Concurrent library mutations between page requests.
  - Exact-score tie behavior if the underlying score source is intentionally nondeterministic; in that
    case the check should be restricted to corpora with strict score order.
reproduction:
  - Invoke SearchManager.GetSearchHintsAsync with identical query except StartIndex/Limit.
  - Compare ids from paged results against slices of the unpaged result.
results: []
review: pending
```

## Open Product Questions

- `SearchController.GetSearchHints` sets `UserId = userId.Value` after `RequestHelpers.GetUserId(User, userId)`. For anonymous API-key-like contexts this helper can return `Guid.Empty` per tests. Is `Guid.Empty` an intentional “all users / no user” sentinel for search, or should this path reject when no real user is present?
- `ConfigurationController.UpdateNamedConfiguration` throws `ArgumentException` when deserialization returns null and relies on `GetConfigurationType(key)` for unknown keys. What exact HTTP status contract is intended for malformed JSON vs unknown configuration key?
- `BackupController.SanitizePath` flattens subdirectories to the basename. Is that deliberate UX? It means a valid backup stored in a nested folder under `BackupPath` becomes unreachable by path.
- `PluginsController.GetPluginManifest` uses `[HttpPost("{pluginId}/Manifest")]` though it is a read operation. Is POST intentional for compatibility, or should clients expect GET semantics here?

## Coverage Gaps

- I did not deeply trace full item-query SQL generation from `ItemsController.GetItems` into repository ordering/filtering, so there are likely additional strong properties around combined `sortBy`/`sortOrder`, `IncludeOwnedItems`, and `CollapseBoxSetItems`.
- I did not inspect backup restore tests; restore path traversal inside archive entries and database restore transactional semantics deserve dedicated properties.
- Plugin configuration update behavior (`UpdatePluginConfiguration`) was not explored beyond controller shape; there may be subtle null-body or partial-update invariants.
- No direct tests were found for `SearchController`; its paging/ordering contract is inferred from implementation and would benefit from complementary evidence in callers or UI expectations.
