---
name: rewindvm
description: Use RewindVM to reproduce timing-sensitive failures, investigate thread interleavings, or fork an execution from a known state. Choose it for deterministic single-vCPU replay.
---

# Record and replay an execution

1. **Qualify the host.** Run `rewind doctor` and `rewind --version` as the lab user. Record CPU, clock and resource settings. Resolve any unsupported CPU or clock before proceeding. Use multicore testing for simultaneous execution and wall-clock measurements.
2. **Prepare the workload.** Put all required processes, the fixture and the driver inside the guest. For [Jellyfin](references/jellyfin.md) verify a fresh library. For a small executable use the [schedule search](references/schedules.md). Print control outcomes and a unique marker immediately before the operation of interest.
3. **Record and inspect.** Preserve the workload hash, seed, recording ID and log. Require the trigger, control and measured outcome. A clean process exit can coexist with a violated application property. Separate setup failures and timeouts.
4. **Replay and branch.** Follow the [replay commands](references/schedules.md). Confirm the original replay agrees before varying a schedule. Fork from the marker in this recording. Compare the same application observation and replay each relevant fork.
5. **Return** the input, IDs, fork step, schedules, readbacks and replay verdicts. Identify missing controls and distinguish trace divergence from a changed outcome. Keep raw recordings private.
