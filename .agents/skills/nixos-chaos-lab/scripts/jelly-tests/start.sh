#!/bin/bash
set -eu
dir=$(mktemp -d)
mkdir -p "$dir/Beacon/Season 01"
for n in 1 2 3 4; do
 ffmpeg -loglevel error -f lavfi -i "color=c=blue:s=320x180:r=10" -f lavfi -i "sine=frequency=${n}00" -t 180 -c:v libx264 -preset ultrafast -c:a aac -movflags +faststart "$dir/Beacon/Season 01/Beacon S01E0$n.mp4"
 if [[ ${1:-} == --subtitles ]]; then
   printf '1\n00:00:02,000 --> 00:00:04,000\nE%s-early\n\n2\n00:00:12,000 --> 00:00:14,000\nE%s-middle\n\n3\n00:00:22,000 --> 00:00:24,000\nE%s-late\n\n' "$n" "$n" "$n" > "$dir/Beacon/Season 01/Beacon S01E0$n.eng.srt"
 fi
done
echo "$dir"
mounts=()
if [[ -n ${SQ_MUSIC:-} ]]; then mounts=(-v "$SQ_MUSIC:/music:ro"); fi
docker run -d --rm "${mounts[@]}" --name sq-property-124 -p 127.0.0.1:18124:8096 -v "$dir:/media:ro" jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771
