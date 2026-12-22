# HPC02M Pro 2K Web Driver

Unofficial, community-developed WebHID configuration driver for the **HPC02M Pro 2K** wireless mouse / 2K receiver.

**Live demo:** <https://sub-specie-aeternitatis.github.io/hpc02m-web-driver/>

> **Disclaimer:** This is an independent, reverse-engineered project. It is not affiliated with, endorsed by, or supported by Incott or any other trademark owner. HPC02M, Incott, and other names are trademarks of their respective owners. Use at your own risk.

![HPC02M Pro 2K WebHID page](docs/hpc02mpro-webhid.png)

## What is this?

Two browser interfaces are included:

| Page | Bridge required | What it does |
|---|---|---|
| [`hpc02mpro_webhid.html`](hpc02mpro_webhid.html) | No | Standalone WebHID page: poll rate, X/Y DPI, long-range mode |
| [`hpc02mpro.html`](hpc02mpro.html) | Yes | Full FlashDataMap configuration UI: DPI, sensor, lighting, keys, macros, advanced settings |
| [`hid_probe.html`](hid_probe.html) | No | Read-only HID enumeration / report-descriptor probe |

The full driver needs a local Windows bridge because the device applies **both writes and real reads** only when reports are sent with **control SET_REPORT** (`HidD_SetOutputReport`). Chromium WebHID sends reports through **interrupt OUT** for this device; on the tested firmware the device acknowledges but does not apply those writes.

## Supported hardware

The protocol notes in [`docs/HPC02MPRO_HID_PROTOCOL.md`](docs/HPC02MPRO_HID_PROTOCOL.md) were captured against:

- Wireless receiver: `VID 0x3554 / PID 0xF53E` (product: `incott 2K receiver`, HID collection `col05`)
- Wired mouse: `VID 0x3554 / PID 0xF53D`
- Official driver reference: incott HPCpro `1.1.0.4`
- Device firmware at capture time: receiver `v1.11`, mouse `v1.11`
- Mouse MCU: nRF52833; sensor: PAW3395
- HPC02M Pro 2K: wireless maximum 2000 Hz, wired maximum 1000 Hz
- 4000 Hz is **experimental**; a 2K receiver may ignore it or fall back

Other firmware/hardware variants may work, but are not verified.

## Quick start

### 1. Standalone WebHID page (no bridge)

```powershell
cd hpc02m-web-driver
python -m http.server 8811 --bind 127.0.0.1
# Open in Chrome/Edge:
# http://127.0.0.1:8811/hpc02mpro_webhid.html
```

Requirements:

- Chromium-based browser with WebHID (Chrome/Edge)
- `localhost` or HTTPS
- Close the official incott driver before connecting

If the picker shows multiple entries named `incott 2K receiver`: the 2K receiver
exposes several HID collections. This page filters for the configuration
collection **`usagePage 0xFF02`, `usage 0x02`** (report ID 8) and rejects a
collection without output report 8. If you still see multiple entries, pick the
one with usage page `0xFF02` / usage `2` and reload the page.

This page can build/send the polling-rate, X/Y DPI and long-range packets:

- Polling rate: 125 / 250 / 500 / 1000 / 2000 Hz (4000 Hz experimental)
- X/Y DPI independently, current safe range 50–12800
- Long-range / anti-interference mode

**Important:** on the tested HPC02M 2K firmware, WebHID interrupt OUT is
acknowledged but the setting is not applied. Use the full driver with the local
bridge for writes that must take effect. The page now labels those buttons as
“sent, verify on device” rather than claiming success.

It **cannot** read battery, flash, current DPI, or device status. Those reads need the local bridge.

### 2. Full driver (local bridge)

**Download:** [HPC02M-Bridge.zip](https://github.com/sub-specie-aeternitatis/hpc02m-web-driver/releases/latest/download/HPC02M-Bridge.zip)

Unzip, put your own `HIDUsb.dll` in `tools\`, close the official driver, and double-click `Start-HPC02M.bat`. It starts the bridge + local web server and opens the full page at `http://127.0.0.1:8811/hpc02mpro.html`.

The full page reads a 6912-byte flash image and parses the `FlashDataMap` through the official driver's parser. It needs:

| Requirement | Details |
|---|---|
| Windows | Bridge uses Windows HID APIs |
| Python | Python 3.x |
| `pywinusb` | `python -m pip install -r requirements.txt` |
| `HIDUsb.dll` | **Not included.** Obtain it from your own legally installed incott HPCpro `1.1.0.4` driver |
| Official driver | Close it while using this project |

Steps:

```powershell
cd hpc02m-web-driver
python -m pip install -r requirements.txt

# Copy HIDUsb.dll from your own official incott HPCpro installation
# to:
#   tools\HIDUsb.dll

python tools\hpc_bridge.py
# Bridge: http://127.0.0.1:8765
```

Then open:

```text
http://127.0.0.1:8811/hpc02mpro.html
```

The page should show `bridge 已连接`. The DPI table now has an editable
**解码 DPI** column: entering a value sets both X/Y raw bytes and DPIex. The
PAW3395 range is 50–26000 in 50-DPI steps; 26100–32000 in 100-DPI steps. Edit
X/Y raw separately when you need independent axes.

The full driver has tabs for:

- Device
- DPI
- Sensor
- Lighting
- Keys
- Macros
- Advanced

The bridge serves only `127.0.0.1`; it is not a remote service.

## Repository layout

```text
.
├── hpc02mpro.html                 Full driver (bridge required)
├── hpc02mpro_webhid.html          Standalone WebHID page
├── hid_probe.html                 HID probe
├── tools/
│   ├── hpc_bridge.py              Local control-SET_REPORT bridge
│   └── hpc_battery.py             Battery read helper
├── docs/
│   ├── HPC02MPRO_HID_PROTOCOL.md  HID protocol and packet notes
│   └── hpc02mpro-webhid.png       Screenshot
├── requirements.txt
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
└── LICENSE
```

## Protocol summary

See [`docs/HPC02MPRO_HID_PROTOCOL.md`](docs/HPC02MPRO_HID_PROTOCOL.md) for the captured packets and caveats. Key points:

- Output Report ID `0x08`, 16 data bytes
- After writes, a commit/query packet `08 03 ...` is normally sent
- Poll rate and DPI writes use command `0x07`
- DPI encoding: `raw = (DPI / 50) - 1`, one byte per axis in the verified 50–12800 range
- 32000 DPI high-byte / `DPIex` encoding is **not confirmed** and the UI does not write it
- Battery read uses command `0x04`; full flash reads use `0x08`
- Real reads require control SET_REPORT; browser interrupt OUT only returns ACK for these reads
- Checksum in captured reports is typically `0x55 - sum(previous bytes)` in the last byte

## Known limitations

- Reverse-engineered protocol; no vendor documentation is bundled
- Full flash/read path requires `HIDUsb.dll` from the official driver; that DLL is **not redistributed**
- WebHID page cannot read device state
- 32000 DPI encoding is not confirmed; the UI is limited to 12800
- 4000 Hz is experimental on the 2K receiver
- Firmware update, pairing, dongle LED, surface calibration, Windows mouse properties, startup and driver language are **not implemented**
- Macro / lighting / key / advanced pages operate on the flash map; a device backup is recommended before writing
- No board-level RF/latency measurement is claimed by this project
- Bridge is Windows-only; WebHID page is browser-based

## Safety and privacy

- No telemetry, analytics, ads, or remote requests are included
- The bridge binds only to `127.0.0.1`
- Do not run the official driver and the bridge at the same time
- Make a backup/export of the flash map before changing device settings
- Do not use this tool for firmware flashing, Dongle pairing, or recovery
- Do not publish `HIDUsb.dll`, vendor installers, or firmware binaries in this repository

## Development

There is no build step; the pages are static HTML/CSS/JS. To run locally:

```powershell
python -m http.server 8811 --bind 127.0.0.1
```

Useful checks:

```powershell
# verify the pages are served
Invoke-WebRequest http://127.0.0.1:8811/hpc02mpro_webhid.html -UseBasicParsing

# bridge syntax check (Windows)
python -m py_compile tools/hpc_bridge.py tools/hpc_battery.py
```

## Contributing / security

See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md). Please don't attach vendor binaries, firmware dumps, or personal data to issues.

## License

Code and documentation in this repository are released under the **MIT License**. See [`LICENSE`](LICENSE). `HIDUsb.dll` is not part of this repository and remains the property of its owner.
