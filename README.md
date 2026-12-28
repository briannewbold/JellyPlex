# JellyPlex

JellyPlex makes MakeMKV more efficient with **0-click disc backups on [Omarchy](https://omarchy.org/)**. Open MakeMKV Automatic once, then just swap discs. By default, it scans each disc, copies the longest title, checks the duration and ejects the disc. Transfers verifies the copy in your library while you start the next disc.

JellyPlex installs Jellyfin and Plex alongside MakeMKV and brings the whole backup queue into one password-protected dashboard. With multiple drives, you can keep ripping on one while another scans.

A huge shoutout to [@dhh](https://github.com/dhh), David Heinemeier Hansson, the brains behind Omarchy, the most useful Linux distro of all!

- **MakeMKV Automatic** watches optical drives while its window is open. One drive scans at a time. Other drives show **Waiting to scan** and can rip concurrently once scanned. A 15-second prompt lets you select all titles of at least 20 minutes when there are several. The default is the longest title.
- **MakeMKV Transfers** resumes partial copies, checks SHA-256 and retries offline destinations. Press **D** to switch destinations. Closing Transfers leaves the background timer running.
- **JellyPlex Dashboard** shows drive activity, transfer progress, completion alerts and links to both media servers. The Codex terminal and system power controls are optional.

## Choose a ripping mode

Press **M** in the MakeMKV Automatic window, or select **Movies** or **Episodes** on the dashboard. Both controls show the same saved default for all drives. A change applies to the next scan, including a drive still waiting to scan. Discs already scanning or ripping keep their original setting.

- **Movies** is the initial default. Automatic selects the longest title and offers the usual timed choice when multiple long titles are available.
- **Episodes** automatically copies every title **longer than 14 minutes** without a prompt. A title of exactly 14:00 is excluded. Long extras and combined titles also qualify. If no title qualifies, Automatic skips and ejects the disc.

## Install

Use a current Omarchy desktop session with sudo access, Git, Python, yay, an optical drive and enough free space for both the queued rip and its destination copy. Run as your regular desktop user. Start on a trusted network and complete both server setup wizards promptly.

```bash
git clone https://github.com/briannewbold/JellyPlex.git
cd JellyPlex
./install.sh --check
./install.sh
```

The check prints the proposed settings without installing packages. Review the script, package build files and prompts before accepting. The installer uses pacman for Jellyfin and dependencies, and yay for the community packages [Plex Media Server](https://aur.archlinux.org/packages/plex-media-server) and [MakeMKV](https://aur.archlinux.org/packages/makemkv). It installs the included applications under `/opt/jellyplex` and adds desktop launchers. It leaves the system firewall alone.

At the end of installation, you can give JellyPlex a star using a signed-in GitHub CLI or open the repository in your browser. Press Enter to skip.

**Use a dedicated queue.** The timer checks all eligible MKVs under `~/Videos/JellyPlex`, including files you put there manually. After verifying the destination it **removes the queued original**. A different file with the same destination name keeps the original queued for review. Keep independent backups. Only copy media you are authorized to copy.

## First run

1. Open **MakeMKV** once, complete its licensing prompts and confirm it sees your drives. No registration key is bundled.
2. Open [Jellyfin](http://localhost:8096/) and [Plex](http://localhost:32400/web/) and add the Movies library to each. The default folder is `/srv/jellyplex/Movies`. The installer grants both service accounts read access there. Enable automatic library scans in each server if desired.
3. Launch **JellyPlex Dashboard** at [https://localhost:8443/](https://localhost:8443/). Verify the self-signed certificate fingerprint against the installer output before entering your desktop account password. Login uses PAM. A trusted certificate may be required for browser notifications.
4. Launch **MakeMKV Automatic** and insert a disc. Keep that window open. A successful rip is checked for duration, ejected and queued. Open **MakeMKV Transfers** to follow the copy. Monitoring and retries run in your user session.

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
| `--terminal` | Enable an authenticated, writable Codex terminal via ttyd. Install and sign in to Codex through Omarchy first. Anyone with dashboard access can execute commands as your user. |
| `--power` | Allow dashboard users to reboot or shut down the machine via a service-specific polkit rule. This can interrupt active jobs. |

**Network access.** Dashboard access defaults to loopback. Jellyfin and Plex have their own listeners and authentication. Restrict their ports separately. Never expose the dashboard to the public internet. For LAN use, replace the generated certificate with one trusted for the server IP and localhost. Store the certificate and key at `/etc/jellyplex/server.crt` and `server.key`, with the private key readable only by the installing user. Restart `jellyplex.service` after replacement. The generated certificate lasts one year.

**Storage.** SMB is an alternative transfer target, not a mirror. An SMB transfer does not automatically make that share visible to the media servers. Mount it separately with appropriate service permissions if needed. Destination changes apply to queued and future jobs. An active copy finishes at its original destination.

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

Run `./test.sh` with Python, python-aiohttp, python-pam, psmisc and Node.js installed. Tests use synthetic drive states and temporary files. Hardware, SMB authentication and media server setup require separate testing.

## License

MIT for the JellyPlex code. Third-party packages, names and logos belong to their respective owners and retain their own terms. This is an independent project.
