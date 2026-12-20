[← Property Catalogue Index](../property-catalog.md) · [← PROP-02](PROP-02-scheduled-task-queue-preservation-single-flight.md) · [PROP-04 →](PROP-04-non-mutating-session-redaction-telemetry-parity.md)

# `PROP-03` — Atomic Rejection on `DELETE /Users/{userId}` (Zero Pre-Validation Token or Playlist Destruction)

- **Tier**: Tier 1 — Primary Round-2 Execution Shortlist
- **Revision**: `rev 2` · **Stage**: `proposed` · **Basis**: `documented` · **Review**: `pending`
- **Target revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Rubric score**: `6/6` (Impact `2`, Strength `2`, Feasibility `2`)
- **Planned Round-2 skill(s)**: `$hegel`, `$bombadil`
- **Independent origin(s)**: [RESEARCHER-06-P05 (Part 1, Google Gemini research subagent #2)](../discovery/submissions/researcher-06.md)
- **Round 1b peer critique**: critic-openai-b (OpenAI gpt-5.4-2026-03-05) ([critic-openai-b](../discovery/critiques/critic-openai-b.md))

## Property Worksheet

```yaml
id: PROP-03
revision: 2
stage: proposed
target_revision: 83d0d0e7f76e23e2e085c8ff67d28b772d35967d
perspective: Rejected-request atomicity across User, Session, and Playlist subsystems
provenance:
  independent_origins:
    - RESEARCHER-06-P05 (Part 1, Google Gemini research subagent #2)
  peer_critique: critic-openai-b (OpenAI gpt-5.4-2026-03-05)
  revision_notes: >
    Rev 2 split deterministic rejected-delete atomicity (PROP-03) from concurrent last-admin
    survival (merged into PROP-21) per critic-openai-b recommendation. Relaxed exact HTTP error
    class (accept any non-2xx rejection) so 4xx vs 500 exception mapping cannot mask the side-effect bug.
source_evidence:
  - Jellyfin.Api/Controllers/UserController.cs :: DeleteUser (DELETE /Users/{userId}, L150-166) — invokes _sessionManager.RevokeUserTokens(user.Id, null) and _playlistManager.RemovePlaylistsAsync(userId) BEFORE calling _userManager.DeleteUserAsync(userId)
  - Jellyfin.Server.Implementations/Users/UserManager.cs :: DeleteUserAsync (L388-408) — rejects deletion with InvalidOperationException when target is the last user or last administrator
  - Emby.Server.Implementations/Playlists/PlaylistManager.cs :: RemovePlaylistsAsync (L586-615) — permanently deletes private playlists and reassigns shared playlists immediately
expectation: >
  Given an initialized Jellyfin server with an administrator user A who holds an active access
  token T_A and owns >= 1 private playlist P_priv (and optionally >= 1 shared playlist P_shared),
  when DELETE /Users/{A.Id} is rejected because A is the sole user or sole administrator in the
  system, then:
  (1) User A MUST remain in the database with identical permissions;
  (2) Token T_A MUST remain valid (GET /Users/Me with T_A returns HTTP 200);
  (3) All playlists owned by A (both private and shared) MUST remain intact with unchanged
      OwnerUserId, Shares, and LinkedChildren.
basis: documented
alternative: >
  Revoking tokens and cleaning up playlists before deleting a user is only valid once deletion is
  known to be permitted (or inside an atomic rollback). There is no legitimate product rationale
  for a rejected DELETE request to silently log out the sole administrator and permanently delete
  their private playlists.
priority_and_reason: >
  Rank #3 (6/6). 100% deterministic, zero concurrency required, severe user impact: a single
  rejected API call (or accidental UI click) permanently deletes the sole admin's playlists and
  immediately revokes their active session token.
rubric_score: { user_impact: 2, strength_of_expectation: 2, feasibility_of_check: 2, total: 6 }
recommended_skills: [hegel, bombadil]
preconditions: >
  Running Jellyfin server with sole administrator A (active token T_A), 0 or 1 non-admin users,
  and >= 1 private playlist P_priv (plus >= 1 shared playlist P_shared) owned by A.
generator: >
  Vary user topology ({sole user = A}, {sole admin A + 1..3 non-admin users}) and playlist fixture
  ({1 private}, {1 private + 1 shared with non-admin}, {multiple private playlists}); invoke
  DELETE /Users/{A.Id} authenticated as A (or via API key).
input_partitions:
  - "Sole user in system (A only) with active token + private playlist"
  - "Sole administrator A alongside 1+ non-admin users, with private + shared playlists"
  - "Control: 2 admins A and B; delete B (succeeds 204, B's token revoked and private playlists deleted)"
trigger_evidence: >
  DELETE /Users/{A.Id} returned a non-2xx HTTP status (4xx or 5xx) AND independent SQLite / API
  query confirms user A still exists in Users.
oracle: >
  Observation point: Authenticated GET /Users/Me using T_A, plus direct SQLite / API-key
  inspection of Users, Devices, and Playlist items/shares before and after the rejected DELETE.
  Independent rule:
  - GET /Users/Me with T_A MUST return HTTP 200 (token not revoked; Devices row for T_A preserved).
  - Every playlist P owned by A before DELETE MUST still exist with identical OwnerUserId == A.Id,
    identical Shares set, and identical LinkedChildren sequence.
  - Any revoked token (401) or deleted/reassigned playlist after rejected DELETE is a VIOLATION.
smallest_plausible_counterexample: >
  (Hypothetical) Sole admin A has active token T_A and private playlist "Weekend Mix". Caller
  sends DELETE /Users/{A.Id}. DeleteUser revokes T_A and deletes "Weekend Mix" before
  DeleteUserAsync throws "there must be at least one user in the system". Request fails, yet
  GET /Users/Me with T_A returns 401 and "Weekend Mix" is permanently gone.
positive_control: >
  Unpatched UserController.DeleteUser calling RevokeUserTokens and RemovePlaylistsAsync before
  DeleteUserAsync must be flagged on both T_A -> 401 and missing playlist.
negative_control: >
  With two admins A and B, deleting B succeeds (204), removes B, revokes B's token, removes B's
  private playlists, and leaves A untouched; oracle accepts.
disconfirming_test: >
  Issue DELETE /Users/{A.Id} against sole admin A with token T_A and private playlist P_priv;
  immediately call GET /Users/Me with T_A and query playlists via API key.
exclusion_criteria: >
  Exclude trials where a second administrator existed (deletion legitimately succeeds) or where
  DELETE was rejected by auth middleware (401/403) before entering UserController.DeleteUser.
reproduction: >
  Disposable Jellyfin fixture with 1 admin + 1 playlist; execute single curl DELETE /Users/{A.Id}
  followed by curl GET /Users/Me and SQLite/API-key playlist listing.
stateful_sequence:
  initial_model: "users = {A (admin)}, tokens[A] = {T_A}, playlists[A] = {P_priv, P_shared}."
  guarded_transitions:
    - "AttemptDeleteUser(A) [adminCount == 1]: expects non-2xx; model state completely unchanged."
    - "DeleteUser(B) [adminCount >= 2]: expects 204; removes B, tokens[B], and B's private playlists."
  reset: "Fresh SQLite fixture per trial."
  first_observation_point: "Immediately after DELETE /Users/{A.Id} returns."
results: []
review: pending
```
