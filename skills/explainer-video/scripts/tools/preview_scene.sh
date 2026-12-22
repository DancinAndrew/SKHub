#!/usr/bin/env bash
# Low-quality render of one narrated scene + a contact sheet for review.
# Usage: ev preview episodes/001-attention/scenes/p1_s0_hook.py P1S0Hook [secs_between_frames]
set -euo pipefail
cd "${EXPLAINER_HOME:?run through the ev driver}"
file="$1"; scene="$2"; step="${3:-4}"
name="$(basename "$file" .py)"
# per-episode media and sheets: scene file names (p1_s0_hook.py …) repeat across episodes
ep="$(basename "$(dirname "$(dirname "$file")")")"
media="media/$ep"
.venv/bin/manim -ql --disable_caching --media_dir "$media" "$file" "$scene" 2>&1 | grep -E "Error|Traceback|rror:|LAYOUT|LayoutError|File ready" || true
mp4="$(ls "$media"/videos/"$name"/480p*/"$scene".mp4)"
mkdir -p "preview/$ep"
sheet="preview/$ep/${scene}_sheet.png"
ffmpeg -loglevel error -y -i "$mp4" -vf "fps=1/${step},scale=427:-1,tile=4x5:padding=4:color=gray" -frames:v 1 "$sheet"
echo "$scene: $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$mp4")s -> $sheet"
