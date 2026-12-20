#!/usr/bin/env bash
# Run as the unprivileged user on the lab host with rewind on PATH.
# Argument is a fresh, minimal root containing exactly the static /flags.
set -euo pipefail
root=${1:?usage: bash check.sh path-to-root}
test -x "$root/flags"
exec 9>"$HOME/.sq-lock"
flock -w 60 9
out=$(mktemp -d ./probe.XXXXXXXX)
echo "Evidence in $out"
sha256sum "$root/flags"
for mode in split combined; do
  rc=0
  rewind check --root "$root" --cpu host --clock exits --seed 125 \
    --schedules 16 --all --no-narrow -j 2 --timeout 10 --json \
    -- /flags "$mode" delay > "$out/$mode.json" || rc=$?
  echo "$mode check exit=$rc"
  if ((rc > 1)); then exit "$rc"; fi
done
python3 - "$out" <<'PY'
from pathlib import Path
import json, sys
for mode in ('split','combined'):
    rows = json.loads((Path(sys.argv[1]) / (mode+'.json')).read_text())['schedules']
    if sorted(r['schedule'] for r in rows) != list(range(17)):
        sys.exit('Incomplete schedule set')
    bad = []
    for r in rows:
        if r['ending'] not in ('exited:0','exited:1') or r['stop'] != 'poweroff':
            sys.exit('Inconclusive run: ' + r['id'])
        if r['ending'] == 'exited:1':
            bad.append(r['id'])
    print(mode, len(bad), 'lost updates out of', len(rows), 'first recording', rows[0]['id'])
    if mode == 'split' and not bad:
        sys.exit('Positive control failed to reveal the known loss')
    if mode == 'combined' and bad:
        sys.exit('Unexpected loss in the combined operation')
PY
