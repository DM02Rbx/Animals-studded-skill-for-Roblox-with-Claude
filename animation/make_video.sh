#!/bin/bash
# Idle preview video (ffmpeg): one video per pet (front 3/4 | back, side by side), 20 s looping,
# then all pets stacked in one video.
#   bash make_video.sh <out_dir> <ID> [ID ...]
# Expects <out_dir>/<ID>/img34/f%04d.png and <out_dir>/<ID>/imgBack/f%04d.png (two render_idle.py runs,
# e.g. azimuth 35 and 215).
set -e
OUT="$1"; shift
D=20
list=()
for n in "$@"; do
  ffmpeg -y -loglevel error \
    -stream_loop -1 -framerate 30 -i "$OUT/$n/img34/f%04d.png" \
    -stream_loop -1 -framerate 30 -i "$OUT/$n/imgBack/f%04d.png" \
    -filter_complex "[0:v][1:v]hstack=inputs=2,format=yuv420p" -t $D -c:v libx264 -crf 18 -r 30 "$OUT/idle_$n.mp4"
  echo "$OUT/idle_$n.mp4"
  list+=("-i" "$OUT/idle_$n.mp4")
done
if [ "$#" -gt 1 ]; then
  ffmpeg -y -loglevel error "${list[@]}" \
    -filter_complex "vstack=inputs=$#,format=yuv420p" -c:v libx264 -crf 20 "$OUT/idles_all.mp4"
  echo "$OUT/idles_all.mp4"
fi
