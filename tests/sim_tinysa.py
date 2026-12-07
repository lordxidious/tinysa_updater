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
        self.saved: dict[int, object] = {}
        self.clock = (26, 1, 1, 0, 0, 0)    # YY MM DD hh mm ss as the RTC holds them
        self.max_hz = 7_300_000_000        # main.c STOP_MAX: lower when Ultra mode is off
        self.touch_taps = True             # False: nobody taps the screen
        self.touch_done = False
        self.config_saved = 0
        self.has_ultra = True              # False: firmware without the ultra command
        self.has_reset_dfu = True          # False: firmware whose reset ignores "dfu" (restarts normally)
        self.in_dfu = False                # True after reset dfu: no serial port until it is turned off and on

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
        known = {"version", "vbat", "sd_list", "sd_read", "sd_delete", "info", "recall", "save",
                 "time", "touchcal", "saveconfig", "sweep", "rbw", "attenuate", "lna", "ultra", "reset"}
        if self.sd_update:
            known |= {"usbdisk", "fwupdate"}
        if cmd == "ultra" and not self.has_ultra:
            known.discard("ultra")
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

    def c_reset(self, a):
        # main.c cmd_reset: "reset dfu" prints its line and enters update mode; otherwise a plain restart
        if a == ["dfu"] and self.has_reset_dfu:
            self.in_dfu = True
            return b"Performing reset to DFU mode\r\n"
        return b"Performing reset\r\n"

    def c_info(self, a):
        return b"tinySA ULTRA\r\nch> "

    def c_recall(self, a):
        if a == ["defaults"]:
            self.settings = "defaults"
        elif len(a) == 1 and a[0].isdigit() and int(a[0]) in self.saved:
            self.settings = self.saved[int(a[0])]
        return b"ch> "

    DEFAULTS = {"start": 0, "stop": 900_000_000, "rbw": "auto", "atten": "auto", "lna": "off"}

    def _set(self, **kw):
        cur = getattr(self, "settings", "defaults")
        d = dict(self.DEFAULTS) if not isinstance(cur, dict) else dict(cur)
        d.update(kw)
        self.settings = d

    def _now(self):
        s = getattr(self, "settings", "defaults")
        return s if isinstance(s, dict) else dict(self.DEFAULTS)

    def c_time(self, a):
        # main.c cmd_time: "time b 0xYYMMDD 0xHHMMSS" writes the RTC; anything else prints usage and the time
        if len(a) == 3 and a[0] == "b":
            dr, tr = int(a[1], 0), int(a[2], 0)
            bcd = lambda v: (v >> 4) * 10 + (v & 15)  # noqa: E731
            self.clock = (bcd(dr >> 16 & 0xFF), bcd(dr >> 8 & 0xFF), bcd(dr & 0xFF),
                          bcd(tr >> 16 & 0xFF), bcd(tr >> 8 & 0xFF), bcd(tr & 0xFF))
            return b"ch> "
        y, mo, d, h, mi, se = self.clock
        return (f"usage: time {{[y|m|d|h|min|sec] 0-99}} or {{b 0xYYMMDD 0xHHMMSS}}\r\n"
                f"20{y:02d}/{mo:02d}/{d:02d} {h:02d}:{mi:02d}:{se:02d}\r\nch> ").encode()

    def c_touchcal(self, a):
        if not self.touch_taps:
            return None                     # waits for the taps: no prompt comes back
        self.touch_done = True
        return b"first touch upper left, then lower right...done\r\ntouch cal params: 410 520 3300 3320 \r\nch> "

    def c_ultra(self, a):
        if not a or a[0] not in ("off", "on"):
            return b"usage: ultra off|on|auto|start|harm {freq}\r\nch> "
        self.max_hz = 7_300_000_000 if a[0] == "on" else 900_000_000     # sa_cmd.c: update_min_max_freq
        return b"ch> "

    def c_saveconfig(self, a):
        self.config_saved += 1
        return b"Config saved.\r\nch> "

    def c_sweep(self, a):
        if not a:
            n = self._now()
            return f"{n['start']} {n['stop']} 450\r\nch> ".encode()
        start = min(int(a[0]), self.max_hz)
        stop = min(int(a[1]), self.max_hz) if len(a) > 1 else self._now()["stop"]
        self._set(start=start, stop=max(start, stop))
        return b"ch> "

    def c_rbw(self, a):
        if len(a) != 1 or (a[0] != "auto" and not 0.2 <= float(a[0]) <= 850):
            return b"usage: rbw 0.2..850|auto\r\nch> "
        self._set(rbw=a[0])
        return b"ch> "

    def c_attenuate(self, a):
        if len(a) != 1 or (a[0] != "auto" and not a[0].isdigit()):
            return b"usage: attenuate 0..31|auto\r\nch> "
        self._set(atten=a[0])
        return b"ch> "

    def c_lna(self, a):
        if a not in (["on"], ["off"]):
            return b"usage: lna off|on\r\nch> "
        self._set(lna=a[0])
        return b"ch> "

    def c_save(self, a):
        if len(a) != 1 or not a[0].isdigit() or not 0 <= int(a[0]) < 5:
            return b"save {id}\r\nch> "
        cur = getattr(self, "settings", "user")
        self.saved[int(a[0])] = dict(cur) if isinstance(cur, dict) else cur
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
                if reply.endswith((b"restarts when done\r\n", b"Performing reset to DFU mode\r\n",
                                   b"Performing reset\r\n")):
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
