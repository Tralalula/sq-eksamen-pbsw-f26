# Round 3.1 — DeepSeek (deepseek-v4-pro) independent audit of Round 2 durability/recovery findings

Target: Jellyfin 12.4.0 `83d0d0e7f76e23e2e085c8ff67d28b772d35967d` under `target/`.
Scope: FAULT-01, -02, -03, -04, -05, -07, -08 (security-only reports excluded).
Method: source verification only; no new execution. Reported observations are inherited.

## FAULT-01 — Config ENOSPC/EIO truncation & "factory reset"

**Upheld, but narrowed.**

- `AppBase/BaseConfigurationManager.cs:159-172`: `SaveConfiguration` calls `XmlSerializer.SerializeToFile(CommonConfiguration, path)`.
- `Serialization/MyXmlSerializer.cs:72-78`: `SerializeToFile` opens with `FileMode.Create` — this truncates the file *before* serializing. A mid-serialize ENOSPC/EIO therefore leaves a truncated, invalid file.
- `ConfigurationController.cs` POST path mutates in-memory configuration before the save returns; `ReplaceConfiguration` (`BaseConfigurationManager.cs:189-197`) sets `CommonConfiguration = newConfiguration` then calls `SaveConfiguration()`. Thus a `500` on serialize still leaves the live object mutated — **live memory/disk divergence is a real defect** and is the strongest, best-sourced part of the report.
- **Weak oracle/confound — "silent factory reset" and surviving wizard flag.** `ConfigurationHelper.GetXmlConfiguration` (`AppBase/ConfigurationHelper.cs:20-57`) catches any read/deserialization failure, constructs defaults, re-serializes them in place. So a malformed `system.xml` is silently rewritten to defaults on next read. The report presents default `ServerName` after restart as "silent reset." That omits the migration/startup ordering: `Program.cs` constructs `ServerConfigurationManager` early; its first `CommonConfiguration` access runs `ConfigurationHelper.GetXmlConfiguration` and rewrites the file *before* the migration service's direct XML read. The claim that the wizard-completed flag survived the malformed XML is not established by the evidence; `ApplicationHost.EnsureStartupWizardIntegrity` can legitimately re-save the flag if a configured admin survives. The violation is **loss of system configuration**, not evidence of the whole flag/DB surviving a corrupt XML parse.
- **Control gaps to demand before accepting:** capture actual errno/logs (not generic `500`), twin control submitting the same large payload and persisting cleanly after restart, and a separate `EIO` arm distinguishing `EROFS` on an already-emergency-remounted ext4 from a genuine partial write with errno `EIO`. The `dm-flakey drop_writes + SIGKILL` observation is a different lower-layer failure (silent write drop) and is not corroboration of the handled-500 mechanism.

## FAULT-02 — Corrupt backup restore non-atomic DB wipe

**Upheld as non-atomic destructive failure; "permanent" overstated.**

- `FullSystemBackup/BackupService.cs:155-159` runs `CopyDirectory` (overwriting config/data/root) **before** the `Database/HistoryRow.json` existence check (`:168-173`). Confirmed: a missing `HistoryRow.json` archive leaves `system.xml` already overwritten. Split-brain claim correct.
- `:198-249`: `PurgeDatabase` runs before table JSON parsing/`SaveChangesAsync`. A truncated `Database/BaseItems.json` throws during `DeserializeAsyncEnumerable` *after* the purge, with no wrapping transaction around purge + insert; nothing re-saves the purged state. The 0-user / 0-item fixture is consistent.
- **Weak claims:** `entityTypes` is the reflection property list of `JellyfinDbContext`, so "purges all SQLite tables outside a transaction" is roughly true for that reflection set but not proof *every* table/file was emptied. A structurally valid SQLite DB that is logically empty is still SQLite, not file corruption. `PurgeDatabase` sends DELETEs without an explicit transaction (confirmed from openai-sol reading the provider at `SqliteDatabaseProvider.cs:394-411`), which is the real atomicity defect.
- **"Permanent" needs disconfirming controls:** a subsequent clean good restore on a clone of the wiped state must be attempted. Recovery does not negate the destructive failure, but a single fixture does not establish irreversibility. Missing-ingredient arms should distinguish *missing* `HistoryRow.json` (throws before purge if order were right) from *malformed* HistoryRow/BaseItems.

## FAULT-03 — Concurrent user creation duplicate InternalId / LRU poisoning

**Upheld as durable ordinal collision + batch-cache contamination; NOT a persisted UserData row mix-up.**

- `Users/UserManager.cs:317-336`: `CreateUserInternalAsync` computes `max(InternalId)+1` from one query and later saves through an independent context — no lock/transaction around the read-then-save. Confirmed race window.
- `UserDataManager.cs:363-366`: cache key = `internalUserId + "-" + itemId` — a batch cache keyed by ordinal, not GUID. `GetUserDataBatch` (`:197-260`) warms this key; so two colliding users contaminate warm LRU.
- **Critical distinction the report glosses:** direct single reads persist and read by GUID (`UserId`), e.g. `SaveUserData` uses `user.Id` for rows (`:66`), and `GetUserData` (`:369-377`) filters `e.UserId.Equals(user.Id)`. The source does **not** store A's data under B's GUID. DUPLICATE `InternalId` is durable; the LRU values are process-local. After a genuinely cold restart, B-first-batch-read should resolve B's own rows — B must not show A's writes. An A-warms-first arm reproduces the leak; that is the correct framing.
- **Controls demanded:** both first-read orders on identical duplicate-ordinal clones; observation-only diagnostics to prove a cold cache; and direct row queries by GUID. A verified-cold B-first arm with correct data disproves "permanent cross-user leak" while leaving the ordinal race intact. If a B-owned row actually contains A's values, that demands a separate write-path explanation not yet shown.

## FAULT-04 — Concurrent last-two-admin demotion to zero admins

**Upheld as real race; replay evidence is strong.**

- `Api/Controllers/UserController.cs:427-433`: the last-admin check reads `_userManager.GetUsers().Count(i => i.HasPermission(PermissionKind.IsAdministrator)) == 1` **without any lock/serialization**, then calls `UpdatePolicyAsync` later (`:454`). Two demotions interleaved before either commits produce `[204, 204]` and zero admins.
- Baseline schedule 0 yielding `[204, 403]` is a clean serialized control; the 10/10 forked-schedule `[204,204]` evidence is a legitimate deterministic disproof. I accept the race; the remaining caveat is the same as any RewindVM fork: it proves schedule-existence, not production frequency. No counter-claim.

## FAULT-05 — HLS ENOSPC zero-byte 200 poisoning

**Upheld as a real empty-segment response defect; "permanent/indefinite" is overstated.**

- `Api/Controllers/DynamicHlsController.cs:1460-1469`: when `segmentPath` exists, the code returns it **without checking length or FFmpeg exit status**; existing-file branch takes precedence over regeneration. Under ENOSPC, FFmpeg can create a zero-length file, so `200` + 0 bytes is exactly the expected code behaviour. Serving a 0-byte segment as `200` is the genuine reliability bug.
- **The requested explanation for the retry:** the retry serves the cached file via the "it exists" branch; the poisoned artifact persists *while it exists*. It is not demonstrated to survive a cleanup pass, and it is not a "poisoned PlaySessionId" — the PlaySessionId participates in output-path identity (`StreamingHelpers` includes it), so a fresh session is a different path, which is *why* the fresh-session control succeeds. "Indefinitely" (as written) needs an unchanged-session retry after a confirmed cleanup with adequate space.
- **Controls demanded:** capture FFmpeg stderr/exit + actual `ENOSPC`; decode/parse the TS rather than only counting bytes; compare a same-session retry after verified cleanup; test a nonzero *truncated* artifact against a true zero-byte artifact. Requiring a specific `5xx` is too strict — any explicit non-success with bounded recovery satisfies the contract; but returning `200` with 0 bytes does not.

## FAULT-07 — Rejected DELETE revokes token / deletes playlists

**Upheld as deterministic destructive side effects; durability of deletion still under-evidenced.**

- `Api/Controllers/UserController.cs:155-167`: the controller calls `RevokeUserTokens` and `RemovePlaylistsAsync` **before** `_userManager.DeleteUserAsync` — the guard error surfaces *after* both destructive side effects. Ordering confirmed; this is a clear defect.
- `Users/UserManager.cs:371-408` contains both the last-user (`InvalidOperationException` -> 500) and last-admin (`ArgumentException` -> 400) guards. The report's `400` fits *last admin with another user present*, not "literally one user"; the fixture must be double-checked.
- **Weakness:** a `404` via an unauth observer path immediately after is not proof of durable deletion — `PlaylistsController` may return 404 at lookup/permissions even when the row survives. Shared private playlists may be *transferred* by `RemovePlaylistsAsync` rather than deleted. Must verify DB rows before/after, re-login with a fresh token, and include shared-playlist + source-media arms.

## FAULT-08 — Failed-login lockout disables sole admin + double counter increment

**Upheld for the double-increment; lockout-admins "defect" is a policy call.**

- `Users/UserManager.cs:680-698`: on failure, `user.InvalidLoginAttemptCount++` is followed (always, including the lockout branch) by `ExecuteUpdateAsync(... SetProperty(f => f.InvalidLoginAttemptCount, f => f.InvalidLoginAttemptCount + 1))`. So the third failure records `4` — **double-increment confirmed in source**.
- The lockout path sets `IsDisabled = true` with no admin/last-enabled guard, but `UpdateUserPolicy` (`UserController.cs:437-440`) explicitly forbids disabling administrators. Whether an unauthenticated lockout *should* disable an admin is a product/security policy; the counter bug alone is an unambiguous and source-provable defect.

## Bottom line

Uphold (narrowed): FAULT-01 divergence, FAULT-02 purge-after-overwrite atomicity, FAULT-03 ordinal race, FAULT-05 existing-file 0-byte response, FAULT-07 pre-guard side effects, FAULT-08 double-increment. The three most overstated claims are FAULT-03 "permanent cross-user persisted leak," FAULT-05 "indefinite poisoning/poisoned session," and FAULT-02 "irreversible/permanent." Each needs a disconfirming control arm before the severity claim is final.
