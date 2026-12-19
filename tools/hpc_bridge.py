"""HPC02M Pro 2K local bridge for WebHID-compatible full configuration.

Why this exists:
  Chromium WebHID sendReport uses interrupt OUT.  The HPC02M device only returns
  real read data (battery, flash, versions) when read commands are sent as
  control SET_REPORT (HidD_SetOutputReport).  This bridge does the control
  transport and exposes the HPC driver's own FlashDataMap parser/writer as local
  JSON HTTP.

Run:
  python hpc_bridge.py
  open the web driver page in a browser.

Endpoints:
  GET  /api/status
  GET  /api/config       -> flash + parsed FlashDataMap (base64)
  POST /api/config       -> {"map": "base64 FlashDataMap"}  write diff
  GET  /api/read         -> force re-read flash

The FlashDataMap struct layout and native HIDUsb.dll are from the installed
incott HPCpro 1.1.0.4 driver.  Do not run the official driver at the same time.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import struct
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pywinusb import hid

VID, PID = 0x3554, 0xF53E
FLASH_SIZE = 6912
FLASHMAP_SIZE = 0x28BC
HERE = os.path.dirname(os.path.abspath(__file__))
HIDUSB_DLL = os.path.join(HERE, "HIDUsb.dll")

# HIDUsb native globals (from HIDUsb.dll 1.0.0.0 / incott HPCpro 1.1.0.4)
QUEUE_VECTOR_RVA = 0x24380


class BridgeError(RuntimeError):
    pass


class HpcDevice:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.dev = None
        self.handle = None
        self.responses: list[list[int]] = []
        self.kernel32 = ctypes.windll.kernel32
        self.kernel32.CreateFileW.restype = wintypes.HANDLE
        self.set_output = ctypes.windll.hid.HidD_SetOutputReport
        self.set_output.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
        self.set_output.restype = wintypes.BOOL

    def find(self):
        devices = hid.HidDeviceFilter(vendor_id=VID, product_id=PID).get_devices()
        for candidate in devices:
            if "col05" in candidate.device_path.lower():
                return candidate
        return None

    def open(self) -> None:
        if self.dev is not None:
            return
        dev = self.find()
        if dev is None:
            raise BridgeError("HPC02M 2K receiver (3554:F53E, col05) not found")
        self.dev = dev
        self.responses.clear()
        self.dev.open()
        self.dev.set_raw_data_handler(self._on_input)
        self.handle = self.kernel32.CreateFileW(
            self.dev.device_path, 0xC0000000, 3, None, 3, 0, None
        )
        if self.handle == wintypes.HANDLE(-1).value:
            self.dev.close()
            self.dev = None
            raise BridgeError("Could not open HID control handle")

    def close(self) -> None:
        if self.dev is not None:
            try:
                self.dev.close()
            except Exception:
                pass
            self.dev = None
        if self.handle is not None:
            try:
                self.kernel32.CloseHandle(self.handle)
            except Exception:
                pass
            self.handle = None

    def _on_input(self, data) -> None:
        self.responses.append(list(data))

    def _send(self, report: list[int]) -> None:
        if len(report) == 16:
            report = list(report) + [0]
        if len(report) != 17 or report[0] != 0x08:
            raise BridgeError("bad report length/id")
        report[-1] = (0x55 - sum(report[:-1])) & 0xFF
        buf = (ctypes.c_ubyte * 17)(*report)
        if not self.set_output(self.handle, ctypes.byref(buf), 17):
            raise BridgeError("HidD_SetOutputReport failed")

    def _wait(self, command: int, payload_len: int, timeout: float = 0.35):
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self.lock:
                for i, r in enumerate(self.responses):
                    if len(r) >= 7 and r[0] == 0x08 and r[1] == command:
                        self.responses.pop(i)
                        return r
            time.sleep(0.001)
        return None

    def read_control(self, command: int, payload_len: int, timeout: float = 0.5):
        with self.lock:
            self.responses.clear()
        report = [0x08, command] + [0] * 15
        self._send(report)
        return self._wait(command, payload_len, timeout)

    def read_flash(self) -> bytes:
        out = bytearray()
        for off in range(0, FLASH_SIZE, 10):
            count = min(10, FLASH_SIZE - off)
            with self.lock:
                self.responses.clear()
            report = [0x08, 0x08, 0, (off >> 8) & 0xFF, off & 0xFF, count] + [0] * 10
            self._send(report)
            resp = self._wait(0x08, count, timeout=0.5)
            if resp is None:
                raise BridgeError("No flash response at 0x%04X" % off)
            # response: 08 08 00 addrH addrL count <count bytes> checksum
            out.extend(resp[6:6 + count])
        return bytes(out)

    def read_battery(self):
        resp = self.read_control(0x04, 4, timeout=0.5)
        if resp is None:
            raise BridgeError("No battery response; close official driver")
        return {
            "level": resp[6],
            "charging": resp[7],
            "voltage_mv": (resp[8] << 8) | resp[9],
        }

    def read_version(self):
        resp = self.read_control(0x12, 2, timeout=0.5)
        if resp is None:
            return None
        return (resp[6] << 8) | resp[7]

    def read_cid_mid(self):
        resp = self.read_control(0x10, 3, timeout=0.5)
        if resp is None:
            return None
        return list(resp[6:9])

    def read_long_range(self):
        resp = self.read_control(0x17, 1, timeout=0.5)
        if resp is None:
            return None
        return resp[6]

    def set_long_range(self, enabled: bool) -> None:
        # HIDUsb: 08 16 00 00 00 0A <enable> ... checksum
        report = [0x08, 0x16, 0, 0, 0, 0x0A, 1 if enabled else 0] + [0] * 9
        self._send(report)
        self._wait(0x16, 0, timeout=0.2)


class FlashMap:
    def __init__(self) -> None:
        self.dll = ctypes.CDLL(os.path.join(HERE, "HIDUsb.dll"))
        self.parse_fn = self.dll.CS_ProtocolDataParser
        self.parse_fn.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.parse_fn.restype = ctypes.c_ulonglong
        self.compare_fn = self.dll.CS_ProtocolDataCompareUpdate
        self.compare_fn.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.compare_fn.restype = ctypes.c_ulonglong
        self.kernel32 = ctypes.windll.kernel32
        self.kernel32.GetModuleHandleW.restype = ctypes.c_void_p
        self.kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self.base = self.kernel32.GetModuleHandleW("HIDUsb.dll")
        if not self.base:
            raise BridgeError("HIDUsb.dll is not loaded (missing dependency?)")

    def parse(self, flash: bytes) -> bytes:
        if len(flash) != FLASH_SIZE:
            raise BridgeError("flash must be 6912 bytes")
        src = (ctypes.c_ubyte * FLASH_SIZE).from_buffer_copy(flash)
        dst = (ctypes.c_ubyte * FLASHMAP_SIZE)()
        self.parse_fn(src, dst)
        return bytes(dst)

    def _queue(self):
        begin, end, cap = struct.unpack(
            "<QQQ", ctypes.string_at(self.base + QUEUE_VECTOR_RVA, 24)
        )
        return begin, end, cap

    def _clear_queue(self):
        begin, _, _ = self._queue()
        ctypes.memmove(self.base + QUEUE_VECTOR_RVA + 8, struct.pack("<Q", begin), 8)

    def diff_commands(self, new_map: bytes, current_map: bytes) -> list[bytes]:
        if len(new_map) != FLASHMAP_SIZE or len(current_map) != FLASHMAP_SIZE:
            raise BridgeError("FlashDataMap must be 0x28BC bytes")
        self._clear_queue()
        new_buf = (ctypes.c_ubyte * FLASHMAP_SIZE).from_buffer_copy(new_map)
        cur_buf = (ctypes.c_ubyte * FLASHMAP_SIZE).from_buffer_copy(current_map)
        self.compare_fn(new_buf, cur_buf)
        begin, end, _ = self._queue()
        n = max(0, (end - begin) // 20)
        commands = []
        for i in range(n):
            entry = ctypes.string_at(begin + i * 20, 20)
            # HIDUsb queue entry: 3 bytes metadata + 17-byte HID report
            commands.append(bytes(entry[3:20]))
        self._clear_queue()
        return commands


class State:
    def __init__(self) -> None:
        self.device = HpcDevice()
        self.flashmap = FlashMap()
        self.flash: bytes | None = None
        self.map: bytes | None = None
        self.battery: dict | None = None
        self.version: int | None = None
        self.cidmid: list[int] | None = None
        self.long_range: int | None = None

    def ensure(self) -> None:
        self.device.open()
        if self.flash is None or self.map is None:
            self.refresh()

    def refresh(self, read_info: bool = True) -> None:
        self.device.open()
        self.flash = self.device.read_flash()
        self.map = self.flashmap.parse(self.flash)
        if read_info:
            try:
                self.battery = self.device.read_battery()
            except Exception:
                self.battery = None
            try:
                self.version = self.device.read_version()
            except Exception:
                self.version = None
            try:
                self.cidmid = self.device.read_cid_mid()
            except Exception:
                self.cidmid = None
            try:
                self.long_range = self.device.read_long_range()
            except Exception:
                self.long_range = None

    def write_map(self, new_map: bytes) -> int:
        self.ensure()
        commands = self.flashmap.diff_commands(new_map, self.map)
        for packet in commands:
            if len(packet) != 17:
                raise BridgeError("bad diff packet length")
            self.device._send(list(packet))
            time.sleep(0.01)
        self.map = new_map
        # Flash may change after a write; force a re-read on next refresh.
        self.flash = None
        return len(commands)


STATE = State()


class Handler(BaseHTTPRequestHandler):
    def _json(self, code: int, payload) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        try:
            if self.path == "/api/status":
                try:
                    STATE.ensure()
                    self._json(200, {
                        "ok": True,
                        "connected": True,
                        "battery": STATE.battery,
                        "version": STATE.version,
                        "cidmid": STATE.cidmid,
                        "long_range": STATE.long_range,
                    })
                except Exception as e:
                    self._json(200, {"ok": False, "connected": False, "error": str(e)})
            elif self.path == "/api/config":
                STATE.refresh()
                self._json(200, {
                    "ok": True,
                    "flash": base64.b64encode(STATE.flash).decode(),
                    "map": base64.b64encode(STATE.map).decode(),
                    "battery": STATE.battery,
                    "version": STATE.version,
                    "cidmid": STATE.cidmid,
                    "long_range": STATE.long_range,
                })
            elif self.path == "/api/read":
                STATE.flash = None
                STATE.map = None
                STATE.refresh()
                self._json(200, {
                    "ok": True,
                    "flash": base64.b64encode(STATE.flash).decode(),
                    "map": base64.b64encode(STATE.map).decode(),
                    "battery": STATE.battery,
                })
            else:
                self._json(404, {"ok": False, "error": "not found"})
        except Exception as e:
            self._json(500, {"ok": False, "error": str(e)})

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length else b"{}"
            obj = json.loads(body.decode("utf-8"))
            if self.path == "/api/longrange":
                STATE.device.open()
                STATE.device.set_long_range(bool(obj.get("on")))
                STATE.long_range = 1 if obj.get("on") else 0
                self._json(200, {"ok": True, "long_range": STATE.long_range})
                return
            if self.path != "/api/config":
                self._json(404, {"ok": False, "error": "not found"})
                return
            if "map" not in obj:
                raise BridgeError("missing map")
            new_map = base64.b64decode(obj["map"])
            n = STATE.write_map(new_map)
            self._json(200, {"ok": True, "commands": n})
        except Exception as e:
            self._json(500, {"ok": False, "error": str(e)})

    def log_message(self, fmt, *args):
        print("[bridge] " + (fmt % args))


def main() -> int:
    host, port = "127.0.0.1", 8765
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"HPC02M bridge: http://{host}:{port}")
    print("Close the official incott driver before using this bridge.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        STATE.device.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
