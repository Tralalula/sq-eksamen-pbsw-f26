# Round 1 Discovery Provenance & Sealed Submissions

- **Campaign ID**: `jf12.4-r1-2026-12-20`
- **Target**: Jellyfin Server 12.4.0 (`v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`)
- **Archive SHA-256**: `f3e7fd4066fca2083a0408dde9303a0cc5a8f0b61a26965ec9ccf23f37f4a8be`
- **Sealed timestamp (UTC)**: `2026-12-20T18:45:00Z`
- **Hash manifest**: [SHA256SUMS](SHA256SUMS)

All six Round 1a submissions in `discovery/submissions/` are preserved verbatim and unmodified from their independent isolated runs. No researcher had access to any other researcher's workspace, the campaign repository, prior experiments, external issue trackers, or the web.

## Round 1a — Independent Researchers

| Researcher ID | Provider | Requested Model | Actual Model Returned | Perspective | Start (UTC) | End (UTC) | Turns / Tools | Output Bytes | Submission SHA-256 | File |
|---|---|---|---|---|---|---|---:|---:|---|---|
| `researcher-01` | Anthropic | `claude-opus-5-5` | `claude-opus-5-5` | Security, auth, access control, multi-user isolation, sessions, QuickConnect, policies | `2026-12-20T18:35:51Z` | `2026-12-20T18:39:38Z` | 31 / 42 | 32,845 | `8ee108c67950f1fe5b144fdf0123ff7690adf660b3d31e98f1c510014ba1cfaf` | [researcher-01.md](submissions/researcher-01.md) |
| `researcher-02` | OpenAI | `gpt-5.5` | `gpt-5.5-2026-04-23` | Stateful lifecycles, library/metadata/NFO, collections, playlists, user data & persistence | `2026-12-20T18:36:04Z` | `2026-12-20T18:39:18Z` | 32 / 50 | 46,893 | `5c50d71b8a15334441a44d47949c26a516b185f8d2ea84c3a6d8eb26157cef0b` | [researcher-02.md](submissions/researcher-02.md) |
| `researcher-03` | DeepSeek | `deepseek-v4-pro` | `deepseek-v4-pro` | Media pipelines, streaming, transcoding/HLS, seeking, naming/parsing, subtitles, Trickplay & cleanup | `2026-12-20T18:39:31Z` | `2026-12-20T18:43:01Z` | 24 / 36 | 41,586 | `9783f63586c3b7e68e4cf1e6869bb1515247ce66e431ab04ab2e04d4f5d7141a` | [researcher-03.md](submissions/researcher-03.md) |
| `researcher-04` | Google Gemini | Antigravity `research` subagent | Gemini (inherited coordinator model, conv `d033ca27`) | Real-time & collaborative workflows: SyncPlay, sessions, playback reporting, Live TV/DVR, Scheduled Tasks, WebSockets | `2026-12-20T18:35:32Z` | `2026-12-20T18:43:08Z` | isolated subagent | 72,717 | `7b15f63b12f4825accfb267cd46e5c745a98051cb361995789aae88f6429c143` | [researcher-04.md](submissions/researcher-04.md) |
| `researcher-05` | OpenAI | `gpt-5.4` | `gpt-5.4-2026-03-05` | Query, search, filtering, pagination, sorting, API serialization, backup/restore, config, plugins | `2026-12-20T18:38:08Z` | `2026-12-20T18:40:08Z` | 10 / 38 | 30,587 | `221ee8f4fecd12c25937b05253ec7292d9df25e7ac660d91355f91adff6bd321` | [researcher-05.md](submissions/researcher-05.md) |
| `researcher-06` | Google Gemini | Antigravity `research` subagent | Gemini (inherited coordinator model, conv `fb8cb7d7`) | Adverse conditions, concurrency, crash/restart recovery, storage/I/O faults, cancellation, atomicity | `2026-12-20T18:35:32Z` | `2026-12-20T18:44:14Z` | isolated subagent | 81,102 | `855b559ead40502062bc4dd57db5b9cb67e8a4545c40e5deeff379a1a1fe2f0f` | [researcher-06.md](submissions/researcher-06.md) |

### Operational notes & provider incidents during Round 1a

1. **Anthropic API usage limit**: The initial `researcher-05` attempt on Anthropic `claude-sonnet-5-5` ran 23 read-only exploration turns (1m21s) before returning HTTP 400 (`"You have reached your specified API usage limits. You will regain access on 2027-01-01 at 00:00 UTC."`). `researcher-01` (`claude-opus-5-5`) completed cleanly before the limit blocked further Anthropic calls. `researcher-05` was immediately reassigned to OpenAI `gpt-5.4` (`gpt-5.4-2026-03-05`) on its untouched isolated packet `/tmp/discovery-packets/researcher-05`. Because Anthropic quota was exhausted for this key, Round 1b cross-model critique uses OpenAI (`gpt-5.5`), DeepSeek (`deepseek-v4-pro`), and Gemini (coordinator/subagent) while maintaining strict cross-provider review (no provider critiques its own proposals).
2. **DeepSeek completion-token adjustment**: The first `researcher-03` run on DeepSeek `deepseek-v4-pro` reached turn 32/32 with `finish=length` and empty `content` because `max_tokens=8192` was consumed by internal reasoning tokens before writing the final Markdown worksheets. `max_tokens` was raised to `32768` and `researcher-03` was re-run from scratch in its isolated packet, completing cleanly in 24 turns (36 tool calls, 41,586 bytes).
3. **Full SHA-256 verification**: Run `cd discovery && sha256sum -c SHA256SUMS` to verify integrity of all sealed submissions.

## Independent Convergence Observed Before Shared Review

Before any cross-researcher sharing or critique occurred, multiple independent researchers converged on the same underlying Jellyfin 12.4.0 invariants:

1. **Cross-user session isolation under shared/forged `DeviceId`**: Independently discovered by `researcher-01` (Anthropic `claude-opus-5-5`, `RESEARCHER-01-P04`) and `researcher-04` (Gemini, `RESEARCHER-04-P02`).
2. **Scheduled task queue loss on unrelated task completion & single-flight exclusion**: Independently discovered by `researcher-04` (Gemini, `RESEARCHER-04-P04`) and `researcher-06` (Gemini, `RESEARCHER-06-P06`).
3. **Administrator survival invariant (`>= 1` enabled admin)**: Independently investigated from distinct attack/mutation paths by `researcher-01` (Anthropic `claude-opus-5-5`, `RESEARCHER-01-P05`: lockout path disabling sole admin) and `researcher-06` (Gemini, `RESEARCHER-06-P05`: concurrent admin deletion/demotion & rejected `DELETE /Users/{id}` side effects).
4. **Full-system backup & restore integrity**: Independently examined from complementary angles by `researcher-05` (OpenAI `gpt-5.4`, `RESEARCHER-05-P01/P04/P05`: path confinement, scan guard, corrupt-row skipping) and `researcher-06` (Gemini, `RESEARCHER-06-P02`: partial-failure restore atomicity & `PRAGMA foreign_keys` pool hygiene).
5. **Transcoding stream / process teardown**: Independently examined from complementary layers by `researcher-03` (DeepSeek `deepseek-v4-pro`, `RESEARCHER-03-P05`: `ProgressiveFileStream.Dispose` idempotency) and `researcher-06` (Gemini, `RESEARCHER-06-P07`: `TranscodeManager` cancellation/exit race & HLS segment lock cleanup).

## Round 1b — Cross-Model Peer Critique Provenance

All 42 sealed proposals were code-verified and adversarially audited against the pinned Jellyfin 12.4.0 source tree by a different model provider (zero self-critique):

| Critic ID | Provider | Actual Model Returned | Audited Submissions | Start (UTC) | End (UTC) | Turns / Tools | Output Bytes | Critique SHA-256 | File |
|---|---|---|---|---|---|---|---:|---|---|
| `critic-openai-a` | OpenAI | `gpt-5.5-2026-04-23` | `researcher-01` (Anthropic), `researcher-04` (Gemini) | `2026-12-20T18:47:45Z` | `2026-12-20T18:49:53Z` | 13 / 46 | 37,652 | `b6d8aca17b632580f76d250829ff731c9e4d9f172cce69641431ca287d401078` | [critic-openai-a.md](critiques/critic-openai-a.md) |
| `critic-deepseek` | DeepSeek | `deepseek-v4-pro` | `researcher-02` (OpenAI), `researcher-05` (OpenAI) | `2026-12-20T18:47:57Z` | `2026-12-20T18:52:44Z` | 22 / 39 | 40,768 | `c569bd7baca552506dd914d0493bc5ba7b50c509f9b1cd68e715994a57906c90` | [critic-deepseek.md](critiques/critic-deepseek.md) |
| `critic-openai-b` | OpenAI | `gpt-5.4-2026-03-05` | `researcher-03` (DeepSeek), `researcher-06` (Gemini) | `2026-12-20T18:48:06Z` | `2026-12-20T18:50:22Z` | 6 / 44 | 43,477 | `8b1e11595de5f9f87264452f564c45060152219c5dddfad517c69db5bb20e056` | [critic-openai-b.md](critiques/critic-openai-b.md) |

## Consolidated Catalogue

All 42 sealed proposals and 3 cross-model critique reports were consolidated by the coordinator into [../property-catalog.md](../property-catalog.md) (32 active properties `PROP-01`–`PROP-32` across 3 priority tiers, including a Top-6 Round 2 Execution Shortlist, plus explicit disposition of every deferred/subsumed proposal).
