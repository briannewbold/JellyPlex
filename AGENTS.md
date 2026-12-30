# JellyPlex development

- Read README.md and TOUCH.md before changing the shared worker protocol. Keep the desktop, dashboard, and JellyPlex Rip bridge compatible. The dashboard runs with ProtectHome and uses fresh monitor snapshots.
- Use the existing HTTPS session, private network checks, and same-origin POST validation. Keep service credentials out of responses, logs, fixtures and commits. Include explicit confirmation and worker-side state checks for disruptive controls.
- Use temporary directories and stubs for hardware and user services. Run `./test.sh`, then `TOUCH_BROWSER_TEST=1 ./test.sh` with Chromium available when changing Touch. Run the sibling JellyPlex-Rip checkout's `bin/test` when changing the bridge or shared fields.
- The local file preview must stay visibly simulated and disconnected from live controls. Do not deploy, restart services, or operate real drives during issue verification without explicit authorization.
