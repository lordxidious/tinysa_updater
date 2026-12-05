"""Find the drive letter Windows gives the tinySA SD card in USB DISK mode.

The tinySA reports itself as vendor "tinySA", product "ULTRA SD card" (usb_msc.c inquiry_data),
so the disk's friendly name contains "tinySA". First choice: PowerShell Get-Disk / Get-Partition
(Microsoft Storage module). Fallback: the one removable drive letter that is new since USB DISK
mode was switched on (GetLogicalDrives / GetDriveTypeW, DRIVE_REMOVABLE = 2).
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

DRIVE_REMOVABLE = 2
PS_QUERY = ("Get-Disk -FriendlyName '*tinySA*' -ErrorAction SilentlyContinue | "
            "Get-Partition -ErrorAction SilentlyContinue | "
            "ForEach-Object { [string]$_.DriveLetter }")


def removable_letters() -> set[str]:
    """Drive letters of removable drives right now (Windows only)."""
    if sys.platform != "win32":
        return set()
    import ctypes
    k32 = ctypes.windll.kernel32
    mask = k32.GetLogicalDrives()
    out = set()
    for i in range(26):
        if mask & (1 << i):
            letter = chr(ord("A") + i)
            if k32.GetDriveTypeW(f"{letter}:\\") == DRIVE_REMOVABLE:
                out.add(letter)
    return out


def tinysa_letters_powershell() -> set[str]:
    if sys.platform != "win32":
        return set()
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_QUERY],
                           capture_output=True, text=True, timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {ln.strip().upper() for ln in r.stdout.splitlines()
            if len(ln.strip()) == 1 and ln.strip().isalpha()}


def letter_root(letter: str) -> str:
    return f"{letter}:\\"


def wait_for_drive(before: set[str], timeout: float = 30.0, finder=None, lister=None,
                   sleep=time.sleep, root_of=letter_root) -> str:
    """Return the root path ("E:\\\\") of the tinySA SD card, or raise TimeoutError."""
    finder = finder or tinysa_letters_powershell
    lister = lister or removable_letters
    deadline = time.monotonic() + timeout
    while True:
        found = finder()
        if len(found) == 1:
            root = root_of(found.pop())
            if os.path.isdir(root):
                return root
        new = lister() - before
        if len(new) == 1:
            root = root_of(new.pop())
            if os.path.isdir(root):
                return root
        if time.monotonic() > deadline:
            raise TimeoutError
        sleep(1.0)
