# Browser workflow

## Prepare

Use a disposable application and fresh browser profile. Restrict its network access separately from the navigation rules. If setting `--allow-url`, explicitly include every allowed origin, including the starting origin. Keep traces private.

Set `B` to an absolute executable path. To install the pinned Linux x64 build in a writable working directory, run the following with Bash.

```bash
set -eu
mkdir -p .tools
B="$PWD/.tools/bombadil"
curl -fLSs https://github.com/antithesishq/bombadil/releases/download/v0.9.0/bombadil-x86_64-linux -o "$B"
echo "8c5d4a2963a2856931f3251630c5627b8b5e84cd1c5f02f0198f6db23c00b7a4  $B" | sha256sum -c -
chmod +x "$B"
"$B" --version
google-chrome --version
```

For tool calibration only, use a writable copy of [examples](../examples/) with Python 3.10+ and Chrome. Run `BOMBADIL="$B" python3 run.py` to check a broken, corrected and unreachable interaction plus replay. The script starts a local HTTP server and a disposable Chrome instance. Its temporary traces expire at exit.

## Write a specification for the target

Start from [ui.ts](../examples/ui.ts). Replace all fixture selectors, step conditions and expectations. Keep actions and observations distinct.

- In `extract`, return serializable fields from the actual page. Preserve a stable item identity, the latest requested value, progress and the visible value. Represent missing elements explicitly. Never infer the expected value from the element under test.
- Use `registerCustomAction` to perform one user interaction. In `actions`, offer it only when the intended element is present, visible and enabled. Use `weighted` to favour steps that reach the trigger. Keep a Wait action available while work is pending.
- Export a named `always` rule with an explicit eligibility guard. Check a settled state for both the requested value and absence of stale values. For bounded progress use `eventually(...).within(...)` with cancellation on superseding actions. Include a separate deadline if a missing completion would otherwise disable the check forever.
- Inspect a short trace before longer exploration. If a necessary action is absent, inspect the snapshot and action guards. For syntax and additional patterns run `"$B" skill show writing-specifications`.

## Capture and inspect

Set URL to the disposable origin and SPEC to the actual specification. Use a fresh private output directory per trial.

```bash
: "${URL:?set the disposable origin}" "${SPEC:?set the specification path}"
umask 077
OUT=$(mktemp -d)
echo "$OUT"
rc=0
"$B" browser test --headless --time-limit 30s --exit-on-violation \
  --output-path "$OUT/original.bin" "$URL" "$SPEC" || rc=$?
case $rc in 0|2) ;; *) echo "Browser run failed ($rc)" >&2; exit "$rc";; esac
"$B" trace "$OUT/original.bin" --json > "$OUT/states.jsonl"
```

Find the first matching name under `metadata.violations`. Inspect preceding `metadata.snapshots` for the expected trigger and the last correct state. Count eligible observations separately from trials. For visual inspection run `"$B" browser inspect "$OUT/original.bin"`. Match screenshots to observations by timestamp.

## Reproduce and shrink

Reset the backend before each command. Keep the driver, browser options, origin, specification and fixture identical. Reapply any measured disturbance independently. Replay controls the action sequence only.

```bash
rc=0
"$B" browser test --headless --reproduce "$OUT/original.bin" \
  --output-path "$OUT/replay.bin" "$URL" "$SPEC" || rc=$?
echo "Replay exit $rc"
"$B" trace "$OUT/replay.bin" --json > "$OUT/replay.jsonl"
```

If the trigger and violation match, reset again and run the reducer.

```bash
"$B" browser shrink --headless --trace "$OUT/original.bin" \
  --output-path "$OUT/small.bin" "$URL" "$SPEC"
```

Replay the reduced trace on a fresh fixture. Keep the smallest sequence that preserves the trigger and outcome. For classical swarm testing compare matched `browser fuzz` campaigns with and without `--swarm`. See [campaign.py](../examples/campaign.py) for collecting per-run traces. Inspect enabled actions because a subset can remove the trigger.
