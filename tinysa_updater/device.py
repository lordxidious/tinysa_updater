"""tinySA console commands used by the app (firmware main.c)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from tinysa_updater.link import Link, LinkError

# HW Version text -> model (main.c hw_version_text[])
MODELS = {
    "V0.4.5.1": "Ultra ZS405",
    "V0.4.5.1.1": "Ultra ZS405",
    "V0.4.6": "Ultra+ ZS406",
    "V0.5.4": "Ultra+ ZS407",
}

VERSION_RE = re.compile(r"tinySA4?_v(\d+)\.(\d+)-(\d+)")
SD_FW_NAME = "TSAFW.BIN"
# v1.4-252: SD card update keeps config/calibration, and the console stays up in USB DISK mode
MIN_SD_UPDATE = (1, 4, 252)     # 8.3 name: fits the 47 character command line in any form


def parse_version(text: str) -> tuple[int, int, int] | None:
    m = VERSION_RE.search(text)
    return tuple(int(x) for x in m.groups()) if m else None


def version_label(v: tuple[int, int, int] | None) -> str:
    return f"v{v[0]}.{v[1]}-{v[2]}" if v else "Unknown"


@dataclass
class DeviceInfo:
    version_text: str
    version: tuple[int, int, int] | None
    hw_text: str
    model: str
    battery_mv: int | None
    sd_update: bool          # firmware has fwupdate and usbdisk


@dataclass
class SdFile:
    name: str
    size: int


class FwCheckError(Exception):
    """The tinySA refused the firmware file; the text is the tinySA's own reason."""


class TinySA:
    def __init__(self, link: Link):
        self.link = link

    def info(self) -> DeviceInfo:
        lines = self.link.command("version")
        vtext = lines[0] if lines else ""
        if not vtext.startswith("tinySA4"):
            raise LinkError("this is not a tinySA Ultra or Ultra+ (the Basic model has no SD card)")
        hw = ""
        for ln in lines[1:]:
            if ln.startswith("HW Version:"):
                hw = ln.split(":", 1)[1].split()[0] if ln.split(":", 1)[1].split() else ""
        mv = None
        vb = self.link.command("vbat")
        if vb and vb[0].endswith("mV"):
            try:
                mv = int(vb[0].split()[0])
            except ValueError:
                mv = None
        ver = parse_version(vtext)
        sd_ok = bool(ver) and ver >= MIN_SD_UPDATE and self.has_sd_update()
        return DeviceInfo(vtext, ver, hw, MODELS.get(hw, "Ultra"), mv, sd_ok)

    def has_sd_update(self) -> bool:
        fw = self.link.command("fwupdate")
        ud = self.link.command("usbdisk")
        return not any(x.endswith("?") for x in fw + ud)

    # ---- SD card -----------------------------------------------------------------------

    def sd_list(self) -> list[SdFile]:
        lines = self.link.command("sd_list")
        files = []
        for ln in lines:
            if ln.startswith("err:"):
                raise LinkError("No SD card in the tinySA, or the card can't be read.")
            name, _, size = ln.rpartition(" ")
            if name and size.isdigit():
                files.append(SdFile(name, int(size)))
        return files

    def sd_read(self, f: SdFile, progress=None) -> bytes:
        return self.link.command_binary(f'sd_read "{f.name}"', f.size, progress, timeout=30)

    def sd_delete(self, name: str) -> bool:
        """True when the tinySA reports "delete: NAME OK" (main.c cmd_sd_delete)."""
        lines = self.link.command(f'sd_delete "{name}"')
        return f"delete: {name} OK" in lines

    def reset_defaults(self, presets: bool = False) -> None:
        """PRESET > STORE > FACTORY DEFAULTS (ui.c data 100): reset_settings, then caldata_save(0).
        presets: also store the defaults in slots 1-4 (SAVEAREA_MAX 5)."""
        self.link.command("recall defaults", timeout=30)
        for slot in ([0, 1, 2, 3, 4] if presets else [0]):
            self.link.command(f"save {slot}", timeout=30)

    # ---- USB disk mode -----------------------------------------------------------------

    def usbdisk(self, on: bool) -> None:
        self.link.command("usbdisk on" if on else "usbdisk off")

    def usbdisk_state(self) -> bool:
        r = self.link.command("usbdisk")
        return bool(r) and r[0].strip() == "on"

    # ---- firmware update ---------------------------------------------------------------

    def fw_check(self, name: str = SD_FW_NAME) -> str:
        """Dry run: the tinySA checks the file on its card exactly as the update would."""
        lines = self.link.command(f"fwupdate {name}", timeout=60)
        for ln in lines:
            if ln.startswith("error:"):
                raise FwCheckError(ln[len("error:"):].strip())
        if not any(ln.endswith(": OK") for ln in lines):
            raise FwCheckError(" / ".join(lines) or "no answer to the firmware check")
        return next((ln for ln in lines if ln.startswith("file ")), "")

    def fw_flash(self, name: str = SD_FW_NAME) -> None:
        """Install the file. The tinySA restarts when done; no prompt comes back."""
        try:
            self.link.command_no_prompt(f"fwupdate {name} flash",
                                        "updating, the tinySA restarts when done", timeout=60)
        except LinkError as e:
            text = str(e)
            if "error:" in text:
                raise FwCheckError(text.split("error:", 1)[1].strip()) from e
            raise
