#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/superhexagon-tools"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/superhexagon-tools"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -rf "$DATA_DIR" "$BIN_DIR/superhexagon-tools" "$APPS_DIR/superhexagon-tools.desktop"
    echo "Uninstalled superhexagon-tools."
    echo "Config ($CONFIG_DIR) and audio cache (~/.cache/superhexagon-tools) were kept."
    exit 0
fi

# Always build the helper library from source (nothing prebuilt is shipped).
read -r -a CC_CMD <<< "${CC:-gcc}"
if ! command -v "${CC_CMD[0]}" >/dev/null 2>&1; then
    cat >&2 <<EOM
Error: no C compiler found ('${CC_CMD[0]}'). It is needed to build sh_tools.so.
Install one, then run ./install.sh again:
  Arch / Manjaro:      sudo pacman -S base-devel     (or just: gcc)
  Debian / Ubuntu:     sudo apt install build-essential
  Fedora:              sudo dnf install gcc glibc-devel
EOM
    exit 1
fi

BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT

echo "Building sh_tools.so..."
if ! "${CC_CMD[@]}" -O2 -shared -fPIC -Wall -Wextra -o "$BUILD_DIR/sh_tools.so" "$SCRIPT_DIR/sh_tools.c" -ldl; then
    echo "" >&2
    echo "Error: building sh_tools.so failed (see the compiler output above)." >&2
    echo "The C library development headers may be missing (build-essential / base-devel / glibc-devel)." >&2
    exit 1
fi

mkdir -p "$DATA_DIR" "$CONFIG_DIR" "$BIN_DIR" "$APPS_DIR"

install -m 755 "$BUILD_DIR/sh_tools.so" "$DATA_DIR/sh_tools.so"
install -m 755 "$SCRIPT_DIR/app.py" "$DATA_DIR/app.py"
install -m 755 "$SCRIPT_DIR/prep_audio.sh" "$DATA_DIR/prep_audio.sh"

cat > "$BIN_DIR/superhexagon-tools" <<EOF
#!/usr/bin/env bash
exec "$DATA_DIR/app.py" "\$@"
EOF
chmod +x "$BIN_DIR/superhexagon-tools"

cat > "$APPS_DIR/superhexagon-tools.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Super Hexagon Tools
Comment=Auto-Deafen and Practice Speedhack for Super Hexagon
Exec=$BIN_DIR/superhexagon-tools
Terminal=false
Categories=Game;Utility;
EOF

echo ""
echo "Installed superhexagon-tools!"
echo ""
echo "1. Add this to Super Hexagon's Steam Launch Options:"
echo "   LD_PRELOAD=$DATA_DIR/sh_tools.so %command%"
echo ""
echo "2. Launch the app from your app launcher ('Super Hexagon Tools') or terminal:"
echo "   superhexagon-tools"
