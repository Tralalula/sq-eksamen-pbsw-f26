# Run Jellyfin inside RewindVM

Use a Debian x86-64 lab account with KVM, RewindVM 0.20.0 on PATH, Nix with flakes, Skopeo, Python 3, apt and dpkg. Allow space for the archive, OCI copy, expanded image and recording. Verify `rewind doctor` before recording. Use 8192 MiB guest memory so the application has space for its data.

Transfer the [fixture directory](../examples/jellyfin/) including both flake files to the lab account. Start in that directory. The [runner](../examples/jellyfin/lab/rewind/record) resolves Python and FFmpeg from the lock, downloads umoci without installing it and fetches Jellyfin by digest. To reuse a trusted local Docker archive set JELLY_ARCHIVE to its absolute path. Leave it unset for a fresh download.

```bash
set -euo pipefail
umask 077
work=$(mktemp -d "$HOME/jf.XXXXXXXX")
cp -R flake.nix flake.lock lab jelly-tests "$work/"
cd "$work"
sha256sum flake.lock lab/rewind/{test.py,record} jelly-tests/setup.py
bash lab/rewind/record
```

Use the recording ID printed by RewindVM. Inspect `rewind log --steps "$ID" | grep ' JF '`. Require a healthy server, expected version, fresh setup, four indexed episodes and `JF fixture=ready`. These checks establish readiness only.

For a selected property, use a fresh copy. Add the reviewed workload to [test.py](../examples/jellyfin/lab/rewind/test.py) after fixture readiness inside the try block. Use the existing client against guest loopback. Emit a distinct control marker, trigger confirmation, relevant responses and final readback. Avoid printing tokens. Choose the marker step from the new log and follow the [replay procedure](schedules.md). Retain recording IDs before removing transient build files.
