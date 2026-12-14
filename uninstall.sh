#!/usr/bin/env bash
# Removes what install.sh installed. Asks before deleting config and audio cache.
set -euo pipefail

if [[ -z "${HOME:-}" ]]; then
    echo "Error: HOME is not set; refusing to continue." >&2
    exit 1
fi

DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/superhexagon-tools"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/superhexagon-tools"
CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/superhexagon-tools"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

BIN_FILE="$BIN_DIR/superhexagon-tools"
DESKTOP_FILE="$APPS_DIR/superhexagon-tools.desktop"

# Ask a yes/no question; default No, also when stdin is not interactive.
ask() {
    local reply=""
    read -r -p "$1 [y/N] " reply || reply=""
    [[ -t 0 ]] || echo ""
    [[ "$reply" == "y" || "$reply" == "Y" || "$reply" == "yes" || "$reply" == "YES" ]]
}

# Remove a directory only if its path ends in /superhexagon-tools.
remove_dir() {
    local dir="$1" label="$2"
    if [[ -z "$dir" || "$dir" != */superhexagon-tools || "$dir" == "/superhexagon-tools" ]]; then
        echo "Refusing to remove unexpected path: '$dir'" >&2
        return 1
    fi
    if [[ -d "$dir" ]]; then
        rm -rf -- "$dir"
        echo "Removed $label: $dir"
    else
        echo "Not found ($label): $dir"
    fi
}

remove_file() {
    local file="$1"
    if [[ -e "$file" || -L "$file" ]]; then
        rm -f -- "$file"
        echo "Removed: $file"
    else
        echo "Not found: $file"
    fi
}

remove_dir "$DATA_DIR" "installed files"
remove_file "$BIN_FILE"
remove_file "$DESKTOP_FILE"

if [[ -d "$CONFIG_DIR" ]]; then
    if ask "Delete your config ($CONFIG_DIR)?"; then
        remove_dir "$CONFIG_DIR" "config"
    else
        echo "Kept config: $CONFIG_DIR"
    fi
else
    echo "Not found (config): $CONFIG_DIR"
fi

if [[ -d "$CACHE_DIR" ]]; then
    if ask "Delete the audio cache ($CACHE_DIR)?"; then
        remove_dir "$CACHE_DIR" "audio cache"
    else
        echo "Kept audio cache: $CACHE_DIR"
    fi
else
    echo "Not found (audio cache): $CACHE_DIR"
fi

echo ""
echo "Done. Manual step remaining:"
echo "  Remove the Steam launch option 'LD_PRELOAD=...sh_tools.so %command%' in"
echo "  Super Hexagon > Properties > General > Launch Options."
echo "  Otherwise the game may fail to start or still try to load the old library path."
