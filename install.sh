#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
app="$HOME/.local/share/sd-grabber"
bin="$HOME/.local/bin"
menu="$HOME/.local/share/applications"
desktop=$(xdg-user-dir DESKTOP)
mkdir -p "$app" "$bin" "$menu"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/stream" "$tmp/sd-capture.desktop"; rmdir "$tmp"' EXIT
cc -O2 -Wall -Wextra stream.c -o "$tmp/stream" $(pkg-config --cflags --libs libusb-1.0)
install -m 755 "$tmp/stream" "$app/stream"
install -m 644 preview.py sd-capture.svg stream.c "$app/"
install -m 755 sd-preview "$bin/"
cat > "$tmp/sd-capture.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=SD Capture
Comment=Preview and record analog USB video or send it to OBS
Exec="$bin/sd-preview"
Icon=$app/sd-capture.svg
Terminal=false
Categories=AudioVideo;Video;Recorder;
DESKTOP
install -m 644 "$tmp/sd-capture.desktop" "$menu/"
if [[ -n $desktop && $desktop != "$HOME" ]]; then
    mkdir -p "$desktop"
    install -m 755 "$tmp/sd-capture.desktop" "$desktop/"
fi
echo "Installed SD Capture. Launch from the desktop or run $bin/sd-preview."
