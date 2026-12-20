# Software Quality · Exploratory property-based testing

Can collaborating agents use generated tests and controlled disturbances to turn provisional assumptions into failures that developers can reproduce and judge?

Jellyfin 12.4.0 is the case study. The research concerns the testing method. This repository starts with no proposed properties, findings or decisions.

## Start here

See [Coordinator environment](AGENTS.md#coordinator-environment) for the pinned source export, provider variable names and configured Scaleway host.

1. Read [the protocol](PROTOCOL.md). Record the agreed scope and budgets in a copy of the [campaign sheet](templates/campaign.md). Freeze the target and evaluation criteria before discovery.
2. Give each independent researcher the same target snapshot, the discovery prompt in the protocol and the [catalogue skill](.agents/skills/property-catalogue/SKILL.md) with its references. Keep their work separate until proposals are sealed.
3. Merge proposals using the [property worksheet](.agents/skills/property-catalogue/references/worksheet.md). Choose the [operator tools](#operator-tools) needed for each selected rule.
4. Save trial records using the [report form](templates/finding.md). Record developer decisions separately. Include rejected assumptions in the analysis.

## Skill selection

Open a fresh Codex session in this repository. All six skills permit automatic selection by task. Explicit names such as `$hegel` also work. The separate discovery export includes only `$property-catalogue`. Skill selection does not grant shell or remote access.

## Operator tools

| Skill | Purpose |
|---|---|
| [Property catalogue](.agents/skills/property-catalogue/SKILL.md) | Define falsifiable rules and alternative explanations. |
| [Hegel](.agents/skills/hegel/SKILL.md) | Generate and reduce data and operation sequences. |
| [Bombadil](.agents/skills/bombadil/SKILL.md) | Exercise the visible application and collect real browser evidence. |
| [NixOS chaos lab](.agents/skills/nixos-chaos-lab/SKILL.md) | Build a locked guest and reset state between trials. |
| [Fault injection](.agents/skills/fault-injection/SKILL.md) | Measure disturbances and recovery inside disposable guests. |
| [RewindVM](.agents/skills/rewindvm/SKILL.md) | Record and fork an isolated server and HTTP client. |

The reusable runner lives inside the NixOS skill. Run the following from the repository root. The first command is local. The remaining commands contact an already provisioned operator-selected lab host. Review the [environment guide](.agents/skills/nixos-chaos-lab/references/environment.md) before first use.

```sh
python3 tools/check.py
cd .agents/skills/nixos-chaos-lab/scripts
: "${SCALEWAY_IP:?Set the verified lab host in your environment}"
export SCALEWAY_IP
./lab/remote preflight
./lab/remote demo --seed 125
# Set RUN_ID to the UUID printed by the demo.
./lab/remote fetch "$RUN_ID"
```

The demo only checks the fixture, matched wait and pause. RewindVM includes a clean server startup probe. The diagram shows the intended topology, including components to assemble for individual trials. The external server, target checkout, browser binaries, model access and Nix cache are separate prerequisites. The skills support operator-directed experiments. This repository does not launch a swarm automatically.

## Independent discovery packets

From the repository root, run `python3 tools/discovery.py ../researcher-01` for each researcher using a new destination name. This exports the prompt, catalogue skill, worksheet and seven short Markdown guides with a SHA-256 manifest. The skill routes each design question to one guide. The packet works offline without the source vaults or a PDF reader. Add the same frozen target and scope separately. The export only selects files. Use separate sessions with access restricted to their respective workspaces for actual isolation.
