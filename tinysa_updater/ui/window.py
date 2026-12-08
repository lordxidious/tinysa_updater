"""The app window: index.html in a pywebview window (Edge WebView2 on Windows).

Pinned to its smallest size, centered on the main screen, never larger than it.
"""

from __future__ import annotations

import sys
from pathlib import Path

from tinysa_updater import APP_NAME, APP_VERSION
from tinysa_updater.ui.controller import Controller

PIN = (1200, 690)        # the size the window is locked to: every screen shows whole in it (tests/e2e/test_page_e2e.py)
TASKBAR = 48             # room left for the taskbar on a small screen
# the window cannot be resized: pywebview's resizable=False gives a FixedSingle form, a caption with no sizing border
# (winuser.h: WS_CAPTION 0x00C00000, WS_SYSMENU 0x00080000, WS_MINIMIZEBOX 0x00020000)
WS_FIXED = 0x00C00000 | 0x00080000 | 0x00020000
WINDOWS_FRAME = (16, 39)  # title bar and borders of a Windows window at 100% scale, if Windows cannot be asked


def page_path() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    return base / "tinysa_updater" / "ui" / "index.html"


def frame_size() -> tuple[int, int]:
    """How much wider and taller the window is than the page inside it (Windows only).
    AdjustWindowRectExForDpi (user32, Windows 10 1607+): the window rectangle for a client rectangle at 96 DPI."""
    if sys.platform != "win32":
        return (0, 0)
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT(0, 0, 100, 100)
        if ctypes.windll.user32.AdjustWindowRectExForDpi(ctypes.byref(r), WS_FIXED, False, 0, 96):
            w, h = (r.right - r.left) - 100, (r.bottom - r.top) - 100
            if 0 <= w <= 64 and 0 <= h <= 128:
                return (w, h)
    except Exception:
        pass
    return WINDOWS_FRAME


def plan(screen_w: int, screen_h: int, pin=PIN, frame=(0, 0)) -> dict:
    """Size, smallest size and position: the pinned page plus the frame, never larger than the screen, centered."""
    w = min(pin[0] + frame[0], screen_w)
    h = min(pin[1] + frame[1], max(300, screen_h - TASKBAR))
    return {"width": w, "height": h, "min_size": (w, h), "x": max(0, (screen_w - w) // 2),
            "y": max(0, (screen_h - TASKBAR - h) // 2)}


def screen_size(webview) -> tuple[int, int]:
    try:
        sc = webview.screens[0]
        return int(sc.width), int(sc.height)
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import ctypes
            u = ctypes.windll.user32
            return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))   # SM_CXSCREEN, SM_CYSCREEN
        except Exception:
            pass
    return (PIN[0] + 64, PIN[1] + TASKBAR + 128)


class Bridge:
    """What the page may call (pywebview js_api exposes only these methods; _c stays hidden)."""

    def __init__(self, controller: Controller):
        self._c = controller

    def state(self):
        return self._c.state()

    def connect(self, port=""):
        return self._c.connect(port)

    def check(self):
        return self._c.check()

    def update_target(self):
        return self._c.update_target()

    def update(self):
        return self._c.update()

    def one_time_update(self):
        return self._c.one_time_update()

    def cancel_one_time(self):
        return self._c.cancel_one_time()

    def start(self):
        return self._c.start()

    def backup_target(self):
        return self._c.backup_target()

    def restore_target(self):
        return self._c.restore_target()

    def clock_close(self):
        return self._c.clock_close()

    def zadig_open(self):
        return self._c.zadig_open()

    def refresh(self):
        return self._c.refresh()

    def copy(self, names):
        return self._c.copy(list(names or []))

    def delete(self, names):
        return self._c.delete(list(names or []))

    def reset(self, presets=False, files=False):
        return self._c.reset(bool(presets), bool(files))

    def change_folder(self):
        return self._c.change_folder()

    def set_clock(self):
        return self._c.set_clock()

    def calibrate_touch(self):
        return self._c.calibrate_touch()

    def ultra_on(self):
        return self._c.ultra_on()

    def presets_get(self):
        return self._c.presets_get()

    def presets_write(self, rows):
        return self._c.presets_write(list(rows or []))

    def presets_save_file(self, rows):
        return self._c.presets_save_file(list(rows or []))

    def presets_load_file(self):
        return self._c.presets_load_file()

    def licenses(self):
        return self._c.licenses()

    def open_project(self):
        return self._c.open_project()

    def open_folder(self):
        return self._c.open_folder()


def main() -> None:
    import webview
    c = Controller()
    where = plan(*screen_size(webview), frame=frame_size())
    win = webview.create_window(f"{APP_NAME} {APP_VERSION}", page_path().as_uri(), js_api=Bridge(c),
                                background_color="#090a0f", resizable=False, **where)
    c.window = win
    try:
        webview.start()
    finally:
        c.stop()
