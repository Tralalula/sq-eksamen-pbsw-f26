#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
node exercises.mjs
check_queue() {
    local mode=$1 expected=$2 result code=0
    shift 2
    result=$(node queue.mjs "$mode" "$@" 2>&1) || code=$?
    printf '%s exit %s\n%s\n' "$mode" "$code" "$result"
    [[ $code == "$expected" ]] || return 1
    if [[ $code == 1 ]]; then
        grep -Fq 'EXPECTED FIFO mismatch [ 0 ] [ 1 ]' <<<"$result" || return 1
    fi
}
found=$(check_queue find 1) || { echo "$found"; exit 1; }
echo "$found"
blob=$(sed -n 's/^ *\.reproduceFailure("\([^"]*\)").*/\1/p' <<<"$found")
[[ -n "$blob" ]]
check_queue replay 1 "$blob"
check_queue replay-fixed 0 "$blob"
check_queue fixed 0
echo 'All exercise expectations met.'
