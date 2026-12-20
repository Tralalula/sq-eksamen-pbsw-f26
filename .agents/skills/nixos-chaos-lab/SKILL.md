---
name: nixos-chaos-lab
description: Use the NixOS lab to launch fresh KVM guests, run isolated Jellyfin scenarios, retrieve manifests or compare repeated trials on a dedicated host.
---

# Run a disposable trial

1. **Select the host.** Start in the bundled [scripts directory](scripts/) inside a Git checkout. Set `SCALEWAY_IP` to the verified operator-selected host. For a new host or workload follow [provisioning and pinning](references/environment.md). Keep SSH credentials with the operator.
2. **Check readiness.** Run `./lab/remote preflight`. Confirm KVM access, memory, disk and host identity. Run one timed scenario at a time.
3. **Choose a scenario.** Use `fixture` for generated HTTP reads, `wait` for an undisturbed interval or `pause` to verify suspension and recovery. Use `./lab/remote demo --seed 125` for all three in separate guests. Save the UUID under the printed results path even if a trial fails.
4. **Retrieve results.** Set RUN_ID to that UUID. Run `./lab/remote fetch "$RUN_ID"`. Inspect `lab/fetched/$RUN_ID/manifest.json`. Check the image ID, fresh boot ID, read-only shares and network interfaces. Require a qualifying attempt and the actual assertion or state transition for each claimed outcome.
5. **Compare repeats.** For two complete demos run `./lab/compare FIRST/manifest.json SECOND/manifest.json` with assertions enabled. Check individual scenarios directly. Return manifest paths, condition, observations and any mismatch. Report setup failures separately.
