"""The parts inside the app, each with its version, license and license text, for the LICENSES window.

The list is ui/licenses/parts.json; the texts are the files beside it. The build packs the folder.
A part marked for one system (os: win32) is listed only on that system.
"""

from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

from tinysa_updater import APP_NAME, APP_VERSION

COPYRIGHT = "Copyright © 2026 David Fisk and contributors"
PROJECT_URL = "https://github.com/lordxidious/tinysa_updater"


def folder() -> Path:
    """ui/licenses: in the package from source, under sys._MEIPASS in the built app."""
    base = getattr(sys, "_MEIPASS", None)
    root = Path(base) / "tinysa_updater" if base else Path(__file__).resolve().parent
    return root / "ui" / "licenses"


def live_version(what: str) -> str:
    """The version of a library inside this Python ('' when it cannot be read)."""
    try:
        if what == "openssl":
            import ssl
            return ssl.OPENSSL_VERSION.split()[1]
        if what == "zlib":                   # the classic zlib; '' when Python is built with zlib-ng instead
            import zlib
            return "" if hasattr(zlib, "ZLIBNG_VERSION") else zlib.ZLIB_RUNTIME_VERSION
        if what == "zlib-ng":
            import zlib
            return getattr(zlib, "ZLIBNG_VERSION", "")
    except Exception:
        pass
    return ""


def parts(system: str | None = None) -> list[dict]:
    system = system or sys.platform
    rows = json.loads((folder() / "parts.json").read_text(encoding="utf-8"))
    out = []
    for p in rows:
        if p.get("os") and p["os"] != system:
            continue
        if p["name"] == APP_NAME:
            p["version"] = APP_VERSION
        elif p["name"] == "Python":
            p["version"] = platform.python_version()
        elif p.get("live"):
            p["version"] = live_version(p["live"])
            if p.get("only_if_live") and not p["version"]:
                continue
        out.append(p)
    return out


def view(system: str | None = None) -> dict:
    """Every part on this system, with its license text ('' when the file is missing)."""
    rows = []
    for p in parts(system):
        try:
            text = (folder() / Path(p["text"]).name).read_text(encoding="utf-8")
        except OSError:
            text = ""
        rows.append(dict(p, text=text))
    return {"copyright": COPYRIGHT, "version": APP_VERSION, "project": PROJECT_URL, "parts": rows}
