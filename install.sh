#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
movies='' smb='' lan='' terminal=no power=no check=no
while (($#)); do
  case "$1" in
    --movies) movies=${2:?Missing library path}; shift ;;
    --smb) smb=${2:?Missing SMB URI}; shift ;;
    --lan) lan=${2:?Missing private CIDR}; shift ;;
    --terminal) terminal=yes ;;
    --power) power=yes ;;
    --check) check=yes ;;
    -h|--help) echo "Usage: ./install.sh [--movies DIR] [--smb smb://user@host/share] [--lan CIDR] [--terminal] [--power] [--check]"; exit ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
fail() { echo "$*" >&2; exit 1; }
(( EUID != 0 )) || fail 'Run as your Omarchy desktop user.'
user=$(id -un)
[[ $user =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ && $HOME =~ ^/[a-zA-Z0-9_./-]+$ ]] || fail 'Unsupported account or home path.'
for tool in python pacman yay systemctl; do command -v "$tool" >/dev/null || fail "Missing $tool"; done
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
/usr/bin/python configure.py "$movies" "$smb" "$lan" "$terminal" "$power" > "$tmp/settings.json"
cat "$tmp/settings.json"
for file in systemd/*; do
  sed "s|@USER@|$user|g;s|@HOME@|$HOME|g;s|@UID@|$UID|g" "$file" > "$tmp/${file##*/}"
done
packages=(jellyfin-server jellyfin-web ffmpeg python-pam python-aiohttp libnotify psmisc util-linux acl openssl foot gvfs-smb python-gobject gtk3 gtk4 curl base-devel)
if [[ $terminal == yes ]]; then
  packages+=(ttyd)
  [[ -x /usr/bin/omarchy-agent-account-exec ]] && command -v codex >/dev/null || fail 'Install Codex through Omarchy first.'
  echo 'Warning: authenticated dashboard users can run commands as your account.'
fi
echo "Packages: ${packages[*]} plex-media-server makemkv"
echo 'Verified transfers remove originals from ~/Videos/JellyPlex.'
[[ $check == no ]] || exit 0
systemctl --user show-environment >/dev/null || fail 'Run from your active desktop session.'
if [[ -e /opt/jellyplex && ! -f /etc/jellyplex/settings.json ]]; then
  fail 'Existing unmanaged JellyPlex installation found. Back it up and migrate it manually.'
fi
transfer_busy() {
  local status
  status=$(systemctl --user show -p ActiveState --value makemkv-transfer.service) || return 0
  [[ $status != inactive && $status != failed ]]
}
if [[ -f /etc/jellyplex/settings.json ]]; then
  [[ $(stat -c %U /etc/jellyplex/server.key) == "$user" ]] || fail 'Another account owns this installation.'
  transfer_busy && fail 'Wait for active transfers to finish.'
fi
read -r -p 'Install with these settings? [y/N] ' answer
[[ $answer == [yY] ]] || exit 1
sudo pacman -S --needed "${packages[@]}"
yay -S --needed plex-media-server makemkv
sudo -v
if [[ -n $movies ]]; then
  movies=$(realpath -- "$movies")
else
  movies=/srv/jellyplex/Movies
  sudo install -d -m755 /srv/jellyplex
  sudo install -d -o "$user" -m700 "$movies"
  sudo setfacl -m u:plex:rx,u:jellyfin:rx "$movies"
fi
mkdir -p "$HOME/Videos/JellyPlex" "$movies/.makemkv-incoming"
[[ ! -L $movies/.makemkv-incoming ]] || fail 'Unexpected staging symlink.'
probe=$(mktemp "$movies/.makemkv-incoming/.probe.XXXXXXXX")
if ! ln "$probe" "$movies/${probe##*/}"; then
  rm -- "$probe"
  fail 'Library needs hard links. Use --smb for SMB.'
fi
rm -- "$probe" "$movies/${probe##*/}"
if [[ -f /etc/jellyplex/settings.json ]]; then
  systemctl --user stop makemkv-transfer.timer
  transfer_busy && { systemctl --user start makemkv-transfer.timer; fail "Transfer running. Retry later."; }
fi
sudo install -d -m755 /opt/jellyplex/bin /etc/jellyplex
sudo install -m644 dashboard.py monitor.py index.html /opt/jellyplex/
sudo install -m755 bin/makemkv-* /opt/jellyplex/bin/
sudo install -m644 bin/makemkv_*.py /opt/jellyplex/bin/
sudo install -m644 "$tmp/settings.json" /etc/jellyplex/
printf '%s\n' 'auth required pam_unix.so' 'account required pam_unix.so' > "$tmp/pam"
sudo install -m644 "$tmp/pam" /etc/pam.d/jellyplex
if [[ ! -f /etc/jellyplex/server.key ]]; then
  openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj /CN=localhost \
    -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' -keyout "$tmp/key" -out "$tmp/crt"
  sudo install -m644 "$tmp/crt" /etc/jellyplex/server.crt
  sudo install -o "$user" -m600 "$tmp/key" /etc/jellyplex/server.key
fi
openssl x509 -in /etc/jellyplex/server.crt -noout -fingerprint -sha256
sudo install -m644 "$tmp"/jellyplex{,-agent}.service /etc/systemd/system/
rule=/etc/polkit-1/rules.d/49-jellyplex-power.rules
if [[ $power == yes ]]; then
  sudo install -m644 "$tmp/49-jellyplex-power.rules" "$rule"
elif sudo test -f "$rule"; then
  sudo rm -- "$rule"
fi
sudo systemctl daemon-reload
if [[ $terminal == yes ]]; then
  sudo systemctl enable jellyplex-agent.service
else
  sudo systemctl disable --now jellyplex-agent.service
fi
units=$HOME/.config/systemd/user
apps=$HOME/.local/share/applications
mkdir -p "$units" "$apps"
install -m644 "$tmp"/makemkv-transfer.{service,timer} "$tmp/jellyplex-monitor.service" "$units/"
launcher() {
  cat > "$apps/jellyplex-$1.desktop" <<EOF
[Desktop Entry]
Name=$2
Type=Application
Exec=/usr/bin/foot --title "$2" /opt/jellyplex/bin/makemkv-$1
Icon=makemkv
Categories=AudioVideo;
EOF
}
launcher automatic 'MakeMKV Automatic'
launcher progress 'MakeMKV Transfers'
launcher destination 'MakeMKV Transfer Destination'
launcher connect 'Connect SMB'
printf '%s\n' '[Desktop Entry]' 'Name=JellyPlex Dashboard' 'Type=Application' 'Exec=xdg-open https://localhost:8443/' 'Icon=web-browser' 'Categories=AudioVideo;' > "$apps/jellyplex-dashboard.desktop"
sudo systemctl enable --now jellyfin.service plexmediaserver.service
sudo systemctl enable jellyplex.service
sudo systemctl restart jellyplex.service
systemctl --user daemon-reload
systemctl --user enable --now makemkv-transfer.timer jellyplex-monitor.service
systemctl --user restart jellyplex-monitor.service
curl --retry 5 --retry-connrefused --cacert /etc/jellyplex/server.crt -fsS https://localhost:8443/ >/dev/null
echo "Dashboard: https://localhost:8443/   Library: $movies"
echo 'Complete Jellyfin and Plex setup in your browser and open MakeMKV once before ripping.'

offer_star() {
  local repo=briannewbold/JellyPlex account answer
  local url="https://github.com/$repo"
  echo "If JellyPlex saves you time, please give it a star on GitHub! $url"
  [[ -t 0 ]] || return 0
  if command -v gh >/dev/null && account=$(gh api --hostname github.com user --jq .login 2>/dev/null); then
    read -r -p "Star $repo now as @$account using GitHub CLI? [y/N] " answer || return 0
    [[ $answer == [yY] ]] || return 0
    if gh api --hostname github.com --method PUT "user/starred/$repo"; then
      echo 'Thanks for starring JellyPlex!'
      return 0
    fi
    echo 'GitHub CLI could not add the star. Your installation is complete.'
  fi
  read -r -p 'Open GitHub in your browser to click Star? [y/N] ' answer || return 0
  [[ $answer == [yY] ]] || return 0
  xdg-open "$url" || echo "Visit $url and click Star."
}
offer_star
