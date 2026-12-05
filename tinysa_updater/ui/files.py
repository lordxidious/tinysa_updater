"""How SD card files are shown: their type (from the firmware's file_ext[] in ui.c) and size."""

from __future__ import annotations

from tinysa_updater.device import SdFile

TYPES = {"csv": "Trace", "bmp": "Screen", "bin": "Firmware", "cmd": "Script", "cfg": "Config",
         "prs": "Preset", "tbl": "Table", "bnd": "Band"}


def file_type(f: SdFile) -> str:
    if "." not in f.name and f.size == 0:
        return "Folder"
    return TYPES.get(f.name.rsplit(".", 1)[-1].lower(), "File")


def size_text(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{round(n / 1024)} KB"
    return f"{n / 1024 / 1024:.1f} MB"
