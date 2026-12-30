# JellyPlex roadmap

## Touch implementation

- [x] Shared authenticated dashboard and structured controls, two-drive home view, full drive list, queue, library, settings and hardware-independent preview.
- [x] Worker-owned cancellation, manual mode, recovery, transfer status, server refresh and optional playback telemetry.
- [x] Optional Wayland browser kiosk, screen blanking, DPMS option and desktop launcher integration.
- [x] Automated layout, keyboard, authentication, worker transition, media fixture and kiosk lifecycle coverage.

## Device acceptance for issue #1

- [ ] On a 7-inch panel, check both resolutions, USB alignment and wake, focus after login, certificate trust and recovery after browser termination.
- [ ] Exercise two optical drives with authorized discs. Verify cancellation of MakeMKV and ddrescue, retry, repeat prompts, eject and transfer integrity under interruption.
- [ ] Confirm local Plex and Jellyfin token rights, stream details, transcode reporting, refresh indexing and recovery after an offline server or storage disconnect.
- [ ] Check thermal and SMART readings against the actual server. Verify that sleeping the panel leaves long-running jobs and streaming uninterrupted.
