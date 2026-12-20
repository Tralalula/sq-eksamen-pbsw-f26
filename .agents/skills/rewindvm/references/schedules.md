# Schedule search and replay

## Search a small executable

Provide the unprivileged Linux x86-64 lab user with KVM, a writable recording store, RewindVM on PATH and a minimal guest root. Acquire the same lab lock for each VM operation. The bundled [control](../examples/flags.c) requires a static C toolchain. From a writable copy of the examples directory run

```bash
mkdir -p guest
gcc -Wall -Wextra -O2 -static -pthread flags.c -o guest/flags
sha256sum guest/flags
bash check.sh guest
```

[check.sh](../examples/check.sh) validates each schedule ending against the control. For a wider search use a fresh output directory and keep seed and workload fixed.

```bash
OUT=$(mktemp -d)
rc=0
flock -w 60 "$HOME/.sq-lock" rewind check --root guest --cpu host --clock exits \
  --seed 125 --schedules 64 --stall-max 5ms --all --no-narrow -j 2 \
  --timeout 10 --json -- /flags split delay > "$OUT/search.json" || rc=$?
echo "Checker exit $rc"
python3 - "$OUT/search.json" <<'PY'
import json, sys
rows = json.load(open(sys.argv[1]))['schedules']
for row in rows:
    print(row['schedule'], row['id'], row['stop'], row['ending'])
PY
```

Include schedule zero. Check for missing schedules and unexpected stop reasons. The checker compares endings to the baseline. Identical failures can produce exit 0. For this control, exit 1 from the guest indicates loss and exit 2 indicates setup failure. Choose an ID from the printed rows. For other drivers define the oracle first.

## Replay a recording and fork

Set ID to the recording identifier emitted by your own run. Run these commands on a compatible CPU under the same account.

```bash
: "${ID:?set recording ID}"
rewind log --steps "$ID"
flock -w 120 "$HOME/.sq-lock" timeout 300 rewind replay "$ID"
```

Verify identical replay. Locate the step of the last clean marker before the operation in that log. Set STEP to its numeric step and SCHEDULE to the alternative scheduling seed.

```bash
: "${STEP:?set marker step}" "${SCHEDULE:?set alternative schedule}"
flock -w 120 "$HOME/.sq-lock" timeout 180 rewind fork "$ID" "$STEP" --schedule "$SCHEDULE" --timeout 120
```

Use the emitted fork ID to inspect and replay the new recording. Retain the parent ID, step, schedule, stall limit and measured difference. Changing scheduling can also affect random draws. With the exit clock, VM exits advance virtual time. Parallel jobs run independent VMs.
