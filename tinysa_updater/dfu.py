"""The one-time update for firmware too old for the SD card update: USB DFU (update mode).

Tools, packed inside the app (tinysa_updater/bundled, licenses in bundled/licenses) and copied to the app's
cache folder to run, each checked against its SHA-256 (downloaded only if a packed copy is ever damaged):
  dfu-util-static.exe  dfu-util 0.9, from the official tinySA Ultra firmware folder (the tool its
                       DFU_LOAD_BIN.bat uses: dfu-util -a 0 -s 0x08000000:leave -D tinySA.bin)
  zadig-2.9.exe        Zadig 2.9 (libwdi 1.5.1, zadig.akeo.ie), installs the WinUSB driver Windows needs
                       for update mode, once. zadig.ini next to it (libwdi wiki "Zadig"): WinUSB, only
                       devices without a driver listed, closes itself when the driver is installed.
In update mode the tinySA shows up as USB VID 0483 PID DF11 (the STM32 system bootloader).
dfu-util writes only the pages the firmware covers, so the settings and calibration stay.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

DFU_ID = "0483:df11"
TOOLS = {
    "dfu-util-static.exe": ("http://athome.kaashoek.com/tinySA4/DFU/dfu-util-static.exe",
                            "1f4687d0f11f0eede72d582fb5174537d5820de515862a8041ac9506b4a6fa1e"),
    "zadig-2.9.exe": ("https://github.com/pbatard/libwdi/releases/download/v1.5.1/zadig-2.9.exe",
                      "4ecaa95df3da3621486a043aef8b3050b8bafe7c901402871e816229ef82039b"),
}
ZADIG_INI = """[general]
advanced_mode = false
exit_on_success = true
log_level = 1

[device]
list_all = false
include_hubs = false
trim_whitespaces = true

[driver]
default_driver = 0
extract_only = false
"""
PROGRESS_RE = re.compile(r"Download\s*\[[^\]]*\]\s*(\d+)%")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class DfuError(Exception):
    pass


def bundled_dir() -> Path:
    """The tools packed with the app: next to this file from source, under _MEIPASS in the built app."""
    base = getattr(sys, "_MEIPASS", None)
    return (Path(base) / "tinysa_updater" if base else Path(__file__).resolve().parent) / "bundled"


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "tinySA Updater" / "cache"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_zadig_ini(folder: Path, list_all: bool = False) -> None:
    """list_all: also list devices that already have a driver, to replace another program's driver."""
    text = ZADIG_INI.replace("list_all = false", "list_all = %s" % ("true" if list_all else "false"))
    (folder / "zadig.ini").write_text(text, encoding="ascii")


def ensure_tools(folder: Path, getter, packed: Path | None = None) -> dict[str, Path]:
    """Each tool in the cache folder, checked against its SHA-256: taken from the copy packed with the app,
    downloaded only when that copy is missing or damaged. A wrong file is never kept or run."""
    folder.mkdir(parents=True, exist_ok=True)
    packed = packed or bundled_dir()
    out = {}
    for name, (url, want) in TOOLS.items():
        p = folder / name
        if not (p.is_file() and sha256(p.read_bytes()) == want):
            src = packed / name
            data = src.read_bytes() if src.is_file() else b""
            if sha256(data) == want:
                p.write_bytes(data)
                out[name] = p
                continue
            try:
                data = getter(url, timeout=120)
            except OSError as e:
                raise DfuError(f"Can't download {name} ({e}). Check the internet connection.") from e
            if sha256(data) != want:
                raise DfuError(f"The downloaded {name} is not the expected file. Nothing was run.")
            p.write_bytes(data)
        out[name] = p
    write_zadig_ini(folder)
    return out


@dataclass
class Runner:
    """Runs the tools; replaced in tests."""
    dfu_util: Path

    def list_dfu(self) -> str:
        try:
            r = subprocess.run([str(self.dfu_util), "-l"], capture_output=True, text=True, timeout=20,
                               creationflags=NO_WINDOW)
            return r.stdout + r.stderr
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def pnp_states(self) -> list[str]:
        """Windows' status of each present update-mode device ('OK' when a driver runs it), from Get-PnpDevice."""
        if sys.platform != "win32":
            return []
        ps = ("Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | "
              "Where-Object { $_.InstanceId -like 'USB\\VID_0483&PID_DF11*' } | "
              "ForEach-Object { [string]$_.Status }")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                               capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return [s.strip() for s in r.stdout.splitlines() if s.strip()]

    def driverless_present(self) -> bool:
        """In update mode, but Windows has no driver for it yet."""
        st = self.pnp_states()
        return bool(st) and "OK" not in st

    def other_driver_present(self) -> bool:
        """In update mode with a driver dfu-util cannot use (another program's driver)."""
        return "OK" in self.pnp_states()

    def start_zadig(self, zadig: Path) -> None:
        """Zadig asks Windows for administrator rights itself (UAC); it is started through the shell so
        that prompt can appear. It reads zadig.ini from its own folder."""
        if sys.platform != "win32":
            raise DfuError("The driver can only be installed on Windows.")
        os.startfile(str(zadig), "open", "", str(zadig.parent))  # noqa: S606

    def flash(self, image: Path, progress=None) -> tuple[int, str]:
        cmd = [str(self.dfu_util), "-d", DFU_ID, "-a", "0", "-s", "0x08000000:leave", "-D", str(image)]
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        except OSError as e:
            raise DfuError(f"Can't start dfu-util ({e}).") from e
        buf = bytearray()
        while True:
            ch = p.stdout.read(1)
            if not ch:
                break
            buf += ch
            if ch in (b"\r", b"\n") and progress:
                m = PROGRESS_RE.findall(buf[-200:].decode("ascii", "replace"))
                if m:
                    progress(int(m[-1]), 100)
        return p.wait(), buf.decode("ascii", "replace")


def found_in_list(text: str) -> bool:
    return f"[{DFU_ID}]" in text.lower()


def flash_ok(rc: int, out: str) -> bool:
    """dfu-util 0.9 can return an error after the jump to the new firmware (:leave) even though the download
    finished; the version check after the restart is the real proof."""
    return rc == 0 or "File downloaded successfully" in out
