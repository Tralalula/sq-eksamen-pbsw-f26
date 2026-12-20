# Experiment workspace

Start with README.md and PROTOCOL.md. Respect the current phase and frozen campaign sheet. During independent discovery use only the assigned target, discovery prompt and property catalogue materials. Do not consult other campaigns, neighbouring repositories, shared proposals or prior results. Preserve original submissions.

Use disposable fixtures. The operator owns SSH and approves workloads. Keep raw browser profiles, VM recordings, tokens and traces outside version control. Require an observed trigger before classifying a property trial. Record uncertainty and failed controls. Keep exploratory tests separate from production changes until developer review.

## Coordinator environment

Run commands from this repository root. The coordinator prepares isolated research packets. Keep operator settings and credentials out of those packets.

### Jellyfin source

Use the local server checkout at `/media/jazzbanan/Kakao/Git/references/jellyfin` or set `JELLYFIN_SRC` to an equivalent local clone. The target is Jellyfin 12.4.0, tag `v12.4`, commit `83d0d0e7f76e23e2e085c8ff67d28b772d35967d`. Read the pinned tree independently of the checkout's current branch. Leave the working tree unchanged.

For each researcher, set `PACKET` to a new directory outside this repository. Run this in Bash and supply the same frozen scope to every researcher.

```bash
set -euo pipefail
: "${PACKET:?Set a new discovery packet path}"
src=${JELLYFIN_SRC:-/media/jazzbanan/Kakao/Git/references/jellyfin}
rev=83d0d0e7f76e23e2e085c8ff67d28b772d35967d
test "$(git -C "$src" rev-parse 'v12.4^{commit}')" = "$rev"
python3 tools/discovery.py "$PACKET"
mkdir "$PACKET/target"
git -C "$src" archive "$rev" | tar -xf - -C "$PACKET/target"
printf '%s\n' "$rev" > "$PACKET/TARGET_REVISION"
```

During Round 1, use only the exported target and discovery materials. Preserve independent submissions before consolidation. Stop after the catalogue and provenance. Wait for the next round before running tests, using the lab or changing product code.

### Model providers

The workstation has a Git-ignored `.env` in the repository root. For authorized model calls use a local dotenv loader in the coordinator process. Never display the file or credential values. Pass only the matching value to each provider client.

| Provider | Local variable |
|---|---|
| Anthropic | `ANTHROPIC_API_KEY` |
| DeepSeek | `DEEPSEEK_API` |
| OpenAI | `OPENAI_API_KEY` |

Pass `DEEPSEEK_API` explicitly as the DeepSeek client's API key. Record provider and actual model identifiers in the research provenance. If a provider is unavailable, report the missing capability by name. Keep keys out of prompts, logs, packets, SSH sessions and guests.

### Scaleway lab

Load `SCALEWAY_IP` from the local environment and pass only that setting to the lab launcher. The workstation uses SSH key authentication for `root@${SCALEWAY_IP}`. Debian 13 hosts Nix, KVM and RewindVM. The runner switches to the unprivileged `sqlab` account. Use the existing installation and strict SSH host-key verification. Keep agent forwarding disabled.

For an authorized lab round, verify the host before dispatching a workload.

```bash
: "${SCALEWAY_IP:?Set the verified lab host in your environment}"
export SCALEWAY_IP
.agents/skills/nixos-chaos-lab/scripts/lab/remote preflight
```

For RewindVM, add `$HOME/rewind-review/rewind-x86_64-linux/bin` to PATH in the remote `sqlab` shell. Use the shared `$HOME/.sq-lock` for VM execution. Run the browser workflow locally against its own disposable fixture.

## Choose a skill by the requested task

- Derive or critique candidate rules from source and tests with `$property-catalogue`.
- Generate and shrink API inputs or operation histories with `$hegel`.
- Explore visible interactions, inspect browser traces or replay a UI failure with `$bombadil`.
- Run fresh KVM guests and compare manifests with `$nixos-chaos-lab`.
- Apply and measure controlled disturbances with `$fault-injection`.
- Record an execution, replay timing-sensitive failures or fork a thread schedule with `$rewindvm`.

Use only the relevant branches. A request to explain or design a trial does not initiate a remote run.
