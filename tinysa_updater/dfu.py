"""USB DFU (update mode): the one-time update for firmware too old for the SD card update, the backup and the
restore.

Tools, packed inside the app (tinysa_updater/bundled, licenses in bundled/licenses) and copied to the app's
cache folder to run, each checked against its SHA-256 (downloaded only if a packed copy is ever damaged):
  dfu-util-static.exe  dfu-util 0.9, from the official tinySA Ultra firmware folder (the tool its
                       DFU_LOAD_BIN.bat uses: dfu-util -a 0 -s 0x08000000:leave -D tinySA.bin)
  zadig-2.9.exe        Zadig 2.9 (libwdi 1.5.1, zadig.akeo.ie), installs the WinUSB driver Windows needs
                       for update mode, once. zadig.ini next to it (libwdi wiki "Zadig"): WinUSB, only
                       devices without a driver listed, closes itself when the driver is installed.
In update mode the tinySA shows up as USB VID 0483 PID DF11 (the STM32 system bootloader).
dfu-util writes only the pages the firmware covers, so the settings and calibration stay.
Backup: dfu-util -s 0x08000000:262144 -U reads the whole 256 KB flash (STM32F303xC.ld: flash0 240k at 0x08000000,
then the 16k config and calibration area at 0x0803C000); the upload length after the address is a dfu-util
DfuSe option since 0.7. Restore writes that whole image back with :leave, so the tinySA restarts by itself.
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
FLASH_START = 0x08000000
FLASH_SIZE = 256 * 1024
CONFIG_START = 0x0803C000             # nanovna.h SAVE_CONFIG_ADDR (TINYSA4): config and calibration, one per unit
CONFIG_SIZE = 2 * 0x800               # SAVE_CONFIG_SIZE: FLASH_PAGESIZE*2; the presets after it are left out
PROGRESS_RE = re.compile(r"(?:Download|Upload)\s*\[[^\]]*\]\s*(\d+)%")
VERSION_RE = re.compile(rb"tinySA4_(v\d+\.\d+-\d+|RX-\d+\.\d+\.\d+)")
NAME_VERSION_RE = re.compile(r"(v\d+\.\d+-\d+|RX-\d+\.\d+\.\d+)", re.IGNORECASE)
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


class ZadigRefused(DfuError):
    """No in the Windows prompt that Zadig opens."""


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
            return []
        return [s.strip() for s in r.stdout.splitlines() if s.strip()]

    def driverless_present(self) -> bool:
        """In update mode, but Windows has no driver for it yet."""
        st = self.pnp_states()
        return bool(st) and "OK" not in st

    def other_driver_present(self) -> bool:
        """In update mode with a driver dfu-util cannot use (another program's driver)."""
        return "OK" in self.pnp_states()

    def start_zadig(self, zadig: Path):
        """Zadig asks Windows for administrator rights itself (UAC); it is started through the shell so
        that prompt can appear, and handed back so the app can see it close. It reads zadig.ini from its own
        folder. No in the Windows prompt: ZadigRefused."""
        if sys.platform != "win32":
            raise DfuError("The driver can only be installed on Windows.")
        from . import winproc
        try:
            return winproc.start(zadig)
        except winproc.Refused as e:
            raise ZadigRefused("Zadig was not allowed to run.") from e
        except OSError as e:
            raise DfuError(f"Zadig did not start ({e}).") from e

    def flash(self, image: Path, progress=None) -> tuple[int, str]:
        return self._run([str(self.dfu_util), "-d", DFU_ID, "-a", "0", "-s", "0x08000000:leave", "-D", str(image)],
                         progress)

    def upload(self, out: Path, progress=None, start: int = FLASH_START, length: int = FLASH_SIZE) -> tuple[int, str]:
        """The flash (or one area of it) into out, a new file: dfu-util will not write over one. The tinySA stays in
        update mode."""
        return self._run([str(self.dfu_util), "-d", DFU_ID, "-a", "0", "-s", "0x%08X:%d" % (start, length),
                          "-U", str(out)], progress)

    def _run(self, cmd: list[str], progress=None) -> tuple[int, str]:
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


def count_in_list(text: str) -> int:
    """How many devices are in update mode: dfu-util -l prints one line per device and alt setting, with its path."""
    paths = set()
    for ln in text.lower().splitlines():
        if f"[{DFU_ID}]" in ln:
            m = re.search(r'path="([^"]*)"', ln)
            paths.add(m.group(1) if m else ln)
    return len(paths)


def check_backup(path: Path) -> str:
    """'' when path is a whole backup this app made: 256 KB, with a .sha256 file next to it that matches."""
    try:
        data = path.read_bytes()
    except OSError as e:
        return f"Can't read {path.name} ({e.strerror or e})."
    if len(data) != FLASH_SIZE:
        return f"{path.name} is not a whole tinySA backup ({len(data):,} of {FLASH_SIZE:,} bytes)."
    side = path.with_name(path.name + ".sha256")
    try:
        want = side.read_text(encoding="ascii", errors="replace").split()[:1]
    except OSError:
        return f"{side.name} is missing. Pick a backup this app made, with its .sha256 file next to it."
    if want != [sha256(data)]:
        return f"{path.name} does not match its SHA-256. The file is damaged."
    return ""


def backup_version(path: Path, data: bytes | None = None) -> str:
    """The firmware version a backup holds, read from inside it (the version string every firmware build carries);
    when that is not found, the version in the file name. '' when neither has one."""
    if data is None:
        try:
            data = path.read_bytes()
        except OSError:
            data = b""
    m = VERSION_RE.search(data)
    if m:
        return m.group(1).decode("ascii").upper()
    m = NAME_VERSION_RE.search(path.name)
    return m.group(1).upper() if m else ""


def same_unit(backup: bytes, config: bytes) -> bool:
    """The tinySA's config and calibration area is the one in the backup: the same unit. A failed install never
    writes there (the firmware ends before it), so a stuck tinySA still holds it."""
    off = CONFIG_START - FLASH_START
    return len(config) == CONFIG_SIZE and backup[off:off + CONFIG_SIZE] == config


def upload_ok(rc: int, path: Path) -> bool:
    """The backup is whole: dfu-util finished and the file holds every byte of the flash."""
    try:
        return rc == 0 and path.stat().st_size == FLASH_SIZE
    except OSError:
        return False
