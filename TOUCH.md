# JellyPlex Touch

[Issue #1](https://github.com/briannewbold/JellyPlex/issues/1) adds a landscape interface to the existing JellyPlex HTTPS dashboard. The desktop monitor publishes per-drive snapshots and transfer state. The existing user-owned MakeMKV workers remain in charge of media. Touch runs in a browser and requires no additional listening service.

![Touch at 1024 by 600 with simulated jobs](docs/touch.png)

## Preview without hardware

From the repository root, open the local file directly.

```bash
xdg-open "$PWD/touch.html"
```

The **SIMULATION** label appears only in file mode. Try Cancel, Go back, Cancel, Confirm, Rip, Retry and Confirm. Try a library refresh and screen blanking. Reload to reset. This mode uses in-memory sample data. Serving the file with a generic HTTP server will not start simulation.

## Install and update

Use the regular desktop account. For a fresh Omarchy installation with both media servers, first read the [storage and transfer rules](README.md#install). The queue must contain only files meant for verified transfer and cleanup.

```bash
git clone https://github.com/briannewbold/JellyPlex.git
cd JellyPlex
./install.sh --check --plex --jellyfin --no-terminal
./install.sh --plex --jellyfin --no-terminal
```

For an existing standard installation, wait for all drives and transfers to finish. Close MakeMKV Automatic or stop background watching from JellyPlex Rip while idle. Update with `git pull --ff-only` and rerun the installer with **all** your original storage, network and server options. It asks for a dashboard password and restarts services. Do not run the installer on an unmanaged or custom deployment without reviewing the paths. Reopen the watcher after upgrading so old worker processes do not keep the previous control protocol.

Complete the MakeMKV license and server setup in the [first-run guide](README.md#first-run). Verify the HTTPS certificate fingerprint against installer output and configure trust in your browser. The kiosk uses a separate profile. Do not disable certificate checks. Open [Touch on this machine](https://localhost:8443/touch), or select **Touch** in the dashboard. Use the existing dashboard password. The login keyboard supports printable ASCII, including shifted characters. Other characters need the system input method. Sessions expire after one hour.

[Desktop JellyPlex Rip](https://github.com/briannewbold/JellyPlex-Rip) is optional. Builds containing the Touch launcher detect the standard installation in `/opt/jellyplex` and share the existing supervisor, pause flag, settings, queue and monitor. Older releases still work without the shortcut. Run only one supervisor. The optional desktop source build uses `bin/test` followed by `cmake --install build --prefix ~/.local` in its own checkout.

## Operate the drives

- Home shows up to two drives. Rip lists all drives. Start watcher launches the same transient user service as JellyPlex Rip. That action enables watching for new media. For manual operation choose **Pause automatic ripping** in Settings first.
- Automatic mode is initially enabled for compatibility. A change affects future insertions and leaves current jobs alone. A disc already inserted when watching starts needs **Start** or reinsertion. Only process media you are authorized to copy.
- MakeMKV reports disc titles after scanning. During ISO creation, recovered bytes and the first-pass ETA exclude unreadable ranges and later retries. Title ETA is extrapolated from elapsed time and reported progress. A stalled or early scan may have no estimate.
- Cancel is available only during scan, imaging and ripping. It stops the current child process. Recovered sectors and their maps remain available for another attempt. Partial rips remain in hidden incomplete directories outside the transfer queue. Retry with Recovery enabled offers to resume a matching image for 30 seconds. Resume is the default. Delete and restart clears that save. Wait for an idle drive before ejecting. If a failed job has already ejected, reinsert the disc. The timed rescue choice can also start recovery. MakeMKV's existing desktop title and repeat prompts retain their timeouts and defaults.
- Queue shows the latest metadata, organization or verification update, active copy or verification progress, pending files and recent results. Identification can fall back to filenames. Check flagged titles. Resolve conflicts or reconnect storage before running transfers again. A transfer error never requests automatic deletion of the source. Verified transfers retain the normal JellyPlex cleanup policy.
- Library shows server-reported ingestion tasks and playback transcodes. Refresh asks the selected local server to scan. A successful request does not imply indexing is complete. MakeMKV continues to preserve the source streams. Touch does not start a separate encoder or rewrite library files.

## Local Plex and Jellyfin integrations

Only locally configured servers are queried. External dashboard links stay links. Optional API credentials are read by the dashboard service from mode 0600 files. Use a dedicated credential with the minimum permissions your server supports for viewing sessions, counts and tasks and refreshing libraries. Some servers require administrator permissions for these operations. Leave integration disabled if these grants are inappropriate. The scripts prompt privately. Do not include tokens in command lines, screenshots or issues.

```bash
./touch-token plex
./touch-token jellyfin
```

Settings displays CPU use, CPU temperature, RAM, library filesystem capacity, up network interfaces and transfer units. A link being up does not prove Internet connectivity. For an optional drive health reading, an operator can supply SMART JSON for the library device. For example, after verifying the correct device with `lsblk`, run the following with smartmontools installed. Replace the example device name. The example filters out identifiers.

```bash
sudo smartctl -j -H /dev/sda | python -c 'import json,sys; print(json.dumps({"smart_status":json.load(sys.stdin)["smart_status"]}))' | sudo tee /run/jellyplex-smart.json >/dev/null
```

Only a boolean SMART result less than 30 minutes old is accepted. Refresh from a trusted external collector if desired. The web service never runs smartctl or sudo. Missing data, permissions, mounts, stale reports and unavailable services are not treated as good health. A missing CPU percentage needs a second sample.

## Optional Omarchy kiosk

Use an active Hyprland Wayland desktop. Test the display and touch mapping first with `hyprctl monitors` and `hyprctl devices`. Set the HDMI output to the desired landscape resolution and map the USB touch device to that output in the desktop configuration. The kiosk opens on the compositor-selected output. For multiple displays, set its placement in Hyprland. The script does not change monitor layouts.

```bash
sudo pacman -S --needed chromium
./touch-kiosk install
./touch-kiosk autostart on
./touch-kiosk start
```

Installation writes a user unit and launcher. Autostart adds one tagged line to Omarchy's Lua autostart file for the next session. The service restarts the isolated browser six seconds after exit. Settings → Dashboard opens the normal maintenance interface. Sign out to end the web session. From another desktop terminal or SSH use `~/.local/bin/jellyplex-touch stop` to exit the kiosk. Kiosk mode hides the pointer. It is not a security boundary against someone with physical access.

Settings → Sleep display blanks the page and consumes the next tap to wake. Auto blank cycles between off, 5, 15 and 30 minutes. This visual blanker leaves the panel powered. For hardware sleep on a compatible Hyprland Lua desktop with a USB touch controller that remains awake, optionally enable per-output DPMS. Substitute the actual connector and idle timeout in seconds.

```bash
sudo pacman -S --needed swayidle
./touch-kiosk display HDMI-A-1 300
./touch-kiosk restart
```

Test resume before leaving the unit unattended. If the USB device powers off with the screen, use the software blanker. From SSH or a terminal in the desktop session run `./touch-kiosk display off` and `./touch-kiosk restart` to disable hardware sleep. The kiosk never requests system suspend, logout or server shutdown. Existing desktop power and lock policies still apply.

## Remove or disable

```bash
./touch-kiosk remove
./touch-token plex remove
./touch-token jellyfin remove
sudo touch /etc/jellyplex/touch-disabled
```

Removal stops only the kiosk and removes its unit, launcher, display configuration and tagged autostart entry. It leaves browser profile data, workers, media, shared settings and the original dashboard intact. Sign out first. Restore automatic ripping before disabling Touch if it was paused. The marker disables Touch routes on the next request. Remove the marker with `sudo rm /etc/jellyplex/touch-disabled` to re-enable them. Touch's shared worker code stays installed with JellyPlex.

## Private management API

Use the existing TLS endpoint and configured private CIDR only. The default is loopback. For remote management use the existing installer option such as `--lan 192.168.1.0/24` with a certificate valid for the private IP. Do not forward the port publicly. Keep optional terminal and power access disabled unless explicitly needed.

Authenticate with the normal password form at `/login` or `/touch`. Keep the secure session cookie in a private cookie jar, use the same source address, and send the matching HTTPS Origin on POST. No bearer tokens for the media servers are sent to the browser.

| Route | Behavior |
| --- | --- |
| GET `/api/touch/v1/status` | Version, fresh drive snapshots, allowed actions, revision identifiers, queue, latest processing event, settings, results and system metrics |
| GET `/api/touch/v1/library` | Local media server status, sessions, statistics and activity |
| POST `/api/touch/v1/control` | JSON with an allowed action and explicit `confirm: true` |
| POST `/mode`, `/recovery`, `/rerip` | Existing form fields with the same name as each endpoint |
| POST `/rescue` | Existing form fields `token` from the active rescue request and `answer` of yes or no for failed rips, yes or fresh for saved recoveries |
| POST `/logout` | End session |

For example, after confirming the specific operation, submit a JSON object using the current drive and revision. Never replay a command against a different revision.

```json
{"action":"start","drive":"/dev/sr0","revision":"from-current-status","confirm":true}
```

Drive actions are start, retry, cancel and eject. Global actions are watch, transfer, pause-auto and enable-auto. Refresh uses action `refresh` and server `plex` or `jellyfin`. A 202 response means accepted. Poll status for outcomes. Status snapshots expire in 15 seconds. Desktop requests expire in 10 seconds and each drive rechecks its own stage and revision. A later pending command for the same drive can supersede an earlier one. Serialize requests. A 409 response requires re-reading status. Missing confirmation returns 412. Expired sessions return 401. No route accepts shell commands, file paths or arbitrary service names.

## Validation

```bash
TOUCH_BROWSER_TEST=1 ./test.sh
# From the separate JellyPlex-Rip checkout
bin/test
```

The browser tests require Chrome or Chromium. The default suite can run without a browser. Tests use temporary state, simulated drive and service data and a disposable child process. See the [roadmap](ROADMAP.md) for remaining physical verification.
