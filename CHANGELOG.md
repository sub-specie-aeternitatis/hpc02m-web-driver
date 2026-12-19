# Changelog

## 0.2.1 — 2026-12-20

### Added

- DPI table “解码 DPI” is directly editable. Entering a DPI sets X/Y raw and
  DPIex using the PAW3395 encoding (50–26000 step 50; 26100–32000 step 100).
- DPI decode now includes DPIex high bits, matching the official driver.

## 0.2.0 — 2026-12-20

### Added

- `HPC02M-Bridge.zip` download for the full local driver
- `Start-HPC02M.bat` launcher: starts the bridge + local web server and opens
  the full page
- Offline card on the full page now explains the bridge role and links to the
  download; it also polls for a running bridge and auto-loads when started

### Requirements

- Bridge package still requires the user's own official `HIDUsb.dll`; the DLL
  is not redistributed.

## 0.1.2 — 2026-12-20

### Fixed / clarified

- Documented that on the tested HPC02M 2K firmware, WebHID interrupt OUT
  writes are acknowledged but not applied; use the full bridge for writes.
- Standalone WebHID page now labels “sent” states as “verify whether applied”.
- README/protocol no longer claim WebHID writes are effective on this device.

## 0.1.1 — 2026-12-20

### Fixed

- WebHID page now filters the receiver's configuration HID collection
  (`usagePage 0xFF02`, `usage 0x02`, report ID 8) instead of accepting any
  `3554:F53E` collection.
- Page rejects a selected collection that has no output report ID 8.
- Documented the receiver's multiple HID collections and the correct collection.

## 0.1.0 — 2026-12-20

Initial public release.

### Added

- Standalone WebHID page for HPC02M Pro 2K: polling rate, X/Y DPI, long-range mode
- Full FlashDataMap configuration page with local bridge
- Local Windows bridge (`tools/hpc_bridge.py`) using control SET_REPORT for reads
- Battery read helper (`tools/hpc_battery.py`)
- HID probe page (`hid_probe.html`)
- HID protocol packet notes (`docs/HPC02MPRO_HID_PROTOCOL.md`)
- MIT license, contributing and security policies, issue templates
- Screenshot of the standalone WebHID page

### Notes

- `HIDUsb.dll` is not included; users must supply it from their own official
  incott HPCpro installation.
- The protocol is reverse-engineered and unverified for other hardware/firmware
  variants.
- 4000 Hz is experimental; 32000 DPI high-byte encoding is not confirmed.
