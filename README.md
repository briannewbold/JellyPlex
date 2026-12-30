# JellyPlex

JellyPlex makes MakeMKV more efficient with **0-click disc backups on [Omarchy](https://omarchy.org/)**. Open MakeMKV Automatic once, then just swap discs. By default, it scans each disc, copies the longest title, checks the duration and ejects the disc. Transfers verifies the copy in your library while you start the next disc.

JellyPlex can install Jellyfin, Plex or both alongside MakeMKV and brings the whole backup queue into one password-protected dashboard. With multiple drives, you can keep ripping on one while another scans.

A huge shoutout to [@dhh](https://github.com/dhh), David Heinemeier Hansson, the brains behind Omarchy, the most useful Linux distro of all!

- **MakeMKV Automatic** watches optical drives while its window is open. One drive scans at a time. Other drives show **Waiting to scan** and can rip concurrently once scanned. A 15-second prompt lets you select all titles of at least 20 minutes when there are several. The default is the longest title.
- **MakeMKV Transfers** resumes partial copies, checks SHA-256 and retries offline destinations. Press **D** to switch destinations. Closing Transfers leaves the background timer running.
- **JellyPlex Dashboard** shows drive activity, transfer progress, completion alerts and links to your selected media servers. The Codex terminal and system power controls are optional.
- **[JellyPlex Touch](TOUCH.md)** adds a touch-first view at `/touch`, with per-drive controls, queue and library status, an optional Omarchy kiosk and a [hardware-free preview](TOUCH.md#preview-without-hardware). See the [roadmap](ROADMAP.md) for device verification.

## Desktop app and recovery

[Install JellyPlex Rip](https://github.com/briannewbold/JellyPlex-Rip#install-on-omarchy-x86-64) for a native desktop view of the drives, transfers and activity log after setting up JellyPlex.

Press **I** in MakeMKV Automatic or enable **Recovery** for new discs to create a temporary ISO before scanning. Allow space for the disc image and the rip. The progress bar tracks bytes recovered by GNU ddrescue. The live rate uses the last 30 seconds of map changes. **Recovered** counts newly readable bytes. **Checked** tracks the decrease in untried bytes, including unsuccessful reads. The first-pass ETA excludes later attempts to read damaged sectors, scanning, and ripping. Balanced recovery allows up to three hours of imaging per disc. During the first two copying passes ddrescue skips slow regions below 1 MB/s, using skips from 1 to 32 MiB. It then trims damaged edges, sweeps skipped regions for up to 20 minutes, scrapes individual sectors for up to 20 minutes and retries known bad sectors once. These phases share the three-hour budget. After bulk copying, a phase gaining less than 10 MB in five minutes advances to the next strategy. Bulk copying stops early after 90 seconds with neither new recovered bytes nor a decrease in untried bytes. Later phases retain the 90-second cutoff for no recovered bytes. A blocked drive read may delay shutdown. MakeMKV tries the available image if any data was copied. Missing sectors can prevent a rip or cause playback defects. Scanning, ripping and transfer time are separate. A complete image is removed after a verified rip. Interrupted, incomplete and failed recoveries retain their image and ddrescue map in `/var/lib/jellyplex/recoveries`. Allow space on that filesystem as well as the rip destination.

Direct MakeMKV reads use a temporary copy of the settings with one read retry. The desktop settings file stays unchanged. Drive firmware may still spend time on each request.

In Episodes mode the worker continues after individual title failures, queues only verified episodes, and keeps the original title numbers. A **Partial** result includes the number verified, failed title IDs where available, and whether the source ISO was incomplete. Duration checks cannot rule out visible corruption. A saved image remains available after a partial result.

### Continue recovery in the other drive

1. Let the original job finish or cancel it and wait for the drive to become idle. Keep the saved recovery.
2. Enable Recovery, choose Movies or Episodes, and insert the same disc into the other drive.
3. Confirm the previous drive and byte count in the resume prompt. Choose Resume or wait 30 seconds. Delete and restart discards the saved work.
4. The new drive copies only unresolved regions, including sectors the first drive classified as bad. The original successful sectors remain in place. Each new attempt gets a fresh Balanced budget.

When starting Recovery again, the worker checks the media generation for an unchanged disc or compares recovered sectors on a reinserted disc of the same size. If too few samples are readable, the previous copy stays saved and a separate attempt starts. A match offers **Resume** for 30 seconds, with Resume as the default. **Delete and restart** (N in the terminal) discards that checkpoint and starts over. Each session gets a new time budget. Use the dashboard’s **Settings · Recovery storage** to review dates, disc sizes and allocated space, then confirm deletion of individual inactive saves. Active saves are locked.

## Choose a ripping mode

Press **M** in the MakeMKV Automatic window, or select **Movies** or **Episodes** on the dashboard. Both controls show the same saved default for all drives. When a drive starts a disc, it captures Movies/Episodes, Re-rip and Recovery together, before spin-up or the shared scan lock. That drive keeps its settings through imaging, waiting, scanning, all titles and any recovery attempt. Other drives use the defaults in effect when their own jobs start. In manual mode the capture happens at Start or Retry.

For example, enable Recovery and insert a disc into drive 1. Once it shows Detecting disc or Creating temporary ISO, turn Recovery off and choose Episodes for drive 2. The first disc keeps its original mode and recovery plan. The controls show the defaults for new jobs, and each busy drive shows its own settings.

- **Movies** is the initial default. Automatic selects the longest title and offers the usual timed choice when multiple long titles are available.
- **Episodes** automatically copies every title **longer than 14 minutes** without a title-selection prompt. A title of exactly 14:00 is excluded. Long extras and combined titles also qualify. If no title qualifies, Automatic skips and ejects the disc.

Each drive shows the current title position, such as **5/8**, separately from the disc title ID. Press **R** or use **Re-rip** on the dashboard to change how new discs handle previously ripped discs. The default is **Disabled**. Automatic checks successful scan logs and asks before repeating a rip. Declining, closing the prompt or waiting 15 seconds ejects the disc. **Enabled** accepts repeats automatically. The Movies title-selection prompt still applies.

An accepted re-rip can replace a matching destination file after verification. The decision travels with the rip. Changing the setting later does not grant overwrite permission to the queue. Keep backups, since replacement does not preserve the old version.


## Install

Use a current Omarchy desktop session with sudo access, Git, Python, yay, an optical drive and enough free space for both the queued rip and its destination copy. Run as your regular desktop user. Start on a trusted network and complete both server setup wizards promptly.

```bash
git clone https://github.com/briannewbold/JellyPlex.git
cd JellyPlex
./install.sh --check
./install.sh
```

Interactive setup asks about each media server separately (default yes). Decline to enter an existing HTTP(S) server URL or leave it blank to hide the button. Use a server address without credentials, tokens, queries or fragments. Skipping a server leaves any previous installation running. Codex defaults off.

After confirmation, enter a unique dashboard password twice (12–256 characters). Each install resets it. Only a salted scrypt hash is stored in `/etc/jellyplex/dashboard.hash`, readable by the installing account. Rerun the installer to reset a forgotten password.

The check prints the proposed settings without installing packages. Review the script, package build files and prompts before accepting. The installer uses pacman for Jellyfin and dependencies, and yay for the community packages [Plex Media Server](https://aur.archlinux.org/packages/plex-media-server) and [MakeMKV](https://aur.archlinux.org/packages/makemkv). It installs the included applications under `/opt/jellyplex` and adds desktop launchers. It leaves the system firewall alone.

The installer and JellyPlex Rip share a single optional GitHub star prompt per desktop user. Accepting stars [JellyPlex](https://github.com/briannewbold/JellyPlex) with your active GitHub CLI account. If unavailable, the repository opens in your browser so you can click **Star** yourself. Declining skips the request permanently for that user profile.

**Use a dedicated queue.** The timer checks all eligible MKVs under `~/Videos/JellyPlex`, including files you put there manually. After verifying the destination it **removes the queued original**. Outside approved re-rips, a different file with the same destination name keeps the original queued for review. Keep independent backups. Only copy media you are authorized to copy.

## First run

1. Open **MakeMKV** once, complete its licensing prompts and confirm it sees your drives. No registration key is bundled.
2. For local servers you selected, open [Jellyfin](http://localhost:8096/) and [Plex](http://localhost:32400/web/) and add the Movies and Episodes libraries to each. The default folders are `/srv/jellyplex/Movies` and `/srv/jellyplex/Episodes`. The installer grants selected service accounts read access there. Enable automatic library scans in each server if desired.
3. Launch **JellyPlex Dashboard** at [https://localhost:8443/](https://localhost:8443/). Verify the self-signed certificate fingerprint against the installer output before entering your dashboard password. A trusted certificate may be required for browser notifications.
4. Launch **MakeMKV Automatic** and insert a disc. Keep that window open. A successful rip is checked for duration, ejected and queued. Open **MakeMKV Transfers** to follow the copy. Monitoring and retries run in your user session.

The desktop app and signed-in dashboard list the local dashboard URL and assigned IPv4 addresses on the configured private network. MakeMKV Automatic and Transfers also show these links when space allows. Use localhost on this machine and a reachable private address from other devices.

## Configure

Pass options together on installation or when rerunning the installer. Omitted options reset to defaults. Review queued files before switching folders.

```bash
./install.sh --movies /mnt/media/Movies --smb smb://alex@nas.local/Movies --lan 192.168.1.0/24
```

| Option | Behavior |
| --- | --- |
| `--movies DIR` | Use an existing writable folder. Mount storage first. The filesystem must support hard links and syncing. You manage read and traversal permissions for plex and jellyfin. |
| `--smb smb://user@host/share` | Add a second destination. Use a simple share name without spaces or subfolders. Choose it in **MakeMKV Transfer Destination** and sign in through the desktop dialog. Use **Connect SMB** to reconnect. Keep passwords out of the URI. |
| `--lan CIDR` | Listen on IPv4 interfaces and allow this private subnet plus localhost. Connect using the server IP on port 8443. |
| `--plex`, `--no-plex`, `--plex-url URL` | Install locally, hide, or link only to an existing Plex server (include `/web/`). |
| `--jellyfin`, `--no-jellyfin`, `--jellyfin-url URL` | Install locally, hide, or link only to an existing Jellyfin server. |
| `--terminal`, `--no-terminal` | Exposing this machine’s Codex through the dashboard is inherently less secure. Enable or disable an authenticated, writable Codex terminal via ttyd. Install and sign in to Codex through Omarchy first. Anyone with dashboard access can execute commands as your user. |
| `--power` | Allow dashboard users to reboot or shut down the machine via a service-specific polkit rule. This can interrupt active jobs. |

**Network access.** Dashboard access defaults to loopback. Jellyfin and Plex have their own listeners and authentication. Restrict their ports separately. Never expose the dashboard to the public internet. For LAN use, replace the generated certificate with one trusted for the server IP and localhost. Store the certificate and key at `/etc/jellyplex/server.crt` and `server.key`, with the private key readable only by the installing user. Restart `jellyplex.service` after replacement. The generated certificate lasts one year.

**Storage.** Every title goes to the local library. If the configured directory is named Movies, Episodes goes alongside it. For other directory names, Episodes goes inside it. With custom storage, ensure the episode directory is writable on the same filesystem and grant your media servers read access.

Destination remains adjustable while ripping, queuing or transferring. An active transfer completes its mandatory local verification, rechecks the destination and preserves the queued original if a changed selection needs another copy. Changing the destination never removes previously published library copies. If a worker exits or its open files cannot be inspected, the monitor keeps the queue visible and retries progress on the next refresh. It needs no sudo.

Select **Local library + SMB** for a second verified copy under Movies or Episodes on the share. Transfers checks free space before each SMB copy. Below 5 GB it skips that copy and finishes locally. An unreachable share keeps the source queued for retry. The threshold does not guarantee the entire title fits. A failed transfer retains the source. Press **D** to switch back to local only.

To import existing MKVs from the configured SMB share, connect it and run `python copy-missing-rips` from this repository for a preview. Add `--copy` to verify same-size candidates with SHA-256 and copy missing files. The importer leaves originals and existing library files in place.

## Maintenance

This installer targets one desktop account per host. It refuses to replace an unmanaged installation under `/opt/jellyplex`. Back up existing configuration and user units before migration. Stop Automatic and let active transfers finish before updating. Run `git pull --ff-only` and rerun the installer with your original options. Check `/etc/jellyplex/settings.json` for the current settings.

```bash
systemctl status jellyplex jellyfin plexmediaserver
systemctl --user status jellyplex-monitor makemkv-transfer.timer
journalctl --user -u makemkv-transfer.service -n 50
journalctl -u jellyplex.service -n 50
openssl x509 -in /etc/jellyplex/server.crt -noout -fingerprint -sha256
```

To pause automatic transfers, close Automatic and stop the timer with `systemctl --user stop makemkv-transfer.timer`. Let existing transfers finish. Resume with `systemctl --user start makemkv-transfer.timer`.

Run `./test.sh` with Python, python-aiohttp, python-gobject, gtk3, psmisc and Node.js installed. Tests use synthetic drive states and temporary files. Hardware, SMB authentication and media server setup require separate testing.

## License

MIT for the JellyPlex code. Third-party packages, names and logos belong to their respective owners and retain their own terms. This is an independent project.
