"""Read HPC02M Pro 2K battery.

WebHID sendReport uses interrupt OUT; this device only answers read commands
when they are sent with control SET_REPORT (HidD_SetOutputReport). This helper
uses that Windows API directly.

Close the official incott driver before running.
"""

import ctypes
import time
from ctypes import wintypes

from pywinusb import hid

VID, PID = 0x3554, 0xF53E


def main():
    dev = None
    for candidate in hid.HidDeviceFilter(vendor_id=VID, product_id=PID).get_devices():
        if "col05" in candidate.device_path.lower():
            dev = candidate
            break
    if dev is None:
        print("HPC02M Pro 2K receiver (3554:F53E, col05) not found")
        return 1

    results = []

    def on_input(data):
        results.append(list(data))

    dev.open()
    dev.set_raw_data_handler(on_input)

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateFileW.restype = wintypes.HANDLE
    handle = kernel32.CreateFileW(dev.device_path, 0xC0000000, 3, None, 3, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        print("Could not open control handle")
        dev.close()
        return 1

    set_output = ctypes.windll.hid.HidD_SetOutputReport
    set_output.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]

    report = [0x08, 0x04] + [0] * 14
    report.append((0x55 - sum(report)) & 0xFF)
    buf = (ctypes.c_ubyte * 17)(*report)
    if not set_output(handle, ctypes.byref(buf), 17):
        print("HidD_SetOutputReport failed")
        dev.close()
        kernel32.CloseHandle(handle)
        return 1

    time.sleep(1.5)
    dev.close()
    kernel32.CloseHandle(handle)

    for data in results:
        if len(data) >= 10 and data[0] == 0x08 and data[1] == 0x04:
            print("Battery: %d%%" % data[6])
            print("Charging flag: %d" % data[7])
            print("Voltage: %d mV" % ((data[8] << 8) | data[9]))
            return 0

    print("No battery response; only ACK or no packet. Close the official driver and retry.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
