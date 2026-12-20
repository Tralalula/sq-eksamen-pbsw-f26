## Proposal ID: RESEARCHER-03-P01

**Code Evidence Verification**

- The cited equal-length branch is real:
  - `target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs:34-47` chooses `ComputeEqualLengthSegments(...)` unless all of these hold: `IsRemuxingVideo`, `MediaSourceId is not null`, and `TryExtractKeyframes(...)` succeeds.
  - `CreateMainPlaylist` emits `runtimeTicks` and `actualSegmentLengthTicks` in each segment URI at lines `91-99`, and initializes `currentRuntimeInSeconds` to `0` at line `83`.
  - `ComputeEqualLengthSegments` at `188-213` uses exact tick arithmetic for segment lengths.
  - The test data at `target/tests/Jellyfin.MediaEncoding.Hls.Tests/Playlist/DynamicHlsPlaylistGeneratorTests.cs:63-75` exists as claimed.

- Minor issue: the proposal says “video is not remuxing, MediaSourceId is null, or keyframe extraction is disallowed/fails” which is directionally right, but the actual guard is conjunction-based on the remux path; equal-length is the fallback for **any** failure of the whole `if` at `38-40`.

- Important nuance missed: `CreateMainPlaylist` also emits an `#EXT-X-MAP` init URI for fMP4 at `69-81` with `actualSegmentLengthTicks=0` and `runtimeTicks=0`. A parser that blindly sums *all* query parameters in the playlist will include the map line.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- emits correct `runtimeTicks`/`actualSegmentLengthTicks` query params,
- but wrong `#EXTINF` durations or wrong segment count/ordering in the actual HLS structure.

Because the oracle only inspects query parameters, a playlist with invalid `#EXTINF` lines could still pass.

**Oracle Critique (Too Strict / Legitimate Failure)**

A legitimate 12.4.0 behavior that could falsely fail:
- For fMP4 (`segmentExtension == ".mp4"`), the playlist includes the `#EXT-X-MAP` line with `actualSegmentLengthTicks=0` at `72-79`. If the oracle expects every parsed URI with those parameters to correspond to a media segment count from `ComputeEqualLengthSegments`, it can overcount or misclassify.
- Also, `ComputeEqualLengthSegments` throws only for `desiredSegmentLengthMs == 0 || totalRuntimeTicks == 0` (`190-193`), not all non-positive values. Negative values are not excluded by code and may behave oddly; the proposal overstates the exclusion domain as “non-positive”.

**Overturning / Disconfirming Test**

Generate equal-length playlists for both:
1. `SegmentContainer="ts"`
2. `SegmentContainer="mp4"`

Then parse only URIs following `#EXTINF` lines, excluding `#EXT-X-MAP`. If the property only holds after excluding the map URI, the current oracle is too broad.

**Recommended Revision (rev 2)**

- Narrow trigger to: `MediaSourceId == null OR !IsRemuxingVideo OR TryExtractKeyframes(...) == false`.
- Restrict parsing to URIs immediately following `#EXTINF` records; explicitly exclude `#EXT-X-MAP`.
- Add an independent check that the number of `#EXTINF` records equals `ComputeEqualLengthSegments(...).Length`.
- Narrow invalid-input exclusion to the actual throw domain: `desiredSegmentLengthMs == 0 || totalRuntimeTicks == 0`, or otherwise explicitly constrain generator to positive values.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **KEEP**

Good property; just tighten the trigger/oracle around `#EXT-X-MAP` and exact invalid-domain semantics.

---

## Proposal ID: RESEARCHER-03-P02

**Code Evidence Verification**

- `ComputeSegments` exists at `target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs:155-186`.
- The clamp is exactly:
  - if `KeyframeTicks.Count > 0 && TotalDuration < lastKeyframe`, replace `keyframeData` with `TotalDuration = lastKeyframe` (`157-160`).
- This means the proposal’s “effective duration is max(TotalDuration, last keyframe tick), which the function applies when TotalDuration is zero or less than the final keyframe” is essentially correct for non-empty keyframes.
- Tests at `target/tests/.../DynamicHlsPlaylistGeneratorTests.cs:77-104` do cover:
  - empty keyframes => `[10.0]`
  - single keyframe
  - overshoot clamp.

But there are inaccuracies:
- The proposal claims “strictly positive segment lengths when TotalDuration (or clamped effective duration) is positive.” This is not guaranteed for arbitrary sorted inputs; duplicate keyframes or an initial keyframe already at cut time could generate zero-length segments because the code does not validate uniqueness.
- The proposal says cumulative cut points are “strictly increasing”; code only guarantees that if keyframes are strictly increasing and no zero-length segment is emitted. No validation enforces that.
- The proposal’s “effectiveDuration = TotalDuration > 0 ? TotalDuration : (TotalDuration < lastKeyframe ? lastKeyframe : 0)” is not the actual code for all cases. Actual code clamps whenever `TotalDuration < lastKeyframe`, even if `TotalDuration` is positive.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- returns positive segments summing correctly, but cuts at the wrong keyframes.
For example, it could collapse multiple keyframe boundaries into fewer segments yet preserve total duration and positivity.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate Jellyfin 12.4.0 behavior that could fail:
- Empty keyframe list with positive `TotalDuration` returns one segment `[TotalDuration]` (`179-182`), so the “boundary simulation” must allow no internal cuts.
- Duplicate/same-valued keyframes are not rejected anywhere in `KeyframeData` (`target/src/Jellyfin.MediaEncoding.Keyframes/KeyframeData.cs:15-29`) or `ComputeSegments`; a sorted-but-non-strict input could legitimately produce a zero-length segment. The proposal excludes unsorted inputs but not duplicates, so it is too strict for direct unit-level testing of `ComputeSegments`.

**Overturning / Disconfirming Test**

Use `KeyframeData(totalDuration: 10s, keyframeTicks: [0, 6s, 6s, 10s])` with `desiredSegmentLengthMs=6000`.
- If the method returns a zero-length segment or otherwise non-strict boundaries, that would refute the current “strictly positive / strictly increasing” claim while still matching current implementation permissiveness.

**Recommended Revision (rev 2)**

- Narrow domain to **strictly increasing unique keyframe ticks** only.
- Correct effective-duration definition to the actual code: `effectiveDuration = keyframeTicks.Count > 0 && TotalDuration < lastKeyframe ? lastKeyframe : TotalDuration`.
- Strengthen oracle by independently simulating the greedy cut rule `if keyframe >= desiredCutTime` rather than only checking positivity/sum.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 2
- `total`: 5
- `disposition`: **REVISE**

Strong area, but current expectation overclaims beyond what the code/tests justify.

---

## Proposal ID: RESEARCHER-03-P03

**Code Evidence Verification**

- The cited code exists and largely matches:
  - `target/Jellyfin.Api/Helpers/DynamicHlsHelper.cs:192-205` computes `subtitleGroup`, then explicitly nulls it when `state.SubtitleStream is not null && state.SubtitleDeliveryMethod == SubtitleDeliveryMethod.Encode`.
  - `207-210` calls `AddSubtitles(...)` only when `subtitleGroup` is non-empty.
  - `345-368` appends `SUBTITLES="subs"` to variants only when `subtitleGroup` is non-empty.
- So the main claim is correct: a selected burned-in subtitle stream suppresses external subtitle group generation in this code path.

But “basis: documented” is too strong. This is implementation-inferred; I do not see a separate product contract comment beyond code comments.

Missed nuance:
- `subtitleGroup` is also enabled when `EnableSubtitlesInManifest` is true even if delivery method is not HLS (`197-199`).
- `AddSubtitles` itself may return early for `Drop` or null subtitle stream; the proposal mentions Drop exclusion, good.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- suppresses all `#EXT-X-MEDIA:TYPE=SUBTITLES` lines in Encode mode,
- but also suppresses unrelated legitimate subtitle entries for *other* text subtitle streams in situations where the product might want manifest subtitles.

Since current code suppresses the whole group, this is probably fine for current version, but the oracle doesn’t distinguish “no duplicate burned-in path” from “no subtitle manifest support at all.”

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate behavior likely to falsely fail:
- The proposal says “no `#EXT-X-MEDIA:TYPE=SUBTITLES` line may be emitted for that subscription, even when text subtitle streams exist...” However current code suppresses the **entire subtitle group**, not just the selected/burned-in subscription. If a future or alternative state setup included other text streams, an oracle trying to associate entries to “that subscription” may become ambiguous.
- Also, the proposal assumes “exactly one delivery path,” but this helper only emits a manifest. It does not itself prove burn-in happened in packets.

**Overturning / Disconfirming Test**

Construct two states with identical text subtitle streams:
1. `SubtitleDeliveryMethod = Encode`, `SubtitleStream != null`
2. `SubtitleDeliveryMethod = Hls`, `SubtitleStream != null`

Check both:
- count of `#EXT-X-MEDIA:TYPE=SUBTITLES`
- presence/absence of `SUBTITLES="subs"` on `#EXT-X-STREAM-INF`

If Encode still emits either marker, the property holds as a bug. If neither state emits subtitle markers, setup never reached the intended path.

**Recommended Revision (rev 2)**

- Change `basis` to **inferred**.
- Narrow oracle to what this helper actually controls:
  - In Encode mode with selected subtitle stream, returned master playlist contains **no** `#EXT-X-MEDIA:TYPE=SUBTITLES` lines and **no** `SUBTITLES="..."` attribute on variants.
- Avoid claiming packet-level “rendered video packets” from a manifest-only observation.

**Rubric Score (0-2 each)**

- `user_impact`: 1
- `strength_of_expectation`: 2
- `feasibility_of_check`: 2
- `total`: 5
- `disposition`: **REVISE**

Solid, but the stated contract should be reduced to manifest observables only.

---

## Proposal ID: RESEARCHER-03-P04

**Code Evidence Verification**

- Strongly supported by code:
  - `CreateMainPlaylist` emits `#EXT-X-MAP:URI="...-1.mp4...&runtimeTicks=0&actualSegmentLengthTicks=0"` at `target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs:69-81`.
  - `GetDynamicSegment` computes `segmentPath = GetSegmentPath(..., segmentId)` **before** rewriting `segmentId = 0` when `segmentId == -1` (`target/Jellyfin.Api/Controllers/DynamicHlsController.cs:1452-1479`).
  - `GetCommandLineArguments` sets `-hls_fmp4_init_filename` to `outputPrefix + "-1" + outputExtension` on Windows or basename `...-1.mp4` on Unix at `1600-1608`.
- `GetSegmentPath` exists at `1916-1922` (not shown in the excerpt, but cited path is plausible and consistent with callsite use).
- So the key cross-layer filename invariant is real.

Missed nuance:
- On non-Windows, ffmpeg is configured with only the filename stem, not the full path (`1606-1607`), relying on output folder context.
- If the init file already exists, `GetDynamicSegment` may return existing file path without spawning ffmpeg (`1464-1468`).

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- names the init file `-1.mp4`,
- but writes it in the wrong directory or emits a playlist URI that resolves to a different route/query than the segment endpoint actually serves.

Comparing only suffix/base name is weaker than end-to-end retrievability.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate 12.4.0 nuance:
- On Unix, command line contains only basename for `-hls_fmp4_init_filename` (`1606-1607`), not exactly the same path as `segmentPath`. An oracle requiring exact full-path equality would falsely fail.
- Also, if the file already exists (`1464`), no ffmpeg process or command capture occurs; excluding that case is necessary and the proposal does note this.

**Overturning / Disconfirming Test**

Three-step check:
1. Generate mp4 playlist and parse `EXT-X-MAP` URI.
2. Call `GetSegmentPath(..., -1)` and confirm basename matches `...-1.mp4`.
3. Capture `GetCommandLineArguments(...)` and assert `-hls_fmp4_init_filename` contains basename `...-1.mp4`, not necessarily identical full path on Unix.

If only basename matches but routing fails to serve `-1`, separate routing defect from filename defect.

**Recommended Revision (rev 2)**

- Make oracle explicitly platform-sensitive:
  - Windows: full init path may match `outputPrefix-1.mp4`
  - Unix: basename `outputFileNameWithoutExtension-1.mp4` is sufficient.
- Prefer end-to-end observable: requesting playlisted `EXT-X-MAP` URI should return init bytes or existing file, not just argument string agreement.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 1
- `total`: 5
- `disposition`: **KEEP**

Good property; main refinement is platform-aware oracle wording.

---

## Proposal ID: RESEARCHER-03-P05

**Code Evidence Verification**

- `Dispose(bool)` exists exactly as cited:
  - early `_disposed` guard at `143-146`
  - `_stream.Dispose()` then `_transcodeManager?.OnTranscodeEndRequest(_job)` when `_job is not null` at `150-157`
  - `_disposed = true` in `finally` at `160-163`
- `StopReading` and `ReadAsync` are correctly cited.
- However, the proposal’s expectation “second Dispose must not throw” is only true if the first dispose completed enough to set `_disposed`. If `_stream.Dispose()` throws, the exception propagates, then `_disposed` is still set in `finally`, so second dispose returns silently. That’s subtler than proposed.

More importantly, the proposal says “the `_disposed` flag must prevent both repeated notification and repeated base disposal.” The code sets `_disposed` before `base.Dispose(disposing)` returns, but if `_stream.Dispose()` throws, `base.Dispose(disposing)` still runs from `finally`. The stream-layer behavior is more exception-sensitive than proposed.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- calls `OnTranscodeEndRequest` exactly once,
- but leaks `_stream` disposal or never closes the underlying file handle.
A fake stream “Dispose count” is not enough unless the oracle also checks closed/read-fails semantics.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate 12.4.0 behavior that would fail the property:
- If underlying `_stream.Dispose()` throws, the first `Dispose()` **will throw** because the exception is not caught (`150-152`, `160-163`). The proposal says “the second Dispose must not throw,” which is fine, but parts of the broader expectation imply dispose safety more generally than the implementation guarantees.
- Also, there is no constructor null-check enforcing “null manager with non-null job as fatal” in this class; that exclusion criterion is unsupported by cited code.

**Overturning / Disconfirming Test**

Use a custom stream whose first `Dispose()` throws and counts calls:
- First `Dispose()` on `ProgressiveFileStream` should throw.
- Second `Dispose()` should return without invoking manager again because `_disposed` was set in `finally`.
This would overturn any stronger “Dispose never throws” interpretation.

**Recommended Revision (rev 2)**

- Narrow property to:
  - for a non-throwing underlying stream, repeated `Dispose()` invokes `OnTranscodeEndRequest` at most once and does not throw on subsequent calls.
- Split exception-path behavior into a separate property:
  - if underlying stream dispose throws, `_disposed` is still set and repeated notification is suppressed.

**Rubric Score (0-2 each)**

- `user_impact`: 1
- `strength_of_expectation`: 1
- `feasibility_of_check`: 2
- `total`: 4
- `disposition`: **REVISE**

Useful but currently overstates cleanup guarantees and includes an unsupported exclusion rationale.

---

## Proposal ID: RESEARCHER-03-P06

**Code Evidence Verification**

- This proposal is very well grounded:
  - `DiscoverExistingTrickplayAsync` at `target/Jellyfin.Server.Implementations/Trickplay/TrickplayManager.cs:140-175`
  - comment at `145-146`: “Checking both locations avoids dropping rows mid- SaveTrickplayWithMedia migration.”
  - deletion guard is exactly `if (!HasTrickplayTiles(localDir) && !HasTrickplayTiles(mediaDir))` at `151-156`.
- `MoveGeneratedTrickplayDataAsync` also supports the migration context at `83-124`.
- `GetTrickplayDirectory` citation lines are slightly off in the proposal (`151-153` there are actually local/mediaDir assignments in `DiscoverExistingTrickplayAsync`, not the method definition), but the behavior claim itself is correct.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- preserves rows whenever either directory exists, even if neither contains `*.jpg` tiles.
The proposal correctly mentions tiles, but an oracle based only on directory existence would be too weak.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate nuance:
- Discovery later scans only regex-matching subdirectories with `*.jpg` files (`183-207`). If a directory exists with corrupt/non-jpg contents, the row may be deleted as orphaned because `HasTrickplayTiles` is tile-based, not generic-file-based. A too-broad oracle saying “any file in either location preserves row” would be wrong.
- Cancellation can stop before row scan (`150`, `185`), so deletion/non-deletion is not always meaningful unless trigger is proven.

**Overturning / Disconfirming Test**

Seed one DB row and create these four states:
1. local has jpg, media empty
2. local empty, media has jpg
3. both have jpg
4. both absent/empty

Observe row retention/deletion. Then replace jpgs with non-jpg files to verify the rule is specifically tile-based, not directory-based.

**Recommended Revision (rev 2)**

- Correct the `source_evidence` reference for `GetTrickplayDirectory` or remove it if unnecessary.
- Tighten oracle wording to `*.jpg` tile presence, not mere folder existence.
- Good candidate to keep as-is otherwise.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **KEEP**

One of the strongest proposals in the set.

---

## Proposal ID: RESEARCHER-03-P07

**Code Evidence Verification**

- `MatroskaKeyframeExtractor.GetKeyframeData` exists at `target/src/Jellyfin.MediaEncoding.Keyframes/Matroska/MatroskaKeyframeExtractor.cs:20-74`.
- It:
  - finds video track number (`28-38`)
  - reads cues
  - only adds keyframes where `trackNumber == videoTrackNumber` (`62-65`)
  - returns `new KeyframeData(ScaleToTicks(info.Duration ?? 0, info.TimestampScale), keyframes)` (`72`)
- `ScaleToTicks` overloads exist at `76-86`.
- The downstream clamp in `ComputeSegments` is real at `target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs:157-160`.

But there are some overclaims:
- “final tick is non-negative” is plausible because cue times are read as `ulong`, but overflow from `(long)unscaledValue * timestampScale / 100` at `79` is unchecked and can wrap. For realistic files this may not matter, but the source does not guarantee non-negative for arbitrary fixture generation.
- “must yield a clampable keyframe set preserving a positive stream duration” is only downstream-true when `keyframes` is non-empty and `last keyframe > 0`.
- The proposal cites `target/src/Jellyfin.MediaEncoding.Hls/Playlist/DynamicHlsPlaylistGenerator.cs` lines `157-160` as if they consume Matroska output specifically; really they are generic `KeyframeData` behavior.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- returns video-track-only keyframes with correct last tick and zero duration,
- but mis-scales intermediate cue times.
Since the proposed singled-out case focuses heavily on “single keyframe positive segment,” it may miss wrong scaling for multi-cue files.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate 12.4.0 behavior:
- If `Cues` contains no cue for the video track, `keyframes` can be empty and `TotalDuration` can be `0`; then `ComputeSegments` returns empty because `remaining` is `0`. The proposal excludes empty-cues cases, but the broader claim about “missing/zero duration must yield a clampable keyframe set” is too broad without that exclusion.
- Also, overflow/large timestamp edge cases are not guarded in code; an oracle asserting “non-negative” over synthetic extreme values would be too strict relative to actual implementation.

**Overturning / Disconfirming Test**

Use a multi-track MKV fixture where cues exist for audio and video, and verify only video-track cue times are returned. Then use:
- no duration + one video cue
- no duration + multiple video cues
This distinguishes the extractor property from the downstream clamp property.

**Recommended Revision (rev 2)**

- Split into two narrower properties or merge with P02:
  1. extractor returns only video-track cue times scaled by `timestampScale / 100`
  2. downstream `ComputeSegments` clamps `TotalDuration` up to last keyframe when needed.
- If kept standalone, narrow domain to realistic non-overflow cue/timestampScale inputs and non-empty video cues.

**Rubric Score (0-2 each)**

- `user_impact`: 1
- `strength_of_expectation`: 1
- `feasibility_of_check`: 1
- `total`: 3
- `disposition`: **MERGE**

Best merged into P02 as the Matroska-backed input source for `KeyframeData`; as written it straddles extractor and consumer and is less crisp.

---

## Proposal ID: RESEARCHER-06-P01

**Code Evidence Verification**

- Core evidence is correct:
  - `MyXmlSerializer.SerializeToFile` uses `new FileStream(file, FileMode.Create, FileAccess.Write)` at `target/Emby.Server.Implementations/Serialization/MyXmlSerializer.cs:72-77`.
  - `BaseConfigurationManager.ReplaceConfiguration` assigns `CommonConfiguration = newConfiguration; SaveConfiguration();` at `195-196`.
  - `SaveConfiguration(string, object)` updates `_configurations` before serializing at `342` then `349`.
  - `ConfigurationHelper.GetXmlConfiguration` catches all exceptions, creates default instance, and rewrites file if serialized bytes differ at `20-57`.
- However one cited behavior is overstated:
  - The proposal says `JellyfinMigrationService.CheckFirstTimeRunOrMigration ... branches setup vs existing-server check on system.xml deserialization`. That specific method/lines were not verified here; the configuration corruption risk is still supported, but the exact startup consequence needs precise citation if retained.

- Important nuance:
  - `BaseConfigurationManager.LoadConfiguration` for named configs catches all exceptions except `IOException` and returns default instance without rewriting (`304-320`), unlike `ConfigurationHelper.GetXmlConfiguration`, which rewrites.
  - So `system.xml` and named configs do **not** have identical failure semantics.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- preserves well-formed XML and old disk contents after failed write,
- but still mutates in-memory `CommonConfiguration` or `_configurations` and serves `C_next` until restart.
The proposal does check live GET, so this is partly covered; for named configs it must ensure the GET endpoint exercises the in-memory cache path.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate 12.4.0 behavior likely to fail:
- After a failed POST, live in-memory state really can diverge from disk because `CommonConfiguration` and `_configurations` are updated before serialization (`195-196`, `342`). So the proposed “must continue to observe C_prev” is a good defect hypothesis, but it is not a strong expectation from existing code/tests/docs.
- For corrupted named config files on reload, code may silently instantiate defaults **without overwriting** (`LoadConfiguration`, `304-320`), whereas `system.xml` path rewrites through `ConfigurationHelper`. A unified oracle for both may be too strict/wrong.

**Overturning / Disconfirming Test**

Separate:
1. `system.xml` via `ReplaceConfiguration`
2. named config via `SaveConfiguration(key, object)`

Inject write failure after truncation and compare:
- live GET immediately after failure
- on-disk XML validity
- post-restart reload behavior

If `system.xml` resets via `ConfigurationHelper` but named config only loads defaults transiently, the combined property is too broad.

**Recommended Revision (rev 2)**

- Split into two properties:
  - `system.xml` crash/ENOSPC safety
  - named config write failure consistency
- Narrow startup claims to exact verified loader paths.
- Explicitly note different recovery semantics:
  - `ConfigurationHelper.GetXmlConfiguration` rewrites defaults
  - `BaseConfigurationManager.LoadConfiguration` merely logs and defaults.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 1
- `total`: 4
- `disposition`: **REVISE**

High value, but too broad and mixes distinct config-loading behaviors.

---

## Proposal ID: RESEARCHER-06-P02

**Code Evidence Verification**

- Strongly supported:
  - `RestoreBackupAsync` copies Config/Data/Root before validating `Database/HistoryRow.json` at `155-172`.
  - It restores DB history, purges DB, and loads entity JSON without an encompassing transaction at `183-249`.
  - `PurgeDatabase` turns `PRAGMA foreign_keys = OFF; ... ON;` in one raw SQL batch at `404-411`.
- The cited swallow claim is inaccurate:
  - `dbContext.Add(entity)` exceptions are logged and swallowed at `233-241`, yes.
  - But `entity is null` causes an `InvalidOperationException` at `228-230`; not everything is swallowed.
- The claim about startup restore path in `Program.StartServer` is correct for `--restore-archive`: `RestoreBackupAsync` is invoked before migrations and returns early with restart request at `205-211`.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- restores a logically inconsistent but superficially “all backup” state, e.g. missing some rows because `dbContext.Add` failures were swallowed, while config/data and some DB tables match backup.
A pure S_live-or-S_backup whole-state hash oracle is good, but to catch partial DB loss it must inspect enough tables, not just a few sentinel rows.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate nuance:
- Archives may intentionally omit some `Database/<Table>.json`; code logs and continues at `214-217`. A property requiring every table in current schema to be restored from archive would be too strict. Your current wording mostly avoids that, but the “entire restore commits atomically” framing should acknowledge this best-effort per-table behavior in current code.
- The foreign-key pool hygiene claim is hard to justify from source alone because `PurgeDatabase` executes one SQL batch; whether `PRAGMA foreign_keys` remains OFF across pooled connections is a runtime SQLite/provider nuance not directly proven here.

**Overturning / Disconfirming Test**

Use the sharpest deterministic case already implied by code:
- valid archive with `Config/system.xml` changed
- `manifest.Options.Database = true`
- missing `Database/HistoryRow.json`

This should mutate config before throwing at `169-172`. That is the cleanest disconfirming witness for atomicity.

**Recommended Revision (rev 2)**

- Split or prioritize:
  1. file-before-validation atomicity bug (strong, deterministic)
  2. DB purge/load partiality under corrupt table JSON
- Defer or soften the pooled `foreign_keys` subclaim unless backed by source/tests showing connection reuse semantics.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 1
- `total`: 5
- `disposition`: **KEEP**

Very consequential and source-backed. The FK-pool clause is weaker than the archive-atomicity clause.

---

## Proposal ID: RESEARCHER-06-P03

**Code Evidence Verification**

- The rollback concern is well supported:
  - `MigrateStepAsync` holds `await using (dbContext)` around the whole migration loop and calls `_jellyfinDatabaseProvider.RestoreBackupFast(...)` inside the catch before disposal (`253-255`, `309-357`).
  - `RestoreBackupFast` refuses restore if WAL cannot be retired and just logs critical + returns (`316-343`).
  - `TryRetireWriteAheadLog` checks `!File.Exists(path + "-wal")` after attempted checkpoint (`346-375`).
  - `Program.StartServer` finally calls shutdown DB prep regardless of earlier startup failure (`285-290`, remainder not shown but cited pattern is credible).
- Strong evidence for hazard.

Small caution:
- The exact migration `20250714044826_ResetJournalMode.cs` wasn’t inspected here, but that only supports WAL-mode precondition.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- restores `jellyfin.db` file bytes from backup,
- but leaves stale sidecar state or later services mutate DB again before process exits.
A good oracle should compare logical DB dump after process exit and after a second restart, not just file copy success.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate behavior:
- If no migration actually dirtied WAL before failure, then rollback refusal due to WAL presence may not imply logical divergence from `D_pre`. An oracle that treats any “Refusing to restore jellyfin.db” log as immediate violation is too strict without comparing DB contents.
- Also, if the failure occurs before any pending migration is applied, post-failure `D_pre` is already intact; rollback no-op is fine.

**Overturning / Disconfirming Test**

Use a controlled two-step pending migration batch:
1. first migration writes and records history
2. second migration throws
Then compare `.dump` before and after failed startup, especially `__EFMigrationsHistory`. If first migration remains applied, the rollback guarantee is disproved.

**Recommended Revision (rev 2)**

- Keep focus on **post-failure logical DB equality to D_pre**, not merely WAL existence/log messages.
- Require proof that at least one migration dirtied the DB before failure.
- This is stronger than generic crash durability and should stay distinct from P02.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 1
- `total`: 5
- `disposition`: **KEEP**

A strong, high-stakes property with a credible source-backed defect mechanism.

---

## Proposal ID: RESEARCHER-06-P04

**Code Evidence Verification**

- Excellent evidence:
  - `CreateUserInternalAsync` computes `max InternalId + 1` with no explicit lock/transaction at `target/Jellyfin.Server.Implementations/Users/UserManager.cs:317-330`.
  - `CreateUserAsync` checks username uniqueness then saves, also without a broader serialization mechanism at `343-363`.
  - `UserConfiguration` has unique indexes on `Username` and `NormalizedUsername`, but none on `InternalId` (`target/src/Jellyfin.Database/.../UserConfiguration.cs:50-56`).
  - `UserDataManager.GetCacheKey` uses `internalUserId + "-" + itemId` at `363-366`.
  - `GetUserDataBatch` and `SaveUserData` both use this key (`96-99`, `204-217`, `255-256`).
- This is a very plausible cross-component race.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- avoids duplicate `InternalId` by chance in a given run,
- but still has a race that only appears under tighter scheduling.
The DB duplicate query alone is insufficient; repeated or deterministically overlapped trials are needed.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate nuance:
- Two concurrent creates with distinct usernames may legitimately result in one failing due to some transient DB contention or username conflict check race; your proposal already allows partial success. Good.
- But the second part assumes `GET /Users/{bobId}/Items` necessarily exercises `_cache`. If the item is not materialized through the specific path using `GetUserDataBatch`, a no-leak observation may be inconclusive rather than passing/failing.

**Overturning / Disconfirming Test**

Best disconfirming test is direct seeding:
- create two users with same `InternalId` directly in DB,
- then write user data for one and read for the other through a path known to call `GetUserDataBatch`.
This isolates the cache-key collision from user-creation scheduling uncertainty.

**Recommended Revision (rev 2)**

- Keep as two-phase:
  1. concurrent create must not commit duplicate `InternalId`
  2. if duplicate `InternalId` exists, user-data cache isolation must fail
- Or split into creation race and cache-collision consequence.
- Strengthen trigger evidence by naming a concrete endpoint/path that invokes `GetUserDataBatch`.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 1
- `total`: 5
- `disposition`: **KEEP**

High-impact and nicely cross-component.

---

## Proposal ID: RESEARCHER-06-P05

**Code Evidence Verification**

- Very strong and mostly deterministic evidence:
  - `UserController.DeleteUser` revokes tokens and removes playlists before `_userManager.DeleteUserAsync` at `target/Jellyfin.Api/Controllers/UserController.cs:155-166`.
  - `DeleteUserAsync` then may reject last-user / last-admin deletions at `388-407`.
  - `UpdateUserPolicy` checks last-admin / last-enabled-user via `_userManager.GetUsers().Count(...)` outside any lock at `427-452`, then calls `_userManager.UpdatePolicyAsync`.
- This supports both:
  1. deterministic side effects on rejected delete
  2. possible concurrent last-admin races.

Need one caution:
- The proposal mentions SQLite `Permissions` table in the oracle; actual schema details were not inspected here, but `User.HasPermission(...)` is backed by included `Permissions` navigation in `DeleteUserAsync` and policy update code.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- preserves at least one enabled admin after concurrent operations,
- but still revokes tokens/playlists for the wrong user on a rejected delete.
The two subproperties are distinct and should not share a single pass/fail oracle.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate nuance:
- In concurrent races, both operations could fail, or one succeed and one fail; your proposal allows that, good.
- But for sequential rejected delete, if the controller returns a 500 from `_userManager.DeleteUserAsync` exception mapping rather than a clean 4xx, the side-effect bug is still real. An oracle expecting only a specific status class would be too strict.

**Overturning / Disconfirming Test**

The sharpest test is deterministic Part 1:
- sole admin with valid token and playlists
- call `DELETE /Users/{A}`
- verify user still exists but token revoked / playlists removed

This alone is enough to justify keeping the property even if concurrency race reproduction is flaky.

**Recommended Revision (rev 2)**

- Split into two properties:
  1. rejected delete must be side-effect free
  2. concurrent admin-removal operations must preserve at least one enabled admin
- The first is deterministic and much easier to check; the second may remain a separate concurrency campaign.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 2
- `total`: 6
- `disposition`: **KEEP**

One of the strongest proposals overall; especially the rejected-delete side-effect bug.

---

## Proposal ID: RESEARCHER-06-P06

**Code Evidence Verification**

- The queue-loss mechanism is accurately backed:
  - `QueueScheduledTask` enqueues if task not idle at `157-172`.
  - `OnTaskCompleted` always calls `ExecuteQueuedTasks()` at `228-233`.
  - `ExecuteQueuedTasks` drains all queued entries, deduplicates by type, and only executes those whose worker is currently `Idle`; non-idle entries are silently discarded (`242-260`).
- `CancelIfRunningAndQueue` also matches cited code at `52-59`.
- `ScheduledTaskWorker.Execute` / `ExecuteInternal` do have the asynchronous launch/state race:
  - task starts via `Task.Run(...)` (`284-287`)
  - `CurrentCancellationTokenSource` only set inside `ExecuteInternal` (`301-312`)
- `CancelIfRunning()` does call `CurrentCancellationTokenSource.Cancel()` without null-check beyond `State == Running` (`390-396`).

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- starts a follow-up run of A eventually, but only because some later unrelated trigger requeued it after the original queued run was lost.
The oracle should associate run `k+1` specifically with the queued request issued during run `k`, not any later incidental trigger.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate nuance:
- Deduplicating multiple queued requests for the same task into one follow-up run is intentional per `ExecuteQueuedTasks` (`246-248`); your proposal already notes this.
- A strict 5-second deadline may be too small for a real server task dispatcher if the task start is delayed by execution environment; better for unit harness than system-level API testing.

**Overturning / Disconfirming Test**

Use the exact 5-step minimal history from code:
- `Start(A) -> Queue(A) -> Start(B) -> Complete(B) -> Complete(A)`
If no second A run happens, the queue-loss rule is disproved. This is an excellent minimal witness.

**Recommended Revision (rev 2)**

- Keep queue-retention as the primary property.
- Split out single-instance/cancel-race into a separate property; it has different observability and weaker expectation from current code.
- For queue-retention, require no additional `Queue(A)` after the original one, so the follow-up run can be attributed.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 2
- `feasibility_of_check`: 1
- `total`: 5
- `disposition`: **KEEP**

Very strong source evidence for the lost-queued-work bug.

---

## Proposal ID: RESEARCHER-06-P07

**Code Evidence Verification**

- Most cited code is correct:
  - `StartFfMpeg` registers the job via `OnTranscodeBeginning(...)` before log creation and process start at `438-447`, then creates `logStream` at `470-476`, writes to it, attaches `Exited`, and starts process (`478-493`).
  - The file-wait loop is cancellation-sensitive at `511-514`.
  - `DeletePartialStreamFiles` retries only `IOException`; `DeleteHlsPartialStreamFiles` wraps IOExceptions in `AggregateException` at `301-319`, so retries are bypassed. This is a strong specific bug.
  - `TranscodingJob.Stop()` locks `_processLock` and catches only `InvalidOperationException` around `StandardInput.WriteLine/WaitForExit/Kill` (`296-323`).
  - `TranscodingJob.Dispose()` nulls `Process` without taking `_processLock` (`330-341`).
- These support the HLS cleanup retry bug and likely stop/exit race concern.

Some claims need caution:
- The proposal mentions `DynamicHlsController.GetLiveHlsStream` cancellation-linking details and `WaitForMinimumSegmentCount`; those were not verified in the excerpts above.
- “No phantom TranscodingJob may remain in _activeTranscodingJobs” depends on code not shown here for `OnTranscodeBeginning`, `OnTranscodeFailedToStart`, and job-table cleanup.

**Oracle Critique (Too Weak)**

A wrong implementation could still pass if it:
- kills ffmpeg process eventually,
- but leaks the job entry or leaves per-playlist request count/lock state hung.
The process oracle alone is insufficient; need follow-up seek/request liveness or job lookup.

**Oracle Critique (Too Strict / Legitimate Failure)**

Legitimate nuance:
- HLS jobs may intentionally remain alive briefly after client interaction; kill timer behavior is normal while playback is active. Your property mostly scopes to startup failure/cancel, but the oracle must distinguish “active playback” from “failed before response”.
- For `Stop()` vs `Exited` races, a thrown `InvalidOperationException` is already swallowed; requiring zero exceptions in logs without filtering expected handled cases is too strict.

**Overturning / Disconfirming Test**

The cleanest test is the HLS delete retry mismatch:
- use HLS job path
- make one segment delete throw `IOException` once
- confirm `DeletePartialStreamFiles` logs error and does **not** retry because the thrown type is `AggregateException`, leaving the file behind

This is sharper and more source-certain than the broader orphan-process claims.

**Recommended Revision (rev 2)**

- Split into:
  1. HLS partial-file deletion should retry transient IO failures even when multiple files are involved
  2. startup cancellation/failed-start cleanup of transcoding jobs/processes
  3. `Stop()`/`Dispose()` race safety
- The HLS cleanup subproperty is the strongest and easiest to falsify.

**Rubric Score (0-2 each)**

- `user_impact`: 2
- `strength_of_expectation`: 1
- `feasibility_of_check`: 1
- `total`: 4
- `disposition`: **REVISE**

Good cluster, but currently too broad; the HLS `AggregateException` retry-bypass is the strongest core.

---

## Cross-Cutting Audit & Overlooked Gaps

1. **Strong overlap / merge opportunities**
   - `RESEARCHER-03-P02` and `RESEARCHER-03-P07` overlap substantially around `ComputeSegments` clamp semantics from zero/missing duration keyframes. P07 should likely merge into P02 or be split into a pure extractor property.
   - `RESEARCHER-06-P05` really contains two distinct properties: deterministic rejected-delete side effects and concurrent last-admin survival. They should be separated because the first is much stronger and easier to validate.
   - `RESEARCHER-06-P07` also bundles three separate issues; the HLS deletion retry bug is the strongest standalone one.

2. **High-impact missed property from reviewed set**
   - The **configuration corruption asymmetry** between `system.xml` and named configs is underexploited:
     - `ConfigurationHelper.GetXmlConfiguration` rewrites defaults on parse failure (`target/Emby.Server.Implementations/AppBase/ConfigurationHelper.cs:20-57`)
     - `BaseConfigurationManager.LoadConfiguration` only logs and returns default instance for named configs (`target/Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs:304-320`)
     This creates a strong cross-component persistence/restart consistency property.

3. **Another strong missed deterministic property**
   - `TaskManager.ExecuteQueuedTasks` dropping queued tasks when an unrelated task completes is one of the clearest source-backed bugs in the set. That should be prioritized over the weaker task-cancel race aspects.

4. **Media/HLS gap**
   - A sharper HLS property not fully captured: `CreateMainPlaylist`’s `#EXTINF` durations should align with emitted `actualSegmentLengthTicks` up to tick-rounding. P01 only checks the query timeline, not the HLS-visible durations.

5. **User subsystem gap**
   - The deterministic `DELETE /Users/{id}` side effects on rejected deletion are stronger than the concurrency race and deserve explicit independent prioritization.

Overall: strongest KEEP candidates are **03-P01, 03-P04, 03-P06, 06-P02, 06-P03, 06-P05, 06-P06**, with revision/merge needed for the others.
