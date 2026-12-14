#!/usr/bin/env bash
set -euo pipefail

RAW_SPEED="${1:-0.5}"
# Normalize speed string (e.g. 0.50 -> 0.5, 1.00 -> 1) to match sh_tools.c
SPEED="$(awk -v s="$RAW_SPEED" 'BEGIN {
    if (s <= 0) exit 1;
    out = sprintf("%.4f", s);
    sub(/0+$/, "", out);
    sub(/\.$/, "", out);
    print out;
}')"

if [[ "$SPEED" == "1" ]]; then
    echo "Speed 1.0x uses the original game audio directly."
    exit 0
fi

GAME_MUSIC_DIR="${2:-$HOME/.local/share/Steam/steamapps/common/Super Hexagon/data/music}"
CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/superhexagon-tools/$SPEED"

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v rubberband >/dev/null 2>&1; then
    echo "Error: both 'ffmpeg' and 'rubberband' are required." >&2
    exit 1
fi

if [[ ! -d "$GAME_MUSIC_DIR" ]]; then
    echo "Error: Super Hexagon music directory not found: $GAME_MUSIC_DIR" >&2
    exit 1
fi

RATIO="$(awk -v s="$SPEED" 'BEGIN { printf "%.6f", 1.0 / s }')"

mkdir -p "$CACHE_DIR"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "Generating ${SPEED}x pitch-preserved music (ratio ${RATIO}x)..."

for src in "$GAME_MUSIC_DIR"/music*.dat; do
    [[ -f "$src" ]] || continue
    name="$(basename "$src")"
    dst="$CACHE_DIR/$name"
    if [[ -f "$dst" ]]; then
        echo "  [skip] $name (cached)"
        continue
    fi

    echo "  [stretch] $name..."
    ffmpeg -v error -y -f ogg -i "$src" "$TMP_DIR/in.wav"
    rubberband -q -t "$RATIO" "$TMP_DIR/in.wav" "$TMP_DIR/out.wav"
    ffmpeg -v error -y -i "$TMP_DIR/out.wav" -c:a libvorbis -q:a 6 -f ogg "$dst"
done

echo "Done! Cached in $CACHE_DIR"
