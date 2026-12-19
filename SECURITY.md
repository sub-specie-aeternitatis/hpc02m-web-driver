# Security Policy

## Scope

This repository contains browser pages and a local Windows HID bridge for a
mouse configuration protocol. It does not contain firmware, vendor drivers,
installers, or the `HIDUsb.dll` binary.

## Reporting a vulnerability

Please use GitHub's **private vulnerability reporting** for this repository
if available. If it is not available, open a minimal issue without sensitive
details and ask the maintainers for a private channel.

Do not post:

- `HIDUsb.dll` or other vendor binaries
- device firmware dumps
- personal data, serial numbers, or user-specific configuration
- working exploits against unrelated systems

## Security model

- The full bridge listens only on `127.0.0.1:8765`
- The standalone pages do not contact any remote server
- No analytics, telemetry, or automatic updates are included
- Browser WebHID permission is required before a device can be opened
- Device writes are a user action; do not add auto-write-on-load behavior
- Device configuration may be lost or corrupted if writes are interrupted
