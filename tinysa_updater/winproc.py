"""Starts Zadig and watches it close. Windows only.

ShellExecuteExW (shellapi.h) with SEE_MASK_NOCLOSEPROCESS hands back the process handle. Zadig asks Windows for
administrator rights itself, so the Windows prompt appears first: answering No makes the call fail with
ERROR_CANCELLED. WaitForSingleObject (synchapi.h) with 0 ms tells whether the process has closed, without waiting.
COM is initialized first, as the ShellExecuteExW documentation asks.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path

SEE_MASK_NOCLOSEPROCESS = 0x00000040
SW_SHOWNORMAL = 1
ERROR_CANCELLED = 1223
WAIT_TIMEOUT = 0x00000102
COINIT_APARTMENTTHREADED, COINIT_DISABLE_OLE1DDE = 0x2, 0x4


class SHELLEXECUTEINFOW(ctypes.Structure):
    # DWORD and ULONG are 32 bits on Windows: c_uint32, so the layout is the same wherever it is checked
    _fields_ = [("cbSize", ctypes.c_uint32), ("fMask", ctypes.c_uint32), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", ctypes.c_uint32), ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


class Refused(OSError):
    """No in the Windows prompt."""


class Process:
    """A started program. running(): True while it is open, False once it has closed, None when Windows gave no
    handle to watch."""

    def __init__(self, handle):
        self.handle = handle

    def running(self) -> bool | None:
        if not self.handle:
            return None
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.WaitForSingleObject.argtypes, k32.WaitForSingleObject.restype = [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD
        if k32.WaitForSingleObject(self.handle, 0) == WAIT_TIMEOUT:
            return True
        k32.CloseHandle.argtypes, k32.CloseHandle.restype = [wintypes.HANDLE], wintypes.BOOL
        k32.CloseHandle(self.handle)
        self.handle = None
        return False


def start(program: Path) -> Process:
    ole32 = ctypes.WinDLL("ole32")
    ole32.CoInitializeEx.argtypes, ole32.CoInitializeEx.restype = [ctypes.c_void_p, wintypes.DWORD], ctypes.c_long
    ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE)   # already set up: fine either way
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = SEE_MASK_NOCLOSEPROCESS
    info.lpVerb, info.lpFile, info.lpDirectory = "open", str(program), str(program.parent)
    info.nShow = SW_SHOWNORMAL
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        err = ctypes.get_last_error()
        if err == ERROR_CANCELLED:
            raise Refused(err, "No in the Windows prompt")
        raise OSError(err, ctypes.FormatError(err))
    return Process(info.hProcess)
