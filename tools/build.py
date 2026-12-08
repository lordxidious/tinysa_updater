"""The one place that knows how to build tinySA Updater with PyInstaller. tools/builder.py calls this.

  python tools/build.py              build dist/tinySA Updater <version>/tinySA Updater <version>.exe, one folder
                                     with its _internal folder, so nothing unpacks to a temp folder at start
  python tools/build.py --dry-run    print the PyInstaller command and run nothing
  python tools/build.py --print-name print the app name (without .exe) and exit

Standard library only. PyInstaller itself must already be installed to build.
"""
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join("tinysa_updater", "__main__.py")
VERSION_FILE = os.path.join("tinysa_updater", "__init__.py")     # where APP_VERSION is set
PAGE = os.path.join("tinysa_updater", "ui", "index.html")
LICENSES = os.path.join("tinysa_updater", "ui", "licenses")             # the LICENSES window: parts.json and texts
ICON = os.path.join("tools", "icon.ico")                                    # the app icon, drawn from tools/icon.svg
BUNDLED = os.path.join("tinysa_updater", "bundled")              # dfu-util, Zadig and their licenses
PYINSTALLER_SPEC = "pyinstaller==6.22.3"
# Never packed: optional imports of other parts the app does not use, which PyInstaller would otherwise pack at
# whatever version happens to be installed on the build computer, outside the pinned versions.
NEVER_PACK = ["numpy", "chardet", "tkinter", "PIL", "pytest", "playwright", "win32api", "win32con", "win32com",
              "pythoncom", "pywintypes"]


def get_version(path):
    with open(path, encoding="utf-8") as f:
        m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', f.read())
    if not m:
        raise SystemExit("APP_VERSION NOT FOUND IN " + path)
    return m.group(1)


def app_name(version):
    return "tinySA Updater %s" % version


def command(version):
    sep = ";" if os.name == "nt" else ":"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
           "--name", app_name(version),
           "--icon", os.path.join(ROOT, ICON),
           "--paths", ROOT,
           "--distpath", os.path.join(ROOT, "dist"),
           "--workpath", os.path.join(ROOT, "build"),
           "--specpath", os.path.join(ROOT, "build"),
           "--add-data", os.path.join(ROOT, PAGE) + sep + os.path.join("tinysa_updater", "ui"),
           "--add-data", os.path.join(ROOT, BUNDLED) + sep + BUNDLED,
           "--add-data", os.path.join(ROOT, LICENSES) + sep + LICENSES,
           "--hidden-import", "serial.tools.list_ports"]
    for mod in NEVER_PACK:
        cmd += ["--exclude-module", mod]
    return cmd + [os.path.join(ROOT, SRC)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--print-name", action="store_true")
    a = ap.parse_args(argv)
    version = get_version(os.path.join(ROOT, VERSION_FILE))
    if a.print_name:
        print(app_name(version))
        return 0
    cmd = command(version)
    if a.dry_run:
        print(subprocess.list2cmdline(cmd))
        return 0
    for need in (PAGE, os.path.join(BUNDLED, "dfu-util-static.exe"), os.path.join(BUNDLED, "zadig-2.9.exe"),
                 os.path.join(BUNDLED, "licenses", "NOTICE.txt")):
        if not os.path.isfile(os.path.join(ROOT, need)):
            raise SystemExit("MISSING: " + need)
    return subprocess.call(cmd, cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
