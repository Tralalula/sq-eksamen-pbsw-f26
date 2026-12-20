# Provision and extend the lab

## New host only

Use a dedicated Debian 13 x86-64 host with KVM, at least 12 GiB available memory, free storage and outbound HTTPS. On the workstation use Python 3.11+, Git and OpenSSH. Verify the SSH host key independently and register it in known_hosts. The runner connects to root on port 22 without agent forwarding and executes trials as sqlab.

Bootstrap installs packages, creates the lab account and applies a default-drop inbound firewall. Review [bootstrap](../scripts/lab/bootstrap), existing listeners and access requirements with the operator. Run `./lab/remote bootstrap` only for authorized provisioning. Keep a second SSH connection open and verify access afterwards. Skip provisioning on an existing lab.

## Trial boundary

Only the paths in [inputs](../scripts/lab/inputs) and generated revision metadata enter each source copy. Only flake.nix, guest.nix and flake.lock enter the Nix source. The dedicated host's Nix store and the trial inputs are exported read-only via 9p. Keep the entire store free of secrets. QEMU requires KVM and has no network card. Docker runs only inside NixOS. Every boot starts with a new tmpfs root, including Docker storage. The runner reads a small JSON result over the second serial port and discards console output. This is for reviewed fixtures, not hostile guests.

A per-account lock serializes runs. Each VM has a 480 second limit. SIGINT, HUP and TERM unwind the runner and kill its VM. After a crash cleanup removes only ~/.sq-trial under the lock. Builds, downloaded artifacts, source snapshots and results survive. Use a new demo for an independent repeat. Cached builds never supply trial results.

## What is fixed

The immutable nixpkgs release URL and NAR hash pin the guest kernel, Docker, Node, Python, FFmpeg and host QEMU. Debian tools, CPU, timing and scheduling can vary. Skopeo fetches the image by the digest in start.sh. The guest verifies the loaded amd64 config ID before substituting it for the digest in the launcher's Docker call. This handles loss of repository digests in Docker archives. The four Linux x64 npm tarballs are selected from package-lock.json and checked against SHA-512 before extraction without lifecycle scripts. The guest loads libhegel explicitly and imports the JS package. There is no npm install during a trial.

A missing source revision means the checkout has no commit. Preserve the manifest input hashes. Use `./lab/remote cleanup` only for abandoned scratch state under the lab lock.

## Extend the workload

For a new scenario add its name to [run](../scripts/lab/run), implement the operation in [the driver](../scripts/jelly-tests/checks.mjs) or [trial.py](../scripts/lab/trial.py) and define the qualifying observation. Keep demo membership and [comparison expectations](../scripts/lab/compare) consistent. Add any reviewed fixture files to the input list. Match build, seed, starting data and tools across controls.

For a correction, add a reviewed build choice and pair its immutable registry digest with its amd64 config ID and expected API version. Select the corresponding launcher and preserve the original. For another workload extend the input allowlist, package selection and guest setup, define named conditions and expected observations, and keep the VM boundary. Compare matching seeds, scenarios and tools. IDs, clocks, elapsed milliseconds and shrink counts can vary.
