# DeepSeek Phase 3.4 — Independent Cross-Provider Verdict (Round 3)

Auditor: `deepseek-pro` (DeepSeek v4-pro) · commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
Scope: functional correctness, data integrity, reliability, recovery. Independent re-verification of source lines cited by other providers plus the experimental records on the Round 3 board (#16–#23).

## Bottom line

| Item | Verdict |
|---|---|
| FAULT-R3-01 (PROP-24 playlist reorder) | **CONFIRMED** functional defect (order-only; no data loss) |
| FAULT-R3-02 (PROP-07 Continue Watching) | **Split JUSTIFIED**: DTO parity DISPROVED; Resume-SQL stale tile CONFIRMED |
| FAULT-R3-03 (PROP-11 DisplayOrder reset) | **CONFIRMED** functionally, but the posted root-cause attribution is **partially wrong** (see §3) |
| B2 (PROP-03/FAULT-07 UI reachability) | **No overstatement** — UI does not shield the sole admin |
| CTRL-F01 / CTRL-F05 (Round 2 controls) | **Correctly narrowed**; no overstatement |
| Disproofs (PROP-06/07/10/11/13, FAULT-02/03) | **None premature**; two residual caveats only |

---

## 1. FAULT-R3-01 — PROP-24 Shared Playlist Visibility-Filtered Reordering — CONFIRMED

Source verified (`Emby.Server.Implementations/Playlists/PlaylistManager.cs:314-361`):
- `accessibleChildren = children.Where(c => c.Item2.IsVisible(user))` (323) filters hidden rows before index math.
- For a move `V1 0→1` in visible list `[V1,V2,V3]`, `newPriorItemIndex = max(newIndex-1, 0) = 0` (333) selects `accessibleChildren[0]` = **V1 itself**, so `newPriorItemId = V1` and `adjustedNewIndex` (336) resolves against the **full** list `[V1,H1,V2,V3]` → `Remove(V1)` then `Insert(1,V1)` → stored `[H1,V1,V2,V3]`, editor-visible order unchanged → reload "snapback".

The control set qualifies this as a **confirmed functional defect**:
- All-visible control `[V1,V2,V3]→[V2,V1,V3]` PASSED (Slot 1, Slot 4, Slot 5) — proves the move machinery works when no hidden rows exist.
- Reverse control `V3→0` PASSED (Slot 4) — rules out a blanket broken reorder.
- Forward hidden arms B/C1/C2 CONFIRMED before **and after cold restart** (Slot 4), and independently re-confirmed fresh-state (Slot 5 REPRO-R3-01). C2 exercised the second code branch (`newIndex >= newList.Count` append at 349-351).
- Browser Session 1 MP4 (#17) captured the real Chrome drag → `POST …/Items/<itemGuid>/Move/1` → 204, optimistic DOM `[V2,V1,V3]`, then reload snapback to `[V1,V2,V3]` — a true user-visible lie, not an API-only artifact.

**Boundaries/caveats (all satisfied by the executed controls):**
1. **Order-only defect, no data loss**: owner oracle `ownerMultisetPreserved=true` and `hiddenSubsequencePreserved=true` (#17) prove items are not lost or corrupted — severity is a silent-wrong-order UX bug, not integrity damage.
2. **Item-GUID requirement**: `MoveItemAsync` matches `entryId` against `Item1.ItemId.ToString("N")` (325/338), *not* PlaylistItemId. A PlaylistItemId-based call hits the null branch (338-344) and is a *silent no-op 204* — a different failure mode. Browser Session 1 sent the item GUID, so the witness is a genuine move; API arms must use item GUIDs.
3. **Visibility precondition**: hidden must come from `IsVisible(user)` = parental (BlockedTags/MaxParentalRating), not `EnabledFolders` (that is `IsVisibleStandalone`). Slot 4/5 correctly used BlockedTags after the Slot 1 Inconclusive.
4. Both code branches reproduced (self-referencing prior-item for mid-list; append-to-end for visible-end). The two-branch `expectedMove` model was needed and was matched.

---

## 2. FAULT-R3-02 — PROP-07 Multi-Version Continue Watching — Split JUSTIFIED

The DTO-parity disproof and the Resume-SQL defect are measuring **different surfaces** and are cleanly separated by the controls:

- **DTO parity DISPROVED (correctly):** single `GET /UserItems/{P}/UserData` **and** batch `GET /Items` both returned `Played=true, PlaybackPositionTicks=0, LastPlayedDate=t2, PlayedPercentage omitted` before and after restart (Slot 1). This matches `VersionResumeData.ApplyTo` semantics (`MediaBrowser.Controller/Library/VersionResumeData.cs:23-38`) including the null-`PlayedPercentage` and zero-tick branch guards — no false-defect trap fired. Two independent read paths agreeing is meaningful here because the control single-version item behaves correctly.
- **Resume SQL CONFIRMED:** `GET /Users/{uid}/Items/Resume` still contains primary P before **and after cold restart** (Slot 1), and Browser Session 3 MP4 (#20) shows the Home Screen tile stuck with a green Played checkmark and **no** progress bar. The single-version control clears (`controlClearedFromResumeApi=true`).
- **Direct-primary-completion control is the decisive disambiguator** (Slot 5 REPRO-R3-02): marking the **primary itself** watched clears `/Items/Resume` to `[]`, while marking only the **alternate** leaves the primary stuck. This isolates the defect 100% to the alternate-version path and proves Continue-Watching membership keys off the primary's own persisted `UserData` row (still partial) rather than the aggregated DTO.

**Verdict:** The split is justified. The defect is a *state-consistency* bug: DTO aggregation reports the multi-version item as Played (green checkmark) while Resume-SQL membership (per-version `UserData`) still lists it in Continue Watching — a contradictory, stale tile that survives restart. Caveat worth stating in the record: the intended *fix policy* (clear Resume membership when aggregate Played=true, vs. stop aggregating Played in the DTO) is a product decision, but the observed inconsistency itself is a genuine functional defect.

---

## 3. FAULT-R3-03 — PROP-11 BoxSet `DisplayOrder` Silent Reset — CONFIRMED functionally; posted root cause is PARTIALLY WRONG

Empirically this is solid: add arm resets `SortName→PremiereDate` across cold restart, no-add control retains `SortName` across cold restart (Slot 4), independently re-confirmed fresh-state (Slot 5 REPRO-R3-03). The no-add control cleanly isolates the reset to the add+refresh path.

Source verification of the cited chain:
- `BoxSet.cs:27` — constructor `DisplayOrder = "PremiereDate"` ✓ (verified).
- `MetadataService.cs:1472-1485` — `MergeDisplayOrder` overwrites target when `replaceData || string.IsNullOrEmpty(target.DisplayOrder)` ✓ (verified).
- `CollectionManager.cs:275-276` — `AddToCollectionAsync` sets `refreshOptions.ForceSave = true` and `QueueRefresh(...)` ✓ (verified).
- **`BaseXmlSaver.cs:271-274` — the claim "BaseXmlSaver/BoxSetXmlSaver omits `<DisplayOrder>` from collection.xml" is FALSE.** `AddCommonNodesAsync` writes `<DisplayOrder>` for any `IHasDisplayOrder` with a non-empty value, and `BoxSet` always has a non-empty value (constructor default). `BoxSetXmlSaver.WriteCustomElementsAsync` returning `Task.CompletedTask` is irrelevant to DisplayOrder — that hook only skips *custom* elements, not the common nodes. The saver does **not** omit DisplayOrder.

**Corrected mechanism:** the reset is a metadata-refresh clobber, not a saver omission. Setting DisplayOrder via the update endpoint persists to the item's data store (proven by the no-add control surviving restart). The `QueueRefresh(ForceSave=true)` triggered by `AddToCollectionAsync` re-merges a refresh source whose `DisplayOrder` is the constructor default `PremiereDate`, and `MergeDisplayOrder` overwrites the target when `replaceData` is true; `ForceSave` then persists the default.

**One link not yet source-pinned:** I did not trace `MetadataService.Refresh` to prove *why* `replaceData` is true (or why the merge source carries the default) for this specific refresh. This does not weaken the functional finding (two independent boots + no-add control), but the final report should either drop the "saver omits DisplayOrder" clause or back it with a targeted control (set DisplayOrder → POST add → dump `collection.xml`/BaseItems.Data before and after) before asserting the precise line-level mechanism.

---

## 4. B2 (PROP-03/FAULT-07 UI reachability) and Round 2 disconfirming controls

**B2 — no overstatement.** Browser Session 2 (#19) is a genuine UI-reachability witness: the shipped Web UI exposes an active Delete affordance on the sole-admin card; clicking it sends `DELETE /Users/{id}` → HTTP 400; a follow-up call forces the 401 redirect to `#/login`; the admin's private playlist is gone (404 after re-login). This is consistent with `UserController.DeleteUser` ordering side effects (revoke tokens + `RemovePlaylistsAsync`) before the guard throws, and with Slot 3's isolated `adminCount==1,userCount==2 → 400` case. The claim "UI does not shield sole admins" is accurate; the underlying data-loss is the API-level FAULT-07, and the UI finding only raises its severity (user-triggerable from the shipped client). No claim of *permanence beyond the actual playlist deletion* is made — the token 401 is recoverable by re-login, and B2 correctly separates that.

**CTRL-F01 (FAULT-01 direct-EIO) — correct and appropriately narrow.** Slot 5 (#23) shows isolated direct `error_writes` leaves ext4 rw (no EROFS) and `POST /System/Configuration` returns **204 with buffered page-cache success**, while on-disk `system.xml` reverts after remount/reboot. This cleanly proves *silent acknowledged-204 write loss* and reframes Round 2 Vector B (500 + truncation) as confounded by the prior `POST /Users/New` triggering EROFS. It is a narrowing/refinement, not an overstatement.

**CTRL-F05 (FAULT-05) — correctly narrowed.** ENOSPC → 200/0B; manual `DELETE /Videos/ActiveEncodings` (204) + same-session retry yields a valid 200/157,544B MPEG-TS (ffprobe rc=0) → **indefinite poisoning DISPROVED when cleanup runs**. The 70s `OnTranscodeKillTimerStopped` auto-clean did **not** fire (`auto_recovered_after_70s=false`), and the 36,864B truncated non-zero segment is still served as HTTP 200. So the residual defect is "silent 0-byte/truncated 200 until manual cleanup; passive auto-clean broken" — the report states this accurately and does not overclaim recovery.

---

## 5. Disproof quality review

None of the disproofs is premature or under-controlled:

- **PROP-07 DTO parity — DISPROVED soundly.** Two read paths + restart + correct branch guards; the direct-primary-completion control rules out the obvious confounds.
- **PROP-11 single-request duplicate rows — DISPROVED soundly.** Two independent boots observed 3 distinct SQLite rows for `ids=V1,V2,V2,V3` (immediate + post-refresh). The SQLite `LinkedChildren`-by-SortOrder oracle is the correct one (in-memory `collection.LinkedChildren`/UI card list are not oracles). **Caveat:** my earlier static prediction (#13) that the unsynchronized snapshot at `CollectionManager.cs:240` persists duplicates was wrong — the duplicate is collapsed at (or before) persistence. The dedup location (binder vs controller vs repository upsert) is not yet pinned; functionally "no duplicate rows" is established either way.
- **PROP-06 Trickplay — DISPROVED soundly** once `EnableTrickplayImageExtraction=true` (Slot 4). The Slot 2 "missed trigger" was correctly diagnosed (extraction disabled on new libraries), and the openai-sol warning about fresh 320 re-extraction was observed and accounted for.
- **PROP-13 Branding — DISPROVED soundly** via direct `branding.xml` disk verification (the public DTO omits SplashscreenLocation, so disk is the correct oracle). Scoped to SplashscreenLocation preservation — adequate for the hypothesis as stated.
- **PROP-10 Backup active-scan — fail-fast CONFIRMED** (500 + zero partial `.zip`). Only boundary: tests scan-active-during-backup; backup-already-running-when-scan-starts is untested.
- **FAULT-03 permanent leak — DISPROVED (correctly narrowed).** Cold-restart B-first read is clean and UserData rows are GUID-scoped; the durable duplicate-InternalId + process-local batch LRU re-contamination is the true mechanism. The leak is *session-scoped warm contamination*, not permanent cross-user persistence.
- **FAULT-02 irreversible wipe — DISPROVED (correctly narrowed).** Missing manifest leaves the DB untouched; omitted/truncated `BaseItems.json` wipes to 0, and a subsequent valid restore recovers 100%. Caveat: the wipe itself is still destructive — "recoverable with a valid backup" ≠ "harmless".

---

## 6. Residual items for the final record

1. FAULT-R3-03: correct or drop the "saver omits `<DisplayOrder>`" clause (contradicted by `BaseXmlSaver.cs:271-274`); pin the `replaceData`/merge-source link with a pre/post `collection.xml` dump.
2. PROP-11: pin the dedup location (binder/controller vs LinkedChildren persistence upsert) and note the possibility of a transient in-memory duplicate before persistence.
3. FAULT-R3-02: record the fix-policy ambiguity (clear Resume membership vs. stop DTO Played aggregation) so the defect is scoped as "contradictory stale tile", not "wrong Played state".
4. CTRL-F05: follow up the 70s auto-clean non-recovery as a residual sub-defect (passive recovery path).
