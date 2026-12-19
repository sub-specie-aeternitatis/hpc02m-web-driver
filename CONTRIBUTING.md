# Contributing

Thanks for helping improve the HPC02M Pro 2K web driver.

## Before you open an issue

- Confirm the official incott driver is **closed** while using this project
- State whether you used `hpc02mpro_webhid.html` or the full bridge page
- Include browser/OS/Python versions and device firmware/version if known
- Do not attach vendor installers, `HIDUsb.dll`, firmware dumps, or personal data

## Pull requests

1. Keep the change focused; avoid unrelated formatting churn.
2. Do not commit vendor binaries (`HIDUsb.dll`, firmware `.bin`/`.hex`, installers).
3. For protocol changes, include the captured packet, command, and evidence.
4. Update `docs/HPC02MPRO_HID_PROTOCOL.md` when changing packet formats.
5. Test both the standalone WebHID page and the full bridge page if applicable.
6. Update `CHANGELOG.md` under `Unreleased`.

## Code style

- Keep the pages dependency-free where possible.
- No analytics, telemetry, ads, or remote fetching of code.
- Do not add automatic device writes on page load.
- Keep destructive operations explicit and reversible.

## Device safety

- Back up/export the flash map before trying writes.
- Never use this repository for firmware flashing or recovery.
- Do not write unverified DPI/rate encodings to production hardware.
- Report security/privacy issues privately as described in `SECURITY.md`.
