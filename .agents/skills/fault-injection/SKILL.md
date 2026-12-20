---
name: fault-injection
description: Use controlled fault injection to test recovery from network disruption, clock offsets, resource pressure, storage exhaustion or I/O errors in a disposable guest.
---

# Measure an intervention

1. **Specify the contrast.** Select one disturbance from the [fault recipes](references/probes.md). Fix the workload, clean control, intervention window, required measurement and recovery oracle. Define a missed trigger before testing.
2. **Choose the scope.** For tool calibration run the bundled [launcher](scripts/probe) using the prerequisites and commands in the recipes. For an application trial adapt the selected probe inside the reviewed guest workload. Verify the affected process, connection or disposable volume belongs to the guest. Never run the guest script on the host.
3. **Measure the effect.** Record baseline, actual disturbance, target progress and recovery. Confirm the application experienced the intended condition. Count a missed window or failed setup separately from a qualified pass.
4. **Report** the control, input hashes, boot IDs, measurements, readback and cleanup outcome. If both conditions violate the rule, investigate the common cause. For visible evidence, align the application capture with measured injection and release times.
