# Campaign — Jellyfin 12.4.0 Round 1 Property Discovery

## Campaign metadata

- **Campaign ID**: `jf12.4-r1-2026-12-20`
- **Date**: 2026-12-20
- **Owner / Coordinator**: Coordinator session (Antigravity / Gemini)
- **Freeze timestamp (UTC)**: `2026-12-20T18:36:00Z`
- **Protocol SHA-256 (`PROTOCOL.md`)**: `e842b0e1b118c5267a631b056d48b70f391a641e9dd309a1e414fcd67cec1ac0`
- **Current phase**: Round 1 — Independent discovery, sealed archival, cross-model peer critique, and consolidation into `property-catalog.md`. No test execution, fault injection, remote lab runs, or target modifications in this round.

## Target and fixture identity

- **Target repository**: Jellyfin Server (local checkout `/media/jazzbanan/Kakao/Git/references/jellyfin`, working tree untouched)
- **Target version / tag**: Jellyfin 12.4.0 (`v12.4`)
- **Source revision**: `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`
- **Exported source archive SHA-256**: `f3e7fd4066fca2083a0408dde9303a0cc5a8f0b61a26965ec9ccf23f37f4a8be`
- **Image digest / fixture identity**: Not applicable in Round 1 (static source & test discovery only; execution fixtures deferred to Round 2).

## Scope, exclusions and evidence

- **Allowed features / codebase scope**: Entire pinned Jellyfin 12.4.0 server source tree (`Jellyfin.Api`, `Jellyfin.Data`, `Jellyfin.Server`, `Jellyfin.Server.Implementations`, `Emby.Naming`, `Emby.Photos`, `Emby.Server.Implementations`, `MediaBrowser.Common`, `MediaBrowser.Controller`, `MediaBrowser.LocalMetadata`, `MediaBrowser.MediaEncoding`, `MediaBrowser.Model`, `MediaBrowser.Providers`, `MediaBrowser.XbmcMetadata`, `src/`, `tests/`, `fuzz/`, and in-repo configuration/documentation).
- **Exclusions**:
  - No execution of tests, harnesses, or Jellyfin server instances.
  - No fault injection or remote Scaleway lab / RewindVM runs.
  - No modifications to Jellyfin source code.
  - No consultation of external bug trackers, CVEs, known issues, web search, prior experiments, or neighbouring repositories.
- **Evidence supplied to each independent researcher**:
  - Isolated directory `/tmp/discovery-packets/researcher-0N` generated via `python3 tools/discovery.py` (containing `AGENTS.md`, `SHA256SUMS`, `.agents/skills/property-catalogue/SKILL.md`, `agents/openai.yaml`, and all 7 reference guides).
  - Unmodified `target/` extracted from commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`, plus `TARGET_REVISION` and identical `SCOPE.md`.

## Agent roles, models, settings and separation method

### Round 1a — Independent discovery (6 isolated researchers across 4 model families)

| Researcher ID | Provider | Model ID | Assigned perspective (non-restrictive) | Separation mechanism |
|---|---|---|---|---|
| `researcher-01` | Anthropic | `claude-opus-5-5` | Security, authentication, access control, multi-user isolation, sessions, QuickConnect, API keys & policies | Dedicated Python tool-loop process strictly jailed to `/tmp/discovery-packets/researcher-01`; no web/network tools; fresh context |
| `researcher-02` | OpenAI | `gpt-5.5` (`gpt-5.5-2026-04-23`) | Stateful lifecycles, library scanning/refresh, metadata/NFO, collections, playlists, user data & persistence | Dedicated Python tool-loop process strictly jailed to `/tmp/discovery-packets/researcher-02`; no web/network tools; fresh context |
| `researcher-03` | DeepSeek | `deepseek-v4-pro` | Media pipelines, streaming, transcoding/HLS, seeking/byte-ranges, naming/parsing, subtitles, Trickplay, images & resource cleanup | Dedicated Python tool-loop process strictly jailed to `/tmp/discovery-packets/researcher-03`; no web/network tools; fresh context |
| `researcher-04` | Google Gemini | Antigravity `research` subagent | Real-time & collaborative workflows: SyncPlay, playback reporting, remote control, Live TV/DVR timers, scheduled tasks & WebSockets | Fresh `research` subagent strictly instructed to read only `/tmp/discovery-packets/researcher-04`; read-only sandbox; no cross-agent contact |
| `researcher-05` | Anthropic | `claude-sonnet-5-5` | Query/search/filtering/pagination/sorting contracts, API serialization, backup/restore, system configuration, plugins & cross-component invariants | Dedicated Python tool-loop process strictly jailed to `/tmp/discovery-packets/researcher-05`; no web/network tools; fresh context |
| `researcher-06` | Google Gemini | Antigravity `research` subagent | Adverse conditions, concurrency/interleavings, crash/restart recovery, I/O & storage faults, cancellation, timeouts & atomicity | Fresh `research` subagent strictly instructed to read only `/tmp/discovery-packets/researcher-06`; read-only sandbox; no cross-agent contact |

### Round 1b — Cross-model peer critique (after sealing Round 1a submissions)

No provider critiques its own proposals:
- `critic-anthropic` (`claude-opus-5-5`): Critiques `researcher-02` (OpenAI), `researcher-03` (DeepSeek), and `researcher-04` (Gemini) against the pinned source tree.
- `critic-openai` (`gpt-5.5`): Critiques `researcher-01` (Anthropic), `researcher-05` (Anthropic), and `researcher-06` (Gemini) against the pinned source tree.
- `critic-deepseek` (`deepseek-v4-pro`): Holistic adversarial audit of merged candidates (checking oracle soundness, alternative legitimate explanations, missing domain exceptions, and coverage gaps) against the pinned source tree.

## Time, token and cost limits per phase

- **Round 1a (per external API researcher)**: Up to 35 tool-use turns (read-only codebase inspection), target 5–7 proposals per researcher, hard wall-clock budget of 15 minutes per researcher (run in parallel).
- **Round 1a (per Gemini subagent)**: Fresh read-only research session, target 5–7 proposals per researcher.
- **Round 1b (per cross-model critic)**: Up to 20 tool-use turns verifying cited symbols/paths and challenging oracles, hard wall-clock budget of 10 minutes per critic.
- **Round 2 (Execution/Reduction/Review)**: Not started in this round; budgets deferred to Round 2 campaign freeze.

## Selection rubric, tie rule and cap

Per [PROTOCOL.md](PROTOCOL.md):
- **User impact (`0–2`)**: `0` = minor/cosmetic; `1` = noticeable feature breakage or UX degradation; `2` = security/isolation violation, data loss/corruption, unrecoverable hang/resource leak, or core user-contract breach.
- **Strength of expected behaviour (`0–2`)**: `0` = speculative; `1` = inferred from callers/implementation conventions; `2` = documented contract, explicit test/spec invariant, or fundamental domain law supported by source evidence.
- **Feasibility of an independent check (`0–2`)**: `0` = requires intrusive internals or ambiguous oracle; `1` = testable with controlled harness, fault injection, or schedule control (`$fault-injection` / `$rewindvm` / `$bombadil`); `2` = clean black-box/stateful oracle (`$hegel` / `$bombadil` / `$nixos-chaos-lab`) with unambiguous trigger evidence.
- **Total score**: `0–6`.
- **Tie-break**: Stable property ID (`PROP-01`, `PROP-02`, ... in ascending numeric order).
- **Cap**: All validated properties are retained in `property-catalog.md` across priority tiers; the **Primary Round-2 Execution Shortlist** is capped at **6 properties** per protocol default, with all remaining ranked and deferred/rejected candidates preserved with explicit rationale.

## Execution parameters (deferred to Round 2)

- Inputs/seeds, paired conditions, repetition count, per-trial timeout, reduction budget, fork limit, stopping conditions, and developer reviewer identities will be frozen prior to Round 2 execution.

## Proposal hashes, catalogue freeze and selected property revisions

Recorded in [discovery/PROVENANCE.md](discovery/PROVENANCE.md) and [discovery/SHA256SUMS](discovery/SHA256SUMS) immediately after Round 1a sealing and updated upon Round 1b consolidation.

## Deviations from default protocol template

1. **2026-12-20T18:36:00Z — Researcher count & proposal volume**: `PROTOCOL.md` suggests 3 researchers and up to 5 proposals each as a default. Per user instruction to maximize diversity of reasoning across Anthropic, DeepSeek, OpenAI, and Gemini and produce a comprehensive catalogue, this campaign expands Round 1a to 6 independent researchers (4 model providers) targeting 5–7 proposals each, followed by a 3-model cross-critique round (Round 1b). Impact: higher coverage across Jellyfin's diverse subsystems and stronger independent convergence signal, while preserving the protocol's 0–6 scoring rubric and top-6 execution shortlist cap.
2. **2026-12-20T18:37:41Z — Anthropic API usage limit reached mid-Round 1a**: `researcher-05` (`claude-sonnet-5-5`) hit Anthropic's account usage limit on turn 23 (`HTTP 400: You have reached your specified API usage limits`). `researcher-01` (`claude-opus-5-5`) completed cleanly before the limit blocked further Anthropic calls. `researcher-05` was reassigned to OpenAI `gpt-5.4` (`gpt-5.4-2026-03-05`) on its untouched isolated packet, and Round 1b cross-model critique was executed across OpenAI (`gpt-5.5`, `gpt-5.4`) and DeepSeek (`deepseek-v4-pro`) while preserving strict cross-provider review (no provider critiqued its own proposals).
3. **2026-12-20T18:39:13Z — DeepSeek completion-token budget**: `researcher-03` (`deepseek-v4-pro`) initially exhausted `max_tokens=8192` inside internal reasoning on turn 32 (`finish=length`, empty content). `max_tokens` was increased to `32768` and `researcher-03` was re-run cleanly from scratch in its isolated packet.
