#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
movies='' smb='' lan='' plex= jellyfin= plex_url= jellyfin_url= terminal= power=no check=no
while (($#)); do
  case "$1" in
    --movies) movies=${2:?Missing library path}; shift ;;
    --smb) smb=${2:?Missing SMB URI}; shift ;;
    --lan) lan=${2:?Missing private CIDR}; shift ;;
    --plex) plex=yes ;;
    --no-plex) plex=no ;;
    --plex-url) plex=no; plex_url=${2:?Missing Plex URL}; shift ;;
    --jellyfin) jellyfin=yes ;;
    --no-jellyfin) jellyfin=no ;;
    --jellyfin-url) jellyfin=no; jellyfin_url=${2:?Missing Jellyfin URL}; shift ;;
    --no-terminal) terminal=no ;;
    --terminal) terminal=yes ;;
    --power) power=yes ;;
    --check) check=yes ;;
    -h|--help) echo "Usage: ./install.sh [--movies DIR] [--smb smb://user@host/share] [--lan CIDR] [--plex|--no-plex|--plex-url URL] [--jellyfin|--no-jellyfin|--jellyfin-url URL] [--terminal|--no-terminal] [--power] [--check]"; exit ;;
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
choose_server() {
  local -n choice=$1 url=$2
  local answer
  [[ -z $choice ]] || return 0
  choice=yes
  [[ -t 0 ]] || return 0
  read -r -p "Install $3 locally? [Y/n] " answer
  case $answer in
    [nN]|[nN][oO])
      choice=no
      read -r -p "$3 dashboard URL (blank hides button): " url ;;
    ''|[yY]|[yY][eE][sS]) ;;
    *) fail 'Expected yes or no.' ;;
  esac
}
choose_server plex plex_url Plex
choose_server jellyfin jellyfin_url Jellyfin
if [[ $terminal != no ]]; then
  echo "Warning: enabling Codex exposes this machine's Codex through the dashboard and is inherently less secure. Anyone with dashboard access can run commands as you."
  if [[ -z $terminal ]]; then
    terminal=no
    if [[ -t 0 ]]; then
      read -r -p 'Enable Codex? [y/N] ' answer
      if [[ $answer == [yY] ]]; then terminal=yes; fi
    fi
  fi
fi
/usr/bin/python configure.py "$movies" "$smb" "$lan" "$terminal" "$power" "$plex" "$jellyfin" "$plex_url" "$jellyfin_url" > "$tmp/settings.json"
cat "$tmp/settings.json"
for file in systemd/*; do
  sed "s|@USER@|$user|g;s|@HOME@|$HOME|g;s|@UID@|$UID|g" "$file" > "$tmp/${file##*/}"
done
packages=(ddrescue ffmpeg python-aiohttp libnotify psmisc util-linux acl openssl foot gvfs-smb python-gobject gtk3 gtk4 curl base-devel)
aur=(makemkv)
services=()
if [[ $plex == yes ]]; then
  aur+=(plex-media-server)
  services+=(plexmediaserver.service)
fi
if [[ $jellyfin == yes ]]; then
  packages+=(jellyfin-server jellyfin-web)
  services+=(jellyfin.service)
fi
if [[ $terminal == yes ]]; then
  packages+=(ttyd)
  [[ -x /usr/bin/omarchy-agent-account-exec ]] && command -v codex >/dev/null || fail 'Install Codex through Omarchy first.'
fi
echo "Packages: ${packages[*]} ${aur[*]}"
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
/usr/bin/python configure.py --password > "$tmp/dashboard.hash"
sudo pacman -S --needed "${packages[@]}"
yay -S --needed "${aur[@]}"
sudo -v
if [[ -n $movies ]]; then
  movies=$(realpath -- "$movies")
else
  movies=/srv/jellyplex/Movies
  sudo install -d -m755 /srv/jellyplex
  sudo install -d -o "$user" -m700 "$movies" /srv/jellyplex/Episodes
  if [[ $plex == yes ]]; then sudo setfacl -m u:plex:rx "$movies" /srv/jellyplex/Episodes; fi
  if [[ $jellyfin == yes ]]; then sudo setfacl -m u:jellyfin:rx "$movies" /srv/jellyplex/Episodes; fi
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
sudo install -o "$user" -m600 "$tmp/settings.json" "$tmp/dashboard.hash" /etc/jellyplex/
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
if ((${#services[@]})); then sudo systemctl enable --now "${services[@]}"; fi
sudo systemctl enable jellyplex.service
sudo systemctl restart jellyplex.service
systemctl --user daemon-reload
systemctl --user enable --now makemkv-transfer.timer jellyplex-monitor.service
systemctl --user restart jellyplex-monitor.service
curl --retry 5 --retry-connrefused --cacert /etc/jellyplex/server.crt -fsS https://localhost:8443/ >/dev/null
echo "Dashboard: https://localhost:8443/   Library: $movies"
echo 'Complete setup for any selected media servers in your browser and open MakeMKV once before ripping.'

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
