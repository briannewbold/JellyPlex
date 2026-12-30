#!/usr/bin/env bash
# Everything here runs in a throwaway home. Never call the host service manager.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME=$tmp PATH="$tmp:$PATH"
mkdir -p "$HOME/.config/hypr"
echo '-- keep this line' > "$HOME/.config/hypr/autostart.lua"
for cmd in systemctl curl chromium swayidle hyprctl; do
  printf '%s\n' '#!/bin/bash' 'echo "${0##*/} $*" >> "$HOME/calls"' > "$tmp/$cmd"
  chmod +x "$tmp/$cmd"
done
./touch-kiosk install
./touch-kiosk autostart on
./touch-kiosk autostart on
test "$(grep -c 'JellyPlex Touch' "$HOME/.config/hypr/autostart.lua")" = 1
if ./touch-kiosk display 'bad;id' 30; then exit 1; fi
./touch-kiosk display HDMI-A-1 300
./touch-kiosk run
grep -q '^chromium --kiosk .*https://localhost:8443/touch?kiosk' "$tmp/calls"
grep -q 'Restart=always' "$HOME/.config/systemd/user/jellyplex-touch.service"
./touch-kiosk remove
test ! -e "$HOME/.config/systemd/user/jellyplex-touch.service"
grep -q 'keep this line' "$HOME/.config/hypr/autostart.lua"
! grep -q 'JellyPlex Touch' "$HOME/.config/hypr/autostart.lua"
! grep -Eq 'suspend|makemkv|jellyplex[.]service' "$tmp/calls"
echo 'Kiosk tests passed'
