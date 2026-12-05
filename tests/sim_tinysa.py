"""A simulated tinySA Ultra console, written from the firmware source (main.c, fw_update.c).

It answers exactly as the firmware does: echo of the typed characters, "\\r\\n", reply, "ch> ";
sd_read sends a 4-byte little-endian size then the data; "fwupdate {file} flash" ends with
"updating, the tinySA restarts when done" and no prompt; refusals in USB DISK mode.
"""

from __future__ import annotations

import shlex
import struct
from pathlib import Path

HW = {"ZS405": "V0.4.5.1.1", "ZS406": "V0.4.6", "ZS407": "V0.5.4"}


class SimTinySA:
    def __init__(self, card: Path | None, version="tinySA4_v1.4-300-gabc1234", hw="ZS407",
                 battery_mv=4100, sd_update=True, keypad_open=False):
        self.card = card               # folder standing in for the SD card (None = no card)
        self.version = version
        self.hw = hw
        self.battery_mv = battery_mv
        self.sd_update = sd_update
        self.keypad_open = keypad_open
        self.disk_mode = False
        self.restarted_with = None     # version installed by fwupdate flash
        self.log: list[str] = []
        self.saved: dict[int, str] = {}

    # ---- commands ----------------------------------------------------------------------

    def run(self, line: str) -> bytes | None:
        """Reply bytes for one command line (after the echo). None = restart, no prompt."""
        self.log.append(line)
        try:
            args = shlex.split(line)
        except ValueError:
            args = line.split()
        if not args:
            return b"ch> "
        cmd, a = args[0], args[1:]
        known = {"version", "vbat", "sd_list", "sd_read", "sd_delete", "info", "recall", "save"}
        if self.sd_update:
            known |= {"usbdisk", "fwupdate"}
        if cmd not in known:
            return f"{cmd}?\r\nch> ".encode()
        disk_ok = {"version", "usbdisk", "info"}
        if self.disk_mode and cmd not in disk_ok:
            return b"usb disk mode active\r\nch> "
        if self.keypad_open and cmd in {"sd_list", "sd_read", "sd_delete", "fwupdate", "vbat"}:
            return b"keypad active\r\nch> "
        return getattr(self, "c_" + cmd)(a)

    def c_version(self, a):
        return f"{self.version}\r\nHW Version:{HW[self.hw]} max2871\r\nch> ".encode()

    def c_info(self, a):
        return b"tinySA ULTRA\r\nch> "

    def c_recall(self, a):
        if a == ["defaults"]:
            self.settings = "defaults"
        return b"ch> "

    def c_save(self, a):
        if len(a) != 1 or not a[0].isdigit() or not 0 <= int(a[0]) < 5:
            return b"save {id}\r\nch> "
        self.saved[int(a[0])] = getattr(self, "settings", "user")
        return b"ch> "

    def c_vbat(self, a):
        return f"{self.battery_mv} mV\r\nch> ".encode()

    def _files(self):
        return sorted(p for p in self.card.iterdir()) if self.card and self.card.exists() else []

    def c_sd_list(self, a):
        if self.card is None:
            return b"err: (3) no card\r\nch> "
        out = "".join(f"{p.name} {p.stat().st_size if p.is_file() else 0}\r\n" for p in self._files())
        return (out + "ch> ").encode()

    def c_sd_read(self, a):
        if len(a) != 1:
            return b"usage: sd_read {filename}\r\nch> "
        if self.card is None:
            return b"err: (3) no card\r\nch> "
        p = self.card / a[0]
        if not p.is_file():
            return b"err: (4) no file\r\nch> "
        data = p.read_bytes()
        return struct.pack("<I", len(data)) + data + b"ch> "

    def c_sd_delete(self, a):
        p = self.card / a[0] if self.card else None
        if p and p.is_file():
            p.unlink()
            return f"delete: {a[0]} OK\r\nch> ".encode()
        return b"ch> "

    def c_usbdisk(self, a):
        if not a:
            return (b"on" if self.disk_mode else b"off") + b"\r\nch> "
        if a[0] == "on":
            self.disk_mode = True
        elif a[0] == "off":
            self.disk_mode = False
        return b"ch> "

    def c_fwupdate(self, a):
        if not a:
            return f"{self.version} size 200000 crc32 12345678\r\nch> ".encode()
        if self.battery_mv < 3500:
            return b"error: battery too low, charge first\r\nch> "
        if self.card is None:
            return b"error: no SD card or card error\r\nch> "
        p = self.card / a[0]
        if not p.is_file():
            return b"error: file not found\r\nch> "
        data = p.read_bytes()
        from tinysa_updater.firmware import FirmwareError, check_image
        try:
            ver = check_image(data)
        except FirmwareError:
            return b"error: no firmware header: not a firmware file or an older version\r\nch> "
        out = f"file {ver} size {len(data)}\r\ncrc32 0badf00d, 1 sector run(s), SDHC/SDXC card: OK\r\n"
        if len(a) == 2 and a[1] == "flash":
            self.restarted_with = ver
            return (out + "updating, the tinySA restarts when done\r\n").encode()
        return (out + "ch> ").encode()


class SimSerial:
    """serial.Serial stand-in wired to a SimTinySA."""

    def __init__(self, sim: SimTinySA):
        self.sim = sim
        self.out = bytearray()
        self.line = bytearray()
        self.closed = False
        self.dead = False

    def write(self, b: bytes) -> int:
        if self.dead:
            raise OSError("device gone")
        for c in b:
            if c == 0x0D:
                self.out += b"\r\n"
                reply = self.sim.run(self.line.decode())
                self.line.clear()
                if reply is None:
                    continue
                self.out += reply
                if reply.endswith(b"restarts when done\r\n"):
                    self.dead = True
            elif c >= 0x20 and len(self.line) < 47:
                self.line.append(c)
                self.out.append(c)
        return len(b)

    def read(self, n: int = 1) -> bytes:
        chunk = bytes(self.out[:n])
        del self.out[:n]
        return chunk

    def close(self):
        self.closed = True


def make_firmware(version: str = "tinySA4_v1.4-345-gf38c7d7", size: int = 4096,
                  model: int = 4) -> bytes:
    """A small image with the real header and trailer layout (fw_update.h)."""
    body = bytearray(size)
    hdr = struct.pack("<IIHHIIII", 0x796E6974, 0x57464153, 1, 76, model, 0x08000000, size, 0)
    hdr += version.encode().ljust(48, b"\0")
    body[0x1A0:0x1A0 + len(hdr)] = hdr
    body[size - 12:] = struct.pack("<III", 0x444E4546, size, 0xFFFFFFFF)
    return bytes(body)
