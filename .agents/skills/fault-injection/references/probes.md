# Calibrate guest faults

Use a Python 3.11+ workstation with OpenSSH and an operator-verified host key. The launcher connects to root on port 22, runs as sqlab and requires a prepared x86-64 lab with Nix and KVM permissions. From the skill directory run all seven checks in a single fresh guest.

```bash
: "${SCALEWAY_IP:?set the verified host}"
export SCALEWAY_IP
RESULT=$(mktemp)
echo "$RESULT"
./scripts/probe > "$RESULT" && python3 -m json.tool "$RESULT"
```

Check the process exit and each entry under probes. On nonzero exit inspect any returned JSON and stderr. An empty result or remote lock contention (75) gives no trial verdict. A passing calibration confirms the instrument only.

## What to inject and what to measure

| Probe | Control and perturbation | Interpretation and adaptation |
|---|---|---|
| UDP via [netem](https://man7.org/linux/man-pages/man8/tc-netem.8.html) | Send to a socket on guest loopback, add 60 ms delay, set 100% loss, remove the queue and send again. | Confirm measured latency, a timeout and recovery. Loopback affects other local traffic. For a product trial restrict shaping to a dedicated guest interface or namespace and measure each direction. Verify which interface actually carries Docker traffic. |
| TCP via [Toxiproxy](https://github.com/Shopify/toxiproxy) | Connect to the guest proxy with and without a downstream latency toxic of 100 ms. Measure receipt of a single byte after accept. Remove the toxic and reconnect. | This operates on a TCP stream. Use an application-layer proxy when selecting one request by URL. |
| Clock via [libfaketime](https://github.com/wolfcw/libfaketime) | Only a Python subprocess receives a +120 s or −90 s wall-clock offset. Compare to the parent clock and keep monotonic time unshifted. | Confirm the target actually sees the skew. A static binary, managed runtime, database or browser may use a different clock. This is a fixed offset per process, not a time jump during a request. |
| CPU via [cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html) | Give a busy Python worker 100% then 20% of one CPU. Compare CPU time consumed in roughly 1.2 s with the change in nr_throttled. | Use CPU quota on the target alone and measure the driver separately. Verify both memory ceilings equal 128 MiB. |
| Memory via cgroup v2 | Give each transient worker a 64 MiB ceiling. Establish an allocation, then put the pressure arm's high threshold just above current use. Allocate small blocks until the high counter increases or the budget is exhausted. | Record memory.high, memory.peak, memory.events and kills. This qualifies reclaim pressure. A separate OOM experiment would need its own restart and recovery oracle. |
| Capacity | Write 2 MiB to a new 1 MiB guest tmpfs. Observe errno 28, release space and retry a two-byte write. | ENOSPC is an explicit capacity failure. Check the original file and retry result independently when applying this to a cache. |
| Block I/O via [dm-flakey](https://docs.kernel.org/admin-guide/device-mapper/dm-flakey.html) | Only a new 4 MiB RAM file backs a guest loop device. Verify the backing path. Seed an 8 KiB record with A, perform direct I/O via a temporary mapping, remove the mapping and reread the entire record below it. | Compare the system call outcome with actual contents. An error, a silently dropped write and a mixed record are distinct outcomes. |

### Interpreting the storage experiment

Each letter below stands for a whole 4 KiB half. The check compares all 8,192 bytes. A separate clean read verifies the starting state on every attempt.

| Mapping | Operation | Expected syscall | Expected contents |
|---|---|---|---|
| Linear | Write BB | Success | BB |
| Read error | Read AA | EIO | AA |
| Write error | Write BB | EIO | AA |
| Drop writes | Write BB | Success | AA |
| First half linear, second half dropped | Write BB | Success | BA |

The last mapping creates the observable result of a torn logical record. It deliberately splits two ranges. It establishes nothing about sector atomicity, SSD firmware, fsync durability, real power failure or whether a specific database tolerates torn pages.

For application tests, log the affected PID, device or connection, start and end times, workload progress and final state. Measure outside the constrained worker. Keep storage faults on a dedicated guest scratch volume. Verify recovery after removing the disturbance.
