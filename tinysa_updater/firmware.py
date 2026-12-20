"""Find, download and check tinySA Ultra firmware.

Source: the official firmware folder for the tinySA Ultra and Ultra+ (tinysa.org wiki,
"Updating the firmware"). Image format: fw_update.h in the firmware source.
"""

from __future__ import annotations

import re
import struct
import urllib.request
from dataclasses import dataclass

FIRMWARE_URL = "http://athome.kaashoek.com/tinySA4/DFU/"
BIN_RE = re.compile(r'href="(tinySA4_v(\d+)\.(\d+)-(\d+)-g[0-9a-f]+\.bin)"')

HEADER_MAGIC = struct.pack("<II", 0x796E6974, 0x57464153)   # "tiny" "SAFW"
TRAILER_MAGIC = 0x444E4546                                  # "FEND"
MODEL_TINYSA4 = 4
LOAD_ADDR = 0x08000000


class FirmwareError(Exception):
    pass


@dataclass(frozen=True)
class Release:
    filename: str
    version: tuple[int, int, int]
    url: str


def parse_listing(html: str, base_url: str = FIRMWARE_URL) -> Release:
    found = [Release(m.group(1), (int(m.group(2)), int(m.group(3)), int(m.group(4))),
                     base_url + m.group(1))
             for m in BIN_RE.finditer(html)]
    if not found:
        raise FirmwareError("No firmware file found on the tinySA firmware page.")
    return max(found, key=lambda r: r.version)


def _get(url: str, timeout: float = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "tinySA-Updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def latest_release(base_url: str = FIRMWARE_URL, getter=_get) -> Release:
    try:
        html = getter(base_url).decode("utf-8", errors="replace")
    except OSError as e:
        raise FirmwareError(f"Can't reach the firmware page ({e}). Check the internet "
                            f"connection.") from e
    return parse_listing(html, base_url)


def download(rel: Release, getter=_get) -> bytes:
    try:
        data = getter(rel.url, timeout=120)
    except OSError as e:
        raise FirmwareError(f"Download failed ({e}). Check the internet connection.") from e
    check_image(data, rel.filename)
    return data


def check_image(data: bytes, name: str = "file") -> str:
    """Same checks the tinySA makes (fw_update.c fwu_read_header / trailer); returns the version."""
    i = data.find(HEADER_MAGIC, 16 * 4)
    if i < 0 or i % 4:
        raise FirmwareError(f"{name} is not a tinySA Ultra firmware file with an SD update header.")
    if len(data) < i + 76:
        raise FirmwareError(f"{name} is incomplete (header cut off).")
    _m0, _m1, hv, hs, model, load, size, _flags = struct.unpack_from("<IIHHIIII", data, i)
    version = data[i + 28:i + 76].split(b"\0")[0].decode("ascii", errors="replace")
    if model != MODEL_TINYSA4:
        raise FirmwareError(f"{name} is firmware for another tinySA model.")
    if hv < 1 or load != LOAD_ADDR:
        raise FirmwareError(f"{name} has a header this app doesn't know.")
    if size != len(data) or size < 12:
        raise FirmwareError(f"{name} is incomplete ({len(data)} of {size} bytes).")
    tmagic, tsize, _crc = struct.unpack_from("<III", data, size - 12)
    if tmagic != TRAILER_MAGIC or tsize != size:
        raise FirmwareError(f"{name} is incomplete (end of image not found).")
    return version
