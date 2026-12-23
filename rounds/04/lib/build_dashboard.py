#!/usr/bin/env python3
"""
Builds the self-contained offline HTML developer review dashboard at rounds/04/index.html.

Reads each package's README.md, evidence/*, media/*, consolidation.md, and
security-manual-review.md and embeds all structured text/JSON directly into
rounds/04/index.html so it works over file:// with zero CORS or network dependencies,
while referencing actual local MP4/PNG files via relative paths.

All human evaluation fields for Developer 1 and Developer 2 are strictly blank/unanswered.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

R4_DIR = Path(__file__).resolve().parents[1]
FAULTS_DIR = R4_DIR / "faults"

PACKAGE_META: list[dict[str, Any]] = [
    {
        "dir": "FAULT-01-config-enospc-eio-divergence",
        "id": "FAULT-01",
        "merged_from": ["R2 FAULT-01", "R3 CTRL-F01"],
        "property": "PROP-30 (rev 2)",
        "category": "Data Integrity & Reliability",
        "surface": "Backend / Storage (ENOSPC + dm-flakey EIO)",
        "title": "Configuration Truncation, Live Memory/Disk Divergence & Settings Reset Under ENOSPC / EIO",
        "plain": "Saving server settings (POST /System/Configuration) mutates live in-memory CommonConfiguration before writing system.xml in place with FileMode.Create (no temp+fsync+rename). Under ENOSPC, POST returns 500 yet live GET serves the uncommitted ServerName, system.xml is truncated mid-tag, and restart silently overwrites system.xml to defaults (ServerName='') while EnsureStartupWizardIntegrity keeps IsStartupWizardCompleted=true. Under isolated dm-flakey error_writes (no prior EROFS), buffered writes return HTTP 204 and silently vanish on reboot.",
        "why_care": "Operators changing settings near disk capacity or on flaky storage get silent live/disk divergence after an explicit HTTP 500 and lose all custom system.xml settings on restart—or lose an HTTP 204 acknowledged update across reboot.",
        "expected": "Failed POST /System/Configuration leaves live GET and system.xml at the prior committed configuration across restarts; acknowledged 204 updates are durable.",
        "observed": "ENOSPC: POST=500, live GET='AgonyBox-ENOSPC-UNCOMMITTED', disk system.xml truncated (12,288 B, invalid XML), post-restart ServerName='' (wizard flag restored to true). Isolated KVM dm-flakey error_writes: POST=204, live updated, post-reboot reverted to baseline.",
        "controls": "PASS — Unconstrained container with identical 40-repository payload returned 204 and persisted 14,153 B valid XML across restart.",
        "sources": [
            "Emby.Server.Implementations/AppBase/BaseConfigurationManager.cs:159-172, 189-197",
            "Emby.Server.Implementations/Serialization/MyXmlSerializer.cs:70-76",
            "Emby.Server.Implementations/AppBase/ConfigurationHelper.cs:20-60",
            "Emby.Server.Implementations/ApplicationHost.cs:416, 436-452",
        ],
        "uncertainties": "Named configs (encoding.xml) share the same pattern in source but were not executed separately. Developers may treat crash-atomic fsync+rename as optional while still viewing pre-save memory mutation on HTTP 500 as a defect.",
        "repro_cmd": "./rounds/04/faults/FAULT-01-config-enospc-eio-divergence/reproduce",
        "extra_cmds": [
            "SCALEWAY_IP=<verified-host> ./rounds/04/faults/FAULT-01-config-enospc-eio-divergence/reproduce --with-kvm-eio"
        ],
        "has_ui": False,
    },
    {
        "dir": "FAULT-02-backup-restore-non-atomic-wipe",
        "id": "FAULT-02",
        "merged_from": ["R2 FAULT-02", "R3 CTRL-F02"],
        "property": "PROP-15 (rev 2)",
        "category": "Data Integrity & Recovery",
        "surface": "Backend / CLI (--restore-archive)",
        "title": "Non-Atomic Backup Restore Overwrites Live Config and Wipes jellyfin.db to Zero Users/Items",
        "plain": "BackupService.RestoreBackupAsync extracts Config/Data with overwrite:true before checking whether Database/HistoryRow.json exists, then runs PurgeDatabase outside a wrapping SQLite transaction before parsing Database/*.json. Missing HistoryRow.json leaves a split-brain server (backup system.xml + live DB); truncated or omitted BaseItems.json leaves 0 users and 0 items with StartupWizardCompleted=true. Missing manifest.json IS rejected safely, and a subsequent valid restore recovers 100%.",
        "why_care": "A corrupt backup zip (or crash/ENOSPC between PurgeDatabase and SaveChangesAsync on a valid archive) destroys a healthy server's configuration and wipes all users and library items.",
        "expected": "Failed --restore-archive leaves prior S_live config and database untouched (all-or-nothing).",
        "observed": "Missing HistoryRow.json -> split-brain (system.xml='BackupBox' + users=['live_admin']); truncated & omitted BaseItems.json -> 0 users, 0 BaseItems, boots 'Healthy' with StartupWizardCompleted=true.",
        "controls": "PASS (3/3) — Valid A_good.zip restored cleanly; missing manifest.json left S_live 100% untouched; subsequent valid restore on wiped state recovered 100%.",
        "sources": [
            "Jellyfin.Server.Implementations/FullSystemBackup/BackupService.cs:88-252 (L101-125 manifest, L153-157 overwrite, L166-179 HistoryRow, L204 PurgeDatabase, L246 SaveChangesAsync)",
            "src/Jellyfin.Database/Jellyfin.Database.Providers.Sqlite/SqliteDatabaseProvider.cs:394-412",
            "Jellyfin.Server/Program.cs:205-212",
        ],
        "uncertainties": "Corrupt archives require operator input, though the identical non-transactional PurgeDatabase -> SaveChangesAsync window applies if SIGKILL/ENOSPC interrupts a valid restore (not separately injected in R4).",
        "repro_cmd": "./rounds/04/faults/FAULT-02-backup-restore-non-atomic-wipe/reproduce",
        "extra_cmds": [],
        "has_ui": False,
    },
    {
        "dir": "FAULT-03-concurrent-user-internal-id-cache",
        "id": "FAULT-03",
        "merged_from": ["R2 FAULT-03", "R3 CTRL-F03"],
        "property": "PROP-17 (rev 2)",
        "category": "Data Integrity & Concurrency",
        "surface": "Backend + Web UI (Batch Library Grid)",
        "title": "Concurrent User Creation Commits Duplicate Users.InternalId, Poisoning Shared UserData Batch LRU Cache",
        "plain": "UserManager.CreateUserInternalAsync computes Max(InternalId) + 1 without a lock or unique index. Concurrent POST /Users/New commits duplicate Users.InternalId rows durably into SQLite. Because UserDataManager keys its batch LRU cache solely by internalUserId + '-' + itemId, User A's watch state leaks live into User B's batch GET /Items and Jellyfin Web library grid. SQLite UserData rows and single-item reads remain GUID-scoped; cold B-first reads are clean until A warms the cache again.",
        "why_care": "Duplicate Users.InternalId is permanent SQLite corruption that causes cross-user watch-history, played-status, and favorite leakage in shared batch views until manual database repair.",
        "expected": "Concurrent POST /Users/New assigns strictly unique Users.InternalId; User A's watch data never appears in User B's responses.",
        "observed": "8/12 concurrent users collided in SQLite (4 sharing InternalId=2). User B's warm batch GET /Items & Web UI leaked User A's Played=true, IsFavorite=true, PlaybackPositionTicks=123456789; single-item B & SQLite stayed GUID-clean; cold B-first clean, cold A-first re-contaminated B.",
        "controls": "PASS — Sequential creation of 4 users produced 0 duplicate InternalIds and clean UserData isolation.",
        "sources": [
            "Jellyfin.Server.Implementations/Users/UserManager.cs:317-335, 338-368",
            "src/Jellyfin.Database/Jellyfin.Database.Implementations/ModelConfiguration/UserConfiguration.cs:13-57",
            "Emby.Server.Implementations/Library/UserDataManager.cs:96-98, 197-260, 362-365, 368-376",
            "Jellyfin.Server.Implementations/Extensions/ServiceCollectionExtensions.cs:99-101",
        ],
        "uncertainties": "Narrowed from Round 2: cross-user leak is strictly warm process-local batch-LRU (not persisted UserData row corruption); the duplicate Users.InternalId itself IS durable across restarts.",
        "repro_cmd": "./rounds/04/faults/FAULT-03-concurrent-user-internal-id-cache/reproduce",
        "extra_cmds": [
            "./rounds/04/faults/FAULT-03-concurrent-user-internal-id-cache/reproduce --media-dir /tmp/fault03-media"
        ],
        "has_ui": True,
    },
    {
        "dir": "FAULT-04-concurrent-admin-demotion-zero-admins",
        "id": "FAULT-04",
        "merged_from": ["R2 FAULT-04"],
        "property": "PROP-21 (rev 2, Part 1)",
        "category": "Data Integrity & Concurrency",
        "surface": "Backend / Concurrency (Docker cgroup + RewindVM)",
        "title": "Concurrent Demotion of Last Two Administrators Leaves Zero Enabled Administrators",
        "plain": "UserController.UpdateUserPolicy checks whether only one administrator remains outside any lock, while UserManager.UpdatePolicyAsync locks only per userId. Concurrent demotions of the last two admins both read count==2, both return HTTP 204, and leave 0 administrators in SQLite Permissions—permanently locking both accounts out of admin actions (HTTP 403) across restarts.",
        "why_care": "Violates an explicitly coded safety guard and requires direct SQLite database surgery to recover administrative access.",
        "expected": "Concurrent demotion of the last two admins serializes so at most one succeeds ([204, 403]) and >= 1 administrator remains.",
        "observed": "Native Docker (--cpus=0.08, Attempt 1/8) AND RewindVM fork dae4e1d86d0fc325 (parent 13710827d49272ae, step 155324, schedule 3): statuses=[204, 204], enabled_admin_count=0, SQLite Permissions(Kind=0,Value=1)=0, self-repromotion=HTTP 403, persists across restart.",
        "controls": "PASS (2/2) — Serialized Docker control [204, 403] and RewindVM baseline schedule 0 [403, 204] (identical replay over 159,563 steps) both kept 1 admin.",
        "sources": [
            "Jellyfin.Api/Controllers/UserController.cs:417-456 (L427-433 unlocked count, L453 UpdatePolicyAsync)",
            "Jellyfin.Server.Implementations/Users/UserManager.cs:848-928 (L851 per-user lock), 371-416",
        ],
        "uncertainties": "Simultaneous admin demotions are rare on idle servers, though automated provisioning or concurrent admin edits under load can hit the window (native Docker hit on Attempt 1). DeleteUserAsync shares the same per-user lock pattern (untested).",
        "repro_cmd": "./rounds/04/faults/FAULT-04-concurrent-admin-demotion-zero-admins/reproduce --mode local-cgroup",
        "extra_cmds": [
            "SCALEWAY_IP=<verified-host> ./rounds/04/faults/FAULT-04-concurrent-admin-demotion-zero-admins/reproduce --mode rewindvm"
        ],
        "has_ui": False,
    },
    {
        "dir": "FAULT-05-hls-enospc-zero-byte-poisoning",
        "id": "FAULT-05",
        "merged_from": ["R2 FAULT-05", "R3 CTRL-F05"],
        "property": "PROP-31 (rev 2)",
        "category": "Reliability & Media Streaming",
        "surface": "Backend / HLS Transcoding",
        "title": "Transient ENOSPC on /cache/transcodes Serves HTTP 200 Zero-Byte / Truncated HLS Segments & Breaks Passive Cleanup",
        "plain": "When /cache/transcodes hits ENOSPC, FFmpeg creates a 0-byte (or partial ~36 KiB) .ts file and crashes. DynamicHlsController returns HTTP 200 with 0 bytes (or the truncated file) without checking FFmpeg exit code or file size. Retrying after space returns—even after waiting 70s—still serves 0 bytes because PingTimer short-circuits on job.HasExited and never starts the 60s kill timer. Explicit DELETE /Videos/ActiveEncodings DOES clean up and recover the same PlaySessionId.",
        "why_care": "RAM/tmpfs transcode caches that briefly fill up stall HLS players with '200 OK' empty/truncated segments and leak failed transcode artifacts passively until explicit teardown or restart.",
        "expected": "HLS segment failure under ENOSPC returns non-2xx, removes 0-byte/truncated output, and recovers automatically once space is restored.",
        "observed": "0 B free -> HTTP 200 / 0 B; immediate & 70s passive retries -> HTTP 200 / 0 B; 36 KiB free -> HTTP 200 / 36,864 B (~74% truncated vs 139,496 B clean).",
        "controls": "PASS (2/2) — Clean transcode returned 139,496 B valid H.264/AAC TS; explicit DELETE /Videos/ActiveEncodings (204) recovered the SAME PlaySessionId to 139,496 B valid TS (ffprobe valid=True).",
        "sources": [
            "Jellyfin.Api/Controllers/DynamicHlsController.cs:1435-1542 (L1469-1474 File.Exists), 1922-2011",
            "MediaBrowser.MediaEncoding/Transcoding/TranscodeManager.cs:145-172 (L147-151 PingTimer HasExited short-circuit), 195-280, 369-534, 611-661",
            "Jellyfin.Api/Controllers/HlsSegmentController.cs:104-114",
        ],
        "uncertainties": "Explicit DELETE /Videos/ActiveEncodings or rotating PlaySessionId recovers cleanly; passive clients/caches stay stuck. MPEG-TS ffprobe decodes leading frames of the 36,864 B truncated file (rc=0) even though ~74% of the segment is missing.",
        "repro_cmd": "./rounds/04/faults/FAULT-05-hls-enospc-zero-byte-poisoning/reproduce",
        "extra_cmds": [
            "./rounds/04/faults/FAULT-05-hls-enospc-zero-byte-poisoning/reproduce --skip-passive-wait"
        ],
        "has_ui": False,
    },
    {
        "dir": "FAULT-07-rejected-admin-delete-side-effects",
        "id": "FAULT-07",
        "merged_from": ["R2 FAULT-07", "R3 FAULT-R3-04", "R3 CTRL-F07"],
        "property": "PROP-03 (rev 2)",
        "category": "Functional Correctness & Data Integrity",
        "surface": "Backend + Shipped Web UI (#/dashboard/users)",
        "title": "Rejected Sole-Admin Delete (Exposed in Shipped Web UI) Revokes Active Token, Ejects Session & Deletes Private Playlists",
        "plain": "UserController.DeleteUser revokes all user tokens and removes playlists BEFORE UserManager.DeleteUserAsync enforces the sole-user (HTTP 500) and sole-admin (HTTP 400) guards. Moreover, Jellyfin's shipped Users dashboard exposes an active Delete menu option on the sole admin card, so 3 clicks reject the delete while ejecting the admin to #/login (401) and permanently deleting their private playlists in SQLite.",
        "why_care": "100% deterministic destructive side effects (irreversible private playlist deletion + forced logout) on a rejected request directly clickable in the shipped admin dashboard.",
        "expected": "Rejected DELETE /Users/{soleAdminId} performs zero destructive side effects: token remains 200 and private playlists stay intact.",
        "observed": "userCount==1: DELETE=500, token=401, private playlist deleted in SQLite (404 after re-login). adminCount==1,userCount==2 + Web UI: active Delete on admin card -> DELETE=400 -> token=401 -> Chrome ejected to #/login -> private playlist deleted in SQLite (404 after re-login).",
        "controls": "PASS — adminCount==2 deleting expendable admin2 returned 204 while admin1 stayed 200.",
        "sources": [
            "Jellyfin.Api/Controllers/UserController.cs:155-167 (L163-164 side effects before L165 DeleteUserAsync)",
            "Jellyfin.Server.Implementations/Users/UserManager.cs:371-416 (L387-394 HTTP 500, L396-406 HTTP 400)",
            "Emby.Server.Implementations/Playlists/PlaylistManager.cs:567-596",
        ],
        "uncertainties": "Underlying media files are preserved (DeleteFileLocation=false). Shared-playlist ownership transfer (PlaylistManager.cs:572-578) is confirmed in source but had an empirical measurement gap in R3 CTRL-F07-2; empirical claims here are scoped to private playlists and token revocation.",
        "repro_cmd": "./rounds/04/faults/FAULT-07-rejected-admin-delete-side-effects/reproduce",
        "extra_cmds": [
            "./rounds/04/faults/FAULT-07-rejected-admin-delete-side-effects/reproduce --media-dir /tmp/fault07-media"
        ],
        "has_ui": True,
    },
    {
        "dir": "FAULT-08-login-lockout-counter-and-admin-disable",
        "id": "FAULT-08",
        "merged_from": ["R2 FAULT-08"],
        "property": "PROP-21 (rev 2, Part 2)",
        "category": "Functional Correctness & Policy (Partially Disputed)",
        "surface": "Backend + Web UI (#/login)",
        "title": "Failed-Login Lockout Double-Increments InvalidLoginAttemptCount (2 -> 4) and Disables Sole Administrator",
        "plain": "When LoginAttemptsBeforeLockout is configured (or set to 0, which UpdatePolicyAsync silently maps to 3), UserManager.AuthenticateUser persists the incremented count via SaveChangesAsync() upon lockout AND unconditionally runs ExecuteUpdateAsync(+1), recording 3 wrong passwords as 4 (2 -> 4). It also sets IsDisabled=true on the sole administrator (contradicting UpdateUserPolicy's 'Administrators cannot be disabled'), rejecting even the correct password (403) and invalidating pre-existing active admin tokens (401).",
        "why_care": "The counter double-increment (2 -> 4) is an unambiguous accounting bug. Disabling the sole admin (and mapping 0 -> 3) locks out even an active admin tab with 3 unauthenticated requests; developers should adjudicate whether admin lockout is intended brute-force hardening or a DoS footgun.",
        "expected": "(1) 3 failed logins record InvalidLoginAttemptCount == 3 (never 4); (2) Policy adjudication on whether lockout should disable the sole administrator.",
        "observed": "threshold=3: counts=[1, 2, 4], IsDisabled=True, enabled_admins=[], attempt 4 with correct password=403 (toast: 'contact your server administrator'), pre-existing admin token=401. threshold=0 silently stored 3 and locked out with count=4.",
        "controls": "PASS — Untouched default sole admin (LoginAttemptsBeforeLockout=null) survived 5 wrong passwords (counts=[1,2,3,4,5], IsDisabled=False) and logged in with correct password (200).",
        "sources": [
            "Jellyfin.Server.Implementations/Users/UserManager.cs:678-707 (L680/685-687 SaveChangesAsync + L696-699 ExecuteUpdateAsync double-increment), 848-928 (L863-868 0=>3)",
            "Jellyfin.Api/Controllers/UserController.cs:436-451 ('Administrators cannot be disabled')",
        ],
        "uncertainties": "Two separable issues: (1) double-increment 2 -> 4 is unambiguously a bug; (2) disabling administrators on lockout is a disputed security-vs-availability policy call (defaults to disabled on fresh installs).",
        "repro_cmd": "./rounds/04/faults/FAULT-08-login-lockout-counter-and-admin-disable/reproduce",
        "extra_cmds": [
            "./rounds/04/faults/FAULT-08-login-lockout-counter-and-admin-disable/reproduce --media-dir /tmp/fault08-media"
        ],
        "has_ui": True,
    },
    {
        "dir": "FAULT-R3-01-shared-playlist-visibility-reorder",
        "id": "FAULT-R3-01",
        "merged_from": ["R3 FAULT-R3-01"],
        "property": "PROP-24 (rev 2)",
        "category": "Functional Correctness",
        "surface": "Backend + Web UI (Playlist Drag-and-Drop)",
        "title": "Shared Playlist Visibility-Filtered Forward Reordering Returns HTTP 204 While Misplacing Item & Snapping Back on Reload",
        "plain": "When a shared playlist contains an item hidden from an editor via BlockedTags/parental visibility (e.g., [V1, H1, V2, V3], editor sees [V1, V2, V3]), dragging V1 forward (0 -> 1) returns HTTP 204 and optimistically reorders the DOM to [V2, V1, V3], yet PlaylistManager.MoveItemAsync selects V1 itself as predecessor before removing it—persisting [H1, V1, V2, V3] so the UI snaps back to [V1, V2, V3] on reload. Move-to-end (0 -> 2 on [V1, V2, H1, V3]) compares visible index 2 against full length 3 and persists [V2, H1, V1, V3] (editor sees [V2, V1, V3]).",
        "why_care": "Collaborators on shared playlists with parental/tag filters see drag-and-drop silently accepted (204) only for items to snap back or jump to the wrong position on refresh.",
        "expected": "Forward 0 -> 1 yields editor [V2, V1, V3]; move-to-end 0 -> 2 yields editor [V2, V3, V1], persisting across reload & restart.",
        "observed": "0 -> 1: HTTP 204, Chrome optimistic [V2, V1, V3] snapped back to [V1, V2, V3] on reload (owner [H1, V1, V2, V3]); 0 -> 2: HTTP 204, owner [V2, H1, V1, V3], editor [V2, V1, V3]. Identical after cold restart.",
        "controls": "PASS (2/2) — All-visible [V1,V2,V3] 0 -> 1 persisted [V2,V1,V3]; reverse move V3 (2 -> 0) with hidden H1 persisted [V3,V1,V2].",
        "sources": [
            "Emby.Server.Implementations/Playlists/PlaylistManager.cs:304-312, 314-361 (L323 IsVisible, L333-336 predecessor before removal, L349 visible index vs full Count)",
            "Jellyfin.Api/Controllers/PlaylistsController.cs:408-435, 508-568",
            "MediaBrowser.Controller/Playlists/Playlist.cs:159-162, 234-258",
        ],
        "uncertainties": "Order-only defect (zero item loss; hidden subsequence preserved). Requires parental/tag visibility hiding (BaseItem.IsVisible), not EnabledFolders alone. Distinct from duplicate-occurrence entryId GUID matching.",
        "repro_cmd": "./rounds/04/faults/FAULT-R3-01-shared-playlist-visibility-reorder/reproduce",
        "extra_cmds": [
            "./rounds/04/faults/FAULT-R3-01-shared-playlist-visibility-reorder/reproduce --media-dir /tmp/fault-r3-01-media"
        ],
        "has_ui": True,
    },
    {
        "dir": "FAULT-R3-02-multiversion-continue-watching-stale-tile",
        "id": "FAULT-R3-02",
        "merged_from": ["R3 FAULT-R3-02"],
        "property": "PROP-07 (rev 2)",
        "category": "Functional Correctness",
        "surface": "Backend SQL + Web UI (Home Continue Watching)",
        "title": "Completed Alternate Version Leaves Multi-Version Movie Stuck in Continue Watching With Played Checkmark",
        "plain": "For a merged multi-version movie (Solaris_UHD + Solaris_HD), if the primary version has partial progress (t1) and the user finishes watching the alternate version (Played=true, 0 ticks at t2 > t1), DTO aggregation marks the movie Played=true / 0 ticks, yet the Continue Watching SQL query excludes completed siblings (PlaybackPositionTicks == 0) from inProgressIds. The primary stays stuck in Home Screen Continue Watching across reloads and cold restarts with a Played checkmark and zero progress bar.",
        "why_care": "Users switching between 4K and 1080p versions see finished movies stuck indefinitely in Continue Watching displaying a contradictory 'Played' checkmark with no progress bar.",
        "expected": "Completing a merged alternate version clears the primary movie from /Items/Resume and Home Screen Continue Watching (matching single-version movies and DTO Played=true state).",
        "observed": "Solaris_UHD remained in /Items/Resume=['Solaris_UHD'] across reloads & cold server restart, rendering in Home Continue Watching with hasPlayedCheckmark=True and hasProgressBar=False.",
        "controls": "PASS (3/3) — ControlMovie_Single vanished cleanly; direct primary completion cleared /Items/Resume to []; single and batch DTOs both agreed Played=True / 0 ticks (disproving original DTO-omission hypothesis).",
        "sources": [
            "Jellyfin.Server.Implementations/Item/BaseItemRepository.TranslateQuery.cs:554-615 (L560-561 inProgress, L590-594 false comment, L595-606 inProgressIds exclusion)",
            "Emby.Server.Implementations/Library/UserDataManager.cs:269-356 (L339-349), 406-425",
            "MediaBrowser.Controller/Library/VersionResumeData.cs:23-39",
        ],
        "uncertainties": "Recoverable by manually marking the primary version watched. Fix policy (exclude completed siblings in Resume SQL vs change DTO Played aggregation) is a product decision; the contradictory stale tile itself is unambiguous.",
        "repro_cmd": "./rounds/04/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/reproduce",
        "extra_cmds": [
            "./rounds/04/faults/FAULT-R3-02-multiversion-continue-watching-stale-tile/reproduce --media-dir /tmp/fault-r3-02-media"
        ],
        "has_ui": True,
    },
    {
        "dir": "FAULT-R3-03-boxset-displayorder-silent-reset",
        "id": "FAULT-R3-03",
        "merged_from": ["R3 FAULT-R3-03"],
        "property": "PROP-11 (rev 2, emergent)",
        "category": "Functional Correctness & Metadata",
        "surface": "Backend + Web UI (Collection Order & Edit Metadata)",
        "title": "Adding Items to BoxSet Silently Overwrites Custom DisplayOrder Back to PremiereDate",
        "plain": "BoxSet() initializes DisplayOrder = 'PremiereDate' (non-empty). When MetadataService.RefreshWithProviders runs BoxSetXmlProvider (e.g., on AddToCollectionAsync when external TMDB is unreachable / requiresRefresh is true), temp.Item = CreateNew() already holds 'PremiereDate', causing MergeDisplayOrder(..., replaceData: false) to ignore both collection.xml and DB DisplayOrder ('SortName'/'Default'), and then shouldReplace=true overwrites the collection back to 'PremiereDate' in SQLite, collection.xml, and the Web UI.",
        "why_care": "Users curating collections in alphabetical (SortName) or custom (Default) order on offline/LAN servers (or whenever BoxSet metadata refresh triggers) silently lose their display order whenever an item is added.",
        "expected": "Adding an item to a BoxSet preserves custom DisplayOrder ('SortName' / 'Default') in SQLite, collection.xml, and Web UI across restarts.",
        "observed": "Box_SortName_Add reset 'SortName' -> 'PremiereDate' (in DB, collection.xml, post-restart API, and Chrome UI flipping [Alpha, Zeta] -> [Zeta, Middle, Alpha] with Edit Metadata showing 'Release date'); Box_Default_Add reset 'Default' -> 'PremiereDate'.",
        "controls": "PASS (2/2) — Untouched no-add BoxSet retained 'SortName' across cold restart; PROP-11 single-call duplicate ids=Alpha,Middle,Middle,Zeta stored only 3 distinct SQLite LinkedChildren rows.",
        "sources": [
            "MediaBrowser.Controller/Entities/Movies/BoxSet.cs:24-27 (constructor default 'PremiereDate'), 117-129",
            "MediaBrowser.Providers/Manager/MetadataService.cs:654-666, 788-796, 847, 897-917, 1354, 1472-1484",
            "Emby.Server.Implementations/Collections/CollectionManager.cs:227-283 (L275-276 QueueRefresh)",
            "MediaBrowser.LocalMetadata/Savers/BaseXmlSaver.cs:271-274 (confirms <DisplayOrder> IS written)",
            "Jellyfin.Server.Implementations/Item/ItemPersistenceService.cs:604-613 (SQLite dedup barrier)",
        ],
        "uncertainties": "CRITICAL ROUND 4 PRECONDITION DISCOVERY: On online servers where TMDB returns cleanly on initial BoxSet creation, AddToCollectionAsync's Default refresh skips providers (requiresRefresh=false) and preserves SortName; when TMDB is unreachable (air-gapped/offline LAN or blocked host) or whenever BoxSetXmlProvider runs inside RefreshWithProviders, DisplayOrder is deterministically clobbered to PremiereDate.",
        "repro_cmd": "./rounds/04/faults/FAULT-R3-03-boxset-displayorder-silent-reset/reproduce",
        "extra_cmds": [
            "./rounds/04/faults/FAULT-R3-03-boxset-displayorder-silent-reset/reproduce --media-dir /tmp/fault-r3-03-media"
        ],
        "has_ui": True,
    },
]

SECURITY_ITEMS: list[dict[str, str]] = [
    {
        "id": "FAULT-06",
        "property": "PROP-01",
        "severity": "High (Security & Availability)",
        "title": "Cross-User Session Termination via Shared or Forged DeviceId Header",
        "summary": "Any authenticated non-admin user calling POST /Sessions/Logout with another user's DeviceId header terminates the victim's live playback session because SessionManager.Logout(Device) filters solely by DeviceId without checking UserId.",
        "source": "Emby.Server.Implementations/Session/SessionManager.cs:478-482, 1836-1859",
        "report": "../../faults/FAULT-06-cross-user-session-termination-shared-device-id.md",
    },
    {
        "id": "FAULT-09",
        "property": "PROP-29",
        "severity": "High (Authorization Bypass)",
        "title": "WebSocket ScheduledTasksInfoStart Bypasses Admin-Only RequiresElevation Policy",
        "summary": "Non-admin user receiving HTTP 403 on GET /ScheduledTasks can open /socket?ApiKey=<token>, send ScheduledTasksInfoStart, and receive ScheduledTasksInfo frames leaking all 18 admin-only scheduled tasks.",
        "source": "Jellyfin.Api/Controllers/ScheduledTasksController.cs:16 vs Jellyfin.Api/WebSocketListeners/ScheduledTasksWebSocketListener.cs:15-89",
        "report": "../../faults/FAULT-09-websocket-scheduled-tasks-admin-auth-bypass.md",
    },
    {
        "id": "FAULT-10",
        "property": "PROP-19",
        "severity": "High (Security & Concurrency)",
        "title": "QuickConnect Secret Replay Across Devices & Concurrent Multi-User Authorize Race",
        "summary": "(a) Redeemed QuickConnect secret remains replayable from a different device for up to 10 min; (b) lock-free check-then-act across await AuthenticateDirect allows 2 concurrent multi-user Authorize calls to both return 200 true (last-writer-wins).",
        "source": "Emby.Server.Implementations/QuickConnect/QuickConnectManager.cs:136-169, 173-184",
        "report": "../../faults/FAULT-10-quickconnect-secret-replay-and-concurrent-authorize-race.md",
    },
    {
        "id": "FAULT-11",
        "property": "PROP-20",
        "severity": "Medium-High (Access-Control Parity)",
        "title": "QuickConnect Mints Dormant AccessToken for Disabled User That Activates on Re-Enablement",
        "summary": "QuickConnect calls AuthenticateDirect (skipping UserManager.AuthenticateUser) and mints a persisted Device row / dormant AccessToken for a disabled user (blocked on password login with 403) that silently activates (200) upon re-enablement.",
        "source": "Emby.Server.Implementations/Session/SessionManager.cs:1711-1782",
        "report": "../../faults/FAULT-11-quickconnect-disabled-user-dormant-token.md",
    },
    {
        "id": "FAULT-12",
        "property": "PROP-22",
        "severity": "High (Credential Invalidation)",
        "title": "Admin Password Reset (ResetPassword: true) Leaves Pre-Existing User Access Tokens Live",
        "summary": "POST /Users/Password with ResetPassword:true invalidates the old password (401) without calling RevokeUserTokens, leaving all pre-existing tokens live (200), unlike the normal password-change branch 17 lines later.",
        "source": "Jellyfin.Api/Controllers/UserController.cs:274-319 (L291-294 vs L311-315)",
        "report": "../../faults/FAULT-12-admin-password-reset-leaves-tokens-live.md",
    },
]

DISPROVED_ITEMS: list[dict[str, str]] = [
    {"id": "PROP-07 (DTO parity)", "status": "Disproved", "detail": "Single and batch DTO reads both apply VersionResumeData.ApplyTo consistently before and after restart (re-verified inside FAULT-R3-02)."},
    {"id": "PROP-11 (SQLite duplicates)", "status": "Disproved (SQLite)", "detail": "ItemPersistenceService.cs:604-613 deduplicates non-Playlist LinkedChildren before SQLite write (re-verified inside FAULT-R3-03); CollectionManager still builds in-memory/event duplicates."},
    {"id": "PROP-06 (Trickplay pruning)", "status": "Disproved (5 arms)", "detail": "TrickplayManager.cs:141-176 checks both local and media paths per width/grid; mid-migration rows preserved under SaveTrickplayWithMedia=false."},
    {"id": "PROP-10 (Backup active scan)", "status": "Disproved (entry check)", "detail": "BackupService.cs:270-276 fails fast (HTTP 500, zero partial ZIP) when a scan is already running; post-entry TOCTOU untested."},
    {"id": "PROP-13 (Branding splash)", "status": "Disproved (disk XML)", "detail": "Literal route /System/Configuration/Branding (both casings) preserves SplashscreenLocation verbatim in branding.xml."},
    {"id": "CTRL-F07-2 (Shared playlist owner)", "status": "Measurement Gap", "detail": "PlaylistManager.cs:572-578 transfers ownership in source, but R3's BaseItems.Data JSON probe did not capture XML OwnerUserId; FAULT-07 claims are scoped strictly to private playlists & tokens."},
    {"id": "PROP-02 / 16 / 28 / 32", "status": "Deferred (R3)", "detail": "Source-audited in Round 3 but unexecuted within R3 VM budget; no new fault discovery performed in Round 4."},
]


def load_package_payloads() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for meta in PACKAGE_META:
        pdir = FAULTS_DIR / meta["dir"]
        ev_dir = pdir / "evidence"
        med_dir = pdir / "media"

        evidence_files: list[dict[str, str]] = []
        if ev_dir.exists():
            for f in sorted(ev_dir.iterdir()):
                if f.is_file():
                    content = f.read_text(encoding="utf-8", errors="replace")
                    if len(content) > 18000:
                        content = content[:18000] + "\n... [truncated in inline viewer; inspect full file in evidence/]"
                    evidence_files.append({
                        "name": f.name,
                        "rel": f"faults/{meta['dir']}/evidence/{f.name}",
                        "content": content,
                    })

        videos: list[dict[str, str]] = []
        images: list[dict[str, str]] = []
        if med_dir.exists():
            for f in sorted(med_dir.iterdir()):
                if not f.is_file():
                    continue
                rel = f"faults/{meta['dir']}/media/{f.name}"
                if f.suffix.lower() == ".mp4":
                    videos.append({"name": f.name, "rel": rel, "size_kb": f"{f.stat().st_size / 1024:.1f} KB"})
                elif f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                    images.append({"name": f.name, "rel": rel})

        readme_text = (pdir / "README.md").read_text(encoding="utf-8") if (pdir / "README.md").exists() else ""
        rec = dict(meta)
        rec["readme_rel"] = f"faults/{meta['dir']}/README.md"
        rec["review_rel"] = f"faults/{meta['dir']}/review.md"
        rec["evidence_files"] = evidence_files
        rec["videos"] = videos
        rec["images"] = images
        rec["readme_len"] = len(readme_text)
        records.append(rec)
    return records


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jellyfin 12.4.0 — Round 4 Developer Evidence &amp; Review Dashboard</title>
<style>
  :root {
    --bg: #f6f7f9;
    --surface: #ffffff;
    --surface-2: #f0f2f6;
    --border: #d9dee7;
    --text: #161b22;
    --muted: #57606a;
    --accent: #0969da;
    --accent-soft: #ddf4ff;
    --ok: #1a7f37;
    --ok-bg: #dafbe1;
    --warn: #9a6700;
    --warn-bg: #fff8c5;
    --danger: #cf222e;
    --danger-bg: #ffebe9;
    --code-bg: #161b22;
    --code-fg: #e6edf3;
    --radius: 10px;
    --shadow: 0 1px 3px rgba(16,24,40,0.06), 0 1px 2px rgba(16,24,40,0.04);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }
  header {
    background: #10151c;
    color: #f0f6fc;
    padding: 18px 28px;
    border-bottom: 1px solid #2b333d;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  header h1 { margin: 0; font-size: 1.22rem; font-weight: 650; letter-spacing: -0.01em; }
  header .meta { font-size: 0.84rem; color: #9ea7b3; margin-top: 2px; }
  header code { background: #212832; color: #79c0ff; padding: 2px 6px; border-radius: 5px; font-size: 0.8rem; }
  .top-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .btn {
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    padding: 7px 12px;
    border-radius: 7px;
    font-size: 0.84rem;
    font-weight: 550;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    text-decoration: none;
  }
  .btn:hover { background: var(--surface-2); }
  .btn-dark { background: #212832; color: #f0f6fc; border-color: #363f4b; }
  .btn-dark:hover { background: #2d3643; }
  .btn-primary { background: var(--accent); color: #fff; border-color: var(--accent); }
  .btn-primary:hover { background: #0757b8; }
  .layout {
    display: grid;
    grid-template-columns: 310px 1fr;
    min-height: calc(100vh - 74px);
  }
  aside {
    background: var(--surface);
    border-right: 1px solid var(--border);
    padding: 14px;
    overflow-y: auto;
  }
  .nav-tabs { display: flex; gap: 6px; margin-bottom: 12px; }
  .nav-tab {
    flex: 1;
    padding: 7px 6px;
    font-size: 0.78rem;
    font-weight: 600;
    text-align: center;
    border: 1px solid var(--border);
    background: var(--surface-2);
    border-radius: 7px;
    cursor: pointer;
    color: var(--muted);
  }
  .nav-tab.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .search-box {
    width: 100%;
    padding: 8px 10px;
    border: 1px solid var(--border);
    border-radius: 7px;
    font-size: 0.86rem;
    margin-bottom: 10px;
  }
  .fault-item {
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 11px;
    margin-bottom: 8px;
    cursor: pointer;
    background: var(--surface);
    transition: border-color 0.12s, background 0.12s;
  }
  .fault-item:hover { background: #f8fafc; border-color: #b8c2d0; }
  .fault-item.active { border-color: var(--accent); background: #f0f7ff; box-shadow: inset 3px 0 0 var(--accent); }
  .fault-item .row1 { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
  .fault-id { font-weight: 700; font-size: 0.88rem; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .fault-title { font-size: 0.81rem; color: var(--muted); margin-top: 4px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .pills { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
  .pill {
    display: inline-block;
    font-size: 0.7rem;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 99px;
    background: var(--surface-2);
    color: var(--muted);
  }
  .pill-ui { background: var(--accent-soft); color: var(--accent); }
  .pill-ok { background: var(--ok-bg); color: var(--ok); }
  .pill-warn { background: var(--warn-bg); color: var(--warn); }
  .pill-danger { background: var(--danger-bg); color: var(--danger); }

  main { padding: 24px 30px 60px; max-width: 1180px; width: 100%; }
  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 20px 22px;
    margin-bottom: 18px;
    box-shadow: var(--shadow);
  }
  .card h2 { margin: 0 0 10px; font-size: 1.08rem; letter-spacing: -0.01em; }
  .card h3 { margin: 14px 0 6px; font-size: 0.94rem; color: var(--text); }
  .detail-header { margin-bottom: 16px; }
  .detail-header h2 { margin: 6px 0 6px; font-size: 1.35rem; line-height: 1.28; }
  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  .callout {
    border-radius: 8px;
    padding: 12px 14px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    font-size: 0.9rem;
  }
  .callout.expected { background: #f2fbf5; border-color: #b6e3c2; }
  .callout.observed { background: #fff5f5; border-color: #f4c1c5; }
  .callout.control { background: #f0f7ff; border-color: #b6d8ff; }
  .callout strong { display: block; font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 4px; }
  .cmd-box {
    background: var(--code-bg);
    color: var(--code-fg);
    border-radius: 8px;
    padding: 11px 14px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.84rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 8px;
    overflow-x: auto;
  }
  .cmd-box code { white-space: pre-wrap; word-break: break-all; }
  .video-wrap video {
    width: 100%;
    max-height: 520px;
    border-radius: 8px;
    background: #000;
    border: 1px solid var(--border);
  }
  .thumbs { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 12px; }
  .thumb {
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
    background: #111;
    cursor: pointer;
  }
  .thumb img { width: 100%; display: block; aspect-ratio: 16/9; object-fit: cover; }
  .thumb .cap { background: var(--surface); padding: 6px 8px; font-size: 0.76rem; color: var(--muted); font-family: ui-monospace, monospace; }
  pre.ev-pre {
    background: #0d1117;
    color: #e6edf3;
    padding: 14px;
    border-radius: 8px;
    overflow: auto;
    max-height: 360px;
    font-size: 0.79rem;
    line-height: 1.45;
  }
  details.ev-details { border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; margin-bottom: 8px; background: #fafbfc; }
  details.ev-details summary { cursor: pointer; font-weight: 600; font-size: 0.86rem; font-family: ui-monospace, monospace; }
  ul.src-list { margin: 6px 0 0; padding-left: 18px; font-family: ui-monospace, monospace; font-size: 0.82rem; color: #24292f; }
  ul.src-list li { margin-bottom: 4px; }

  /* Independent Review Forms */
  .review-header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 12px; }
  .dev-tabs { display: flex; gap: 8px; }
  .dev-tab {
    padding: 7px 14px;
    border: 1px solid var(--border);
    border-radius: 7px;
    background: var(--surface-2);
    font-weight: 600;
    font-size: 0.84rem;
    cursor: pointer;
  }
  .dev-tab.active { background: #10151c; color: #fff; border-color: #10151c; }
  .form-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; }
  .field { display: flex; flex-direction: column; gap: 5px; }
  .field.full { grid-column: 1 / -1; }
  .field label { font-size: 0.82rem; font-weight: 650; color: var(--text); }
  .field select, .field input, .field textarea {
    width: 100%;
    padding: 8px 10px;
    border: 1px solid var(--border);
    border-radius: 7px;
    font-size: 0.88rem;
    font-family: inherit;
    background: #fff;
    color: var(--text);
  }
  .field textarea { min-height: 92px; resize: vertical; }
  .blind-notice {
    font-size: 0.82rem;
    color: var(--warn);
    background: var(--warn-bg);
    border: 1px solid #f0d77d;
    border-radius: 7px;
    padding: 8px 12px;
    margin-bottom: 12px;
  }
  table.clean { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
  table.clean th, table.clean td { border-bottom: 1px solid var(--border); padding: 9px 10px; text-align: left; vertical-align: top; }
  table.clean th { background: var(--surface-2); font-weight: 650; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.03em; color: var(--muted); }
  .lightbox {
    position: fixed; inset: 0; background: rgba(0,0,0,0.85);
    display: none; align-items: center; justify-content: center; z-index: 9999; padding: 24px;
  }
  .lightbox.open { display: flex; }
  .lightbox img { max-width: 96vw; max-height: 92vh; border-radius: 8px; box-shadow: 0 12px 40px rgba(0,0,0,0.5); }
  @media (max-width: 960px) {
    .layout { grid-template-columns: 1fr; }
    aside { border-right: none; border-bottom: 1px solid var(--border); }
    .grid-2, .form-grid { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>

<header>
  <div>
    <h1>Jellyfin 12.4.0 — Round 4 Evidence &amp; Developer Triage Dashboard</h1>
    <div class="meta">
      Target <code>v12.4</code> (<code>83d0d0e7</code>) ·
      <code>10</code> Consolidated Functional / Integrity / Reliability Packages ·
      <code>5</code> Security Reports Separated for Manual Review ·
      All Human Evaluation Fields Unanswered
    </div>
  </div>
  <div class="top-actions">
    <button class="btn btn-dark" onclick="exportReviews('dev1')">Export Dev 1 (MD)</button>
    <button class="btn btn-dark" onclick="exportReviews('dev2')">Export Dev 2 (MD)</button>
    <button class="btn btn-dark" onclick="exportReviews('json')">Export All (JSON)</button>
  </div>
</header>

<div class="layout">
  <aside>
    <div class="nav-tabs">
      <button class="nav-tab active" id="tab-functional" onclick="setSection('functional')">In-Scope (10)</button>
      <button class="nav-tab" id="tab-security" onclick="setSection('security')">Security (5)</button>
      <button class="nav-tab" id="tab-disproved" onclick="setSection('disproved')">Disproved</button>
    </div>
    <input type="text" class="search-box" id="searchBox" placeholder="Filter by ID, property, keyword..." oninput="renderSidebar()">
    <div id="sidebarList"></div>
  </aside>

  <main id="mainPane"></main>
</div>

<div class="lightbox" id="lightbox" onclick="this.classList.remove('open')">
  <img id="lightboxImg" src="" alt="Evidence screenshot">
</div>

<script>
const PACKAGES = __PACKAGES_JSON__;
const SECURITY = __SECURITY_JSON__;
const DISPROVED = __DISPROVED_JSON__;
const STORAGE_KEY = "jf124_r4_developer_reviews_v1";

let currentSection = "functional";
let selectedId = PACKAGES[0].id;
let activeDev = "dev1";

function loadStore() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}") || {};
  } catch {
    return {};
  }
}

function saveField(faultId, devKey, field, value) {
  const store = loadStore();
  if (!store[faultId]) store[faultId] = { dev1: {}, dev2: {} };
  if (!store[faultId][devKey]) store[faultId][devKey] = {};
  store[faultId][devKey][field] = value;
  localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
  renderSidebar();
}

function clearForm(faultId, devKey) {
  if (!confirm(`Clear all ${devKey === 'dev1' ? 'Developer 1' : 'Developer 2'} answers for ${faultId}?`)) return;
  const store = loadStore();
  if (store[faultId] && store[faultId][devKey]) {
    store[faultId][devKey] = {};
    localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
  }
  renderMain();
  renderSidebar();
}

function devProgressCount(faultId, devKey) {
  const store = loadStore();
  const obj = (store[faultId] && store[faultId][devKey]) || {};
  const keys = ["reproduced", "justified", "defect", "severity", "worthFixing", "regressionTest", "evalTime", "comments"];
  return keys.filter(k => (obj[k] || "").toString().trim() !== "").length;
}

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function copyText(text, btn) {
  navigator.clipboard?.writeText(text).then(() => {
    const old = btn.textContent;
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = old; }, 1400);
  }).catch(() => {
    window.prompt("Copy reproduction command:", text);
  });
}

function openLightbox(src) {
  document.getElementById("lightboxImg").src = src;
  document.getElementById("lightbox").classList.add("open");
}

function setSection(sec) {
  currentSection = sec;
  document.querySelectorAll(".nav-tab").forEach(t => t.classList.remove("active"));
  document.getElementById("tab-" + sec).classList.add("active");
  renderSidebar();
  renderMain();
}

function selectPackage(id) {
  selectedId = id;
  currentSection = "functional";
  document.querySelectorAll(".nav-tab").forEach(t => t.classList.remove("active"));
  document.getElementById("tab-functional").classList.add("active");
  renderSidebar();
  renderMain();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderSidebar() {
  const q = (document.getElementById("searchBox").value || "").toLowerCase();
  const container = document.getElementById("sidebarList");

  if (currentSection !== "functional") {
    container.innerHTML = `<div class="callout" style="font-size:0.82rem;">
      Viewing <strong>${currentSection === 'security' ? 'Security Manual Review Queue (5)' : 'Disproved &amp; Narrowed Ledger'}</strong>.
      Switch back to <em>In-Scope (10)</em> to evaluate reproducible packages.
    </div>`;
    return;
  }

  const filtered = PACKAGES.filter(p =>
    (p.id + " " + p.title + " " + p.property + " " + p.category + " " + p.merged_from.join(" ")).toLowerCase().includes(q)
  );

  container.innerHTML = filtered.map(p => {
    const d1 = devProgressCount(p.id, "dev1");
    const d2 = devProgressCount(p.id, "dev2");
    return `
      <div class="fault-item ${p.id === selectedId ? 'active' : ''}" onclick="selectPackage('${p.id}')">
        <div class="row1">
          <span class="fault-id">${esc(p.id)}</span>
          <span class="pill">${esc(p.property.split(' ')[0])}</span>
        </div>
        <div class="fault-title">${esc(p.title)}</div>
        <div class="pills">
          ${p.videos.length ? '<span class="pill pill-ui">Video + PNGs</span>' : '<span class="pill">Backend Evidence</span>'}
          <span class="pill ${d1 === 8 ? 'pill-ok' : ''}">D1: ${d1}/8</span>
          <span class="pill ${d2 === 8 ? 'pill-ok' : ''}">D2: ${d2}/8</span>
        </div>
      </div>`;
  }).join("") || '<div class="callout">No packages match filter.</div>';
}

function renderReviewForm(p) {
  const store = loadStore();
  const vals = (store[p.id] && store[p.id][activeDev]) || {};
  const label = activeDev === "dev1" ? "Developer 1" : "Developer 2";
  const opt = (field, options) => {
    const cur = vals[field] ?? "";
    return `<option value="" ${cur === "" ? "selected" : ""}>— Unanswered —</option>` +
      options.map(o => `<option value="${esc(o)}" ${cur === o ? "selected" : ""}>${esc(o)}</option>`).join("");
  };

  return `
    <div class="card">
      <div class="review-header">
        <div>
          <h2 style="margin:0;">Independent Developer Evaluation — ${esc(p.id)}</h2>
          <div style="font-size:0.82rem;color:var(--muted);">Evaluate independently before discussing. Stored locally in your browser; export to Markdown or JSON when done.</div>
        </div>
        <div class="dev-tabs">
          <button class="dev-tab ${activeDev === 'dev1' ? 'active' : ''}" onclick="activeDev='dev1'; renderMain();">Developer 1 (${devProgressCount(p.id,'dev1')}/8)</button>
          <button class="dev-tab ${activeDev === 'dev2' ? 'active' : ''}" onclick="activeDev='dev2'; renderMain();">Developer 2 (${devProgressCount(p.id,'dev2')}/8)</button>
        </div>
      </div>

      <div class="blind-notice">
        <strong>Independent Review Mode (${label}):</strong> The other developer's answers are hidden in this tab so each evaluation remains independent. Every field starts blank.
      </div>

      <div class="form-grid">
        <div class="field">
          <label>Reviewer Name / Handle (optional)</label>
          <input type="text" value="${esc(vals.reviewer || '')}" placeholder="Leave blank or enter handle"
                 oninput="saveField('${p.id}','${activeDev}','reviewer',this.value)">
        </div>
        <div class="field">
          <label>1. Reproduced?</label>
          <select onchange="saveField('${p.id}','${activeDev}','reproduced',this.value)">
            ${opt("reproduced", ["Yes — independently reproduced", "Yes — deterministic replay only", "No — could not reproduce", "Not attempted"])}
          </select>
        </div>
        <div class="field">
          <label>2. Is the expected behaviour justified?</label>
          <select onchange="saveField('${p.id}','${activeDev}','justified',this.value)">
            ${opt("justified", ["Yes", "Partially", "No", "Unsure"])}
          </select>
        </div>
        <div class="field">
          <label>3. Genuine software defect?</label>
          <select onchange="saveField('${p.id}','${activeDev}','defect',this.value)">
            ${opt("defect", ["Yes", "No — intentional or acceptable behaviour", "Disputed / needs product decision", "Needs more information"])}
          </select>
        </div>
        <div class="field">
          <label>4. User impact and severity?</label>
          <select onchange="saveField('${p.id}','${activeDev}','severity',this.value)">
            ${opt("severity", ["Critical", "High", "Medium", "Low", "None"])}
          </select>
        </div>
        <div class="field">
          <label>5. Worth fixing?</label>
          <select onchange="saveField('${p.id}','${activeDev}','worthFixing',this.value)">
            ${opt("worthFixing", ["Yes — high priority", "Yes — normal/low priority", "Defer", "No"])}
          </select>
        </div>
        <div class="field">
          <label>6. Permanent regression test warranted?</label>
          <select onchange="saveField('${p.id}','${activeDev}','regressionTest',this.value)">
            ${opt("regressionTest", ["Yes", "Only after product/policy decision", "No"])}
          </select>
        </div>
        <div class="field">
          <label>7. Evaluation time (minutes)</label>
          <input type="number" min="0" step="1" value="${esc(vals.evalTime || '')}" placeholder="Minutes spent evaluating"
                 oninput="saveField('${p.id}','${activeDev}','evalTime',this.value)">
        </div>
        <div class="field full">
          <label>8. Reasoning and comments</label>
          <textarea placeholder="Record independent reasoning, caveats, root-cause assessment, or fix notes..."
                    oninput="saveField('${p.id}','${activeDev}','comments',this.value)">${esc(vals.comments || '')}</textarea>
        </div>
      </div>
      <div style="margin-top:12px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <a class="btn" href="${esc(p.review_rel)}" target="_blank">Open Markdown review.md</a>
        <button class="btn" onclick="clearForm('${p.id}','${activeDev}')">Clear ${label} Form</button>
      </div>
    </div>`;
}

function renderMain() {
  const main = document.getElementById("mainPane");

  if (currentSection === "security") {
    main.innerHTML = `
      <div class="card">
        <h2>Security-Sensitive Findings (Separated for Manual Review)</h2>
        <p style="color:var(--muted);margin-top:0;">
          These 5 Round 2 findings are intentionally excluded from the functional reproduction queue and contain no automated exploit scripts here.
          See <a href="security-manual-review.md" target="_blank">security-manual-review.md</a> for full manual triage guidance.
        </p>
        <table class="clean">
          <thead><tr><th>ID</th><th>Property</th><th>R2 Severity</th><th>Summary &amp; Verified Source</th><th>Original Report</th></tr></thead>
          <tbody>
            ${SECURITY.map(s => `
              <tr>
                <td><strong>${esc(s.id)}</strong></td>
                <td><code>${esc(s.property)}</code></td>
                <td><span class="pill pill-danger">${esc(s.severity)}</span></td>
                <td>
                  <strong>${esc(s.title)}</strong><br>
                  <div style="margin-top:4px;color:var(--muted);">${esc(s.summary)}</div>
                  <div style="margin-top:4px;font-family:ui-monospace,monospace;font-size:0.78rem;">${esc(s.source)}</div>
                </td>
                <td><a class="btn" href="${esc(s.report)}" target="_blank">Read R2</a></td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>`;
    return;
  }

  if (currentSection === "disproved") {
    main.innerHTML = `
      <div class="card">
        <h2>Disproved Hypotheses, Measurement Gaps &amp; Deferred Items</h2>
        <p style="color:var(--muted);margin-top:0;">
          Preserved transparently per <code>PROTOCOL.md</code> so no investigated property or disputed nuance is silently discarded.
          See <a href="consolidation.md" target="_blank">consolidation.md</a> and <a href="../03/rejected-hypotheses.md" target="_blank">rounds/03/rejected-hypotheses.md</a>.
        </p>
        <table class="clean">
          <thead><tr><th>Item</th><th>Status</th><th>Verified Finding &amp; Scope Boundary</th></tr></thead>
          <tbody>
            ${DISPROVED.map(d => `
              <tr>
                <td><strong>${esc(d.id)}</strong></td>
                <td><span class="pill ${d.status.startsWith('Disproved') ? 'pill-ok' : 'pill-warn'}">${esc(d.status)}</span></td>
                <td>${esc(d.detail)}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>`;
    return;
  }

  const p = PACKAGES.find(x => x.id === selectedId) || PACKAGES[0];

  const mediaHtml = (p.videos.length || p.images.length) ? `
    <div class="card">
      <h2>Actual Jellyfin 12.4.0 Visual Evidence</h2>
      ${p.videos.map(v => `
        <div class="video-wrap">
          <video controls preload="metadata" src="${esc(v.rel)}"></video>
          <div style="font-size:0.79rem;color:var(--muted);margin-top:6px;">
            Recorded live from disposable Jellyfin 12.4.0 in Chrome (1280×720, zero credentials):
            <code>${esc(v.name)}</code> (${esc(v.size_kb)})
          </div>
        </div>`).join("")}
      ${p.images.length ? `
        <h3>Critical-Moment Screenshots (click to enlarge)</h3>
        <div class="thumbs">
          ${p.images.map(img => `
            <div class="thumb" onclick="openLightbox('${esc(img.rel)}')">
              <img src="${esc(img.rel)}" alt="${esc(img.name)}" loading="lazy">
              <div class="cap">${esc(img.name)}</div>
            </div>`).join("")}
        </div>` : ""}
    </div>` : "";

  const cmdsHtml = [p.repro_cmd, ...p.extra_cmds].map((cmd, idx) => `
    <div class="cmd-box">
      <code>${esc(cmd)}</code>
      <button class="btn btn-dark" onclick="copyText(${JSON.stringify(cmd)}, this)">Copy</button>
    </div>`).join("");

  main.innerHTML = `
    <div class="detail-header">
      <div class="pills">
        <span class="pill pill-ui">${esc(p.id)}</span>
        <span class="pill">${esc(p.property)}</span>
        <span class="pill">${esc(p.category)}</span>
        <span class="pill">Merged: ${esc(p.merged_from.join(" + "))}</span>
      </div>
      <h2>${esc(p.title)}</h2>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">
        <a class="btn" href="${esc(p.readme_rel)}" target="_blank">Full Package README.md</a>
        <a class="btn" href="${esc(p.review_rel)}" target="_blank">Blank review.md</a>
        <a class="btn" href="consolidation.md" target="_blank">Consolidation Ledger</a>
      </div>
    </div>

    <div class="card">
      <h2>Plain-Language Summary &amp; Developer Relevance</h2>
      <p style="margin-top:0;">${esc(p.plain)}</p>
      <h3>Why a User or Developer Might Care</h3>
      <p style="margin:0 0 14px;color:var(--muted);">${esc(p.why_care)}</p>
      <div class="grid-2">
        <div class="callout expected"><strong>Expected Behaviour</strong>${esc(p.expected)}</div>
        <div class="callout observed"><strong>Observed Behaviour (Verified Fresh)</strong>${esc(p.observed)}</div>
      </div>
      <div class="callout control" style="margin-top:12px;">
        <strong>Passing Control(s)</strong>${esc(p.controls)}
      </div>
    </div>

    ${mediaHtml}

    <div class="card">
      <h2>Single-Command Reproduction</h2>
      <p style="margin-top:0;color:var(--muted);font-size:0.88rem;">
        Run from the repository root. Prepares a clean disposable Jellyfin <code>12.4.0</code> container, executes passing control(s) and the trigger, runs an independent oracle, prints Expected vs. Actual, and cleans up automatically.
      </p>
      ${cmdsHtml}
    </div>

    <div class="card">
      <h2>Verified Source Code References (<code>83d0d0e7</code>) &amp; Uncertainties</h2>
      <ul class="src-list">
        ${p.sources.map(s => `<li>${esc(s)}</li>`).join("")}
      </ul>
      <h3>Alternative Explanations &amp; Remaining Uncertainties</h3>
      <p style="margin:4px 0 0;color:var(--muted);font-size:0.9rem;">${esc(p.uncertainties)}</p>
    </div>

    <div class="card">
      <h2>Machine-Readable Evidence &amp; Execution Output</h2>
      ${p.evidence_files.map((ef, i) => `
        <details class="ev-details" ${i === 0 ? "open" : ""}>
          <summary>${esc(ef.name)}</summary>
          <pre class="ev-pre">${esc(ef.content)}</pre>
        </details>`).join("") || '<p style="color:var(--muted);">No evidence files found.</p>'}
    </div>

    ${renderReviewForm(p)}
  `;
}

function downloadFile(filename, text, mime) {
  const blob = new Blob([text], { type: mime });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

function exportReviews(mode) {
  const store = loadStore();
  if (mode === "json") {
    downloadFile("jellyfin-12.4-round4-reviews.json", JSON.stringify(store, null, 2), "application/json");
    return;
  }
  const label = mode === "dev1" ? "Developer 1" : "Developer 2";
  const lines = [`# Jellyfin 12.4.0 Round 4 Independent Review — ${label}\n`];
  for (const p of PACKAGES) {
    const v = (store[p.id] && store[p.id][mode]) || {};
    lines.push(`## ${p.id} — ${p.title}`);
    lines.push(`- **Reviewer**: ${v.reviewer || ""}`);
    lines.push(`- **Reproduced?**: ${v.reproduced || ""}`);
    lines.push(`- **Expected behaviour justified?**: ${v.justified || ""}`);
    lines.push(`- **Genuine software defect?**: ${v.defect || ""}`);
    lines.push(`- **User impact and severity?**: ${v.severity || ""}`);
    lines.push(`- **Worth fixing?**: ${v.worthFixing || ""}`);
    lines.push(`- **Permanent regression test warranted?**: ${v.regressionTest || ""}`);
    lines.push(`- **Evaluation time (minutes)**: ${v.evalTime || ""}`);
    lines.push(`- **Reasoning and comments**:\n\n${v.comments || "(none)"}\n`);
  }
  downloadFile(`jellyfin-12.4-round4-${mode}-review.md`, lines.join("\n"), "text/markdown");
}

renderSidebar();
renderMain();
</script>
</body>
</html>
"""


def main() -> int:
    packages = load_package_payloads()
    out_html = (
        HTML_TEMPLATE
        .replace("__PACKAGES_JSON__", json.dumps(packages, indent=2).replace("</script>", "<\\/script>"))
        .replace("__SECURITY_JSON__", json.dumps(SECURITY_ITEMS, indent=2).replace("</script>", "<\\/script>"))
        .replace("__DISPROVED_JSON__", json.dumps(DISPROVED_ITEMS, indent=2).replace("</script>", "<\\/script>"))
    )
    out_path = R4_DIR / "index.html"
    out_path.write_text(out_html, encoding="utf-8")
    print(f"Built {out_path} ({len(out_html):,} bytes, {len(packages)} packages).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
