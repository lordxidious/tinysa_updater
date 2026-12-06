"""The window's controller: everything the page can ask for, with no window code in it.

The page (index.html) calls these methods through pywebview's js_api and polls state() to draw itself.
Work runs in one background thread at a time; a second thread watches the USB ports every 2 s.
"""

from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from tinysa_updater import APP_NAME, APP_VERSION, dfu, firmware, jobs, licenses
from tinysa_updater import device as dev
from tinysa_updater import presets as pre
from tinysa_updater.firmware import FirmwareError
from tinysa_updater.link import LinkError
from tinysa_updater.ui.files import file_type, size_text

ONE_TIME_STEPS = [
    ("FIRMWARE DOWNLOADED AND CHECKED", ""),
    ("UPDATE TOOLS READY", ""),
    ("WAITING FOR UPDATE MODE", "Turn the tinySA off. Hold the jog wheel in and turn it on. Keep USB plugged in."),
    ("USB DRIVER (ONE TIME)", "In the Zadig window pick STM32 BOOTLOADER if it is not picked, press Install Driver, then Yes in "
                              "the Windows box. Zadig closes by itself when it is done."),
    ("INSTALL FIRMWARE", "Don't unplug the tinySA."),
    ("RESTART AND CONFIRM", ""),
]
WAIT_UPDATE_MODE = 15 * 60          # seconds to wait for the jog wheel step
WAIT_DRIVER = 10 * 60               # seconds to wait for the driver install



BATTERY_EMPTY_MV, BATTERY_FULL_MV = 3300, 4200      # one Li-ion cell: about empty and full


def battery_fraction(mv: int | None) -> float:
    """0..1 for the battery bar, straight from the voltage the tinySA reports."""
    if not mv:
        return 0.0
    return round(min(1.0, max(0.0, (mv - BATTERY_EMPTY_MV) / (BATTERY_FULL_MV - BATTERY_EMPTY_MV))), 3)


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def default_folder() -> Path:
    docs = Path.home() / "Documents"
    return (docs if docs.is_dir() else Path.home()) / "tinySA"


class Controller:
    def __init__(self, env: jobs.Env | None = None, folder: Path | None = None, watch: bool = True):
        self.env = env or jobs.Env()
        self.folder = folder or default_folder()
        self.window = None                  # set by window.py, used for the folder picker
        self.session: jobs.Session | None = None
        self.latest = None
        self.files: list[dev.SdFile] = []
        self.files_msg = ""
        self.busy = ""
        self.status = "PLUG IN THE TINYSA WITH USB AND TURN IT ON."
        self.error = False
        self.progress = 0.0
        self.ports: list[str] = []
        self.onetime: dict | None = None    # the one-time update's checklist while it runs
        self.cancel_flag = threading.Event()
        self.tools_getter = None            # tests: replaces the downloader for the update tools
        self.dfu_runner = None              # tests: replaces dfu.Runner
        self.failed_ports: set[str] = set()
        self.presets_file = dfu.cache_dir().parent / "presets.json"   # the set last written
        self.now = datetime.now             # tests: a fixed clock
        self.lock = threading.Lock()
        self._stop = threading.Event()
        if watch:
            threading.Thread(target=self._watch, daemon=True).start()

    # ---- what the page draws -------------------------------------------------------------

    def state(self) -> dict:
        with self.lock:
            info = self.session.info if self.session and self.session.tinysa else None
            newer = bool(self.latest and info and info.version and self.latest.version > info.version)
            return {
                "app": APP_NAME, "version": APP_VERSION,
                "connected": bool(info), "port": self.session.port if info else "",
                "ports": list(self.ports),
                "model": info.model if info else "",
                "installed": dev.version_label(info.version) if info else "",
                "latest": dev.version_label(self.latest.version) if self.latest else "",
                "newer": newer,
                "battery": (f"{info.battery_mv / 1000:.2f} V" if info and info.battery_mv else ""),
                "battery_low": bool(info and info.battery_mv and info.battery_mv < jobs.MIN_BATTERY_MV),
                "battery_pct": battery_fraction(info.battery_mv if info else None),
                "sd_update": bool(info and info.sd_update),
                "files": [{"name": f.name, "type": file_type(f), "size": size_text(f.size) if file_type(f) != "Folder" else "",
                           "copy": file_type(f) != "Folder"} for f in self.files],
                "files_msg": self.files_msg,
                "folder": str(self.folder),
                "busy": self.busy, "status": self.status, "error": self.error,
                "progress": round(self.progress, 3),
                "onetime": dict(self.onetime) if self.onetime else None,
            }

    # ---- background work -----------------------------------------------------------------

    def _say(self, text: str, error: bool = False) -> None:
        with self.lock:
            self.status, self.error = text.upper(), error

    def _run(self, label: str, fn, done=None) -> bool:
        with self.lock:
            if self.busy:
                return False
            self.busy, self.progress = label, 0.0
        self._say(label)

        def log(text):
            self._say(text)

        def progress(a, b):
            with self.lock:
                self.progress = a / b if b else 0.0

        def work():
            try:
                result = fn(log, progress)
                if done:
                    done(result)
            except jobs.NeedsManualUpdate as e:
                self._say(str(e), error=True)
            except (jobs.JobError, FirmwareError, LinkError, OSError) as e:
                self._say(str(e), error=True)
                self._check_gone()
            except Exception as e:  # the window must never stay busy
                self._say(f"Unexpected problem: {e!r}", error=True)
            finally:
                with self.lock:
                    self.busy = ""

        threading.Thread(target=work, daemon=True).start()
        return True

    def wait(self, timeout: float = 30.0) -> None:
        """Tests: wait until the current job is finished."""
        end = time.monotonic() + timeout
        while self.busy and time.monotonic() < end:
            time.sleep(0.01)

    def _check_gone(self) -> None:
        names = [p.device for p in self.env.list_ports()]
        with self.lock:
            if self.session and self.session.port not in names:
                self.session.close()
                self.session = None
                self.files, self.files_msg = [], ""

    def _watch(self) -> None:
        """Connect by itself when one tinySA is plugged in; notice when it is unplugged."""
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                pass
            self._stop.wait(2.0)

    def tick(self) -> None:
        if self.busy:
            return
        found = [p.device for p in self.env.list_ports()]
        with self.lock:
            self.ports = found
            self.failed_ports &= set(found)
            gone = self.session and self.session.tinysa and self.session.port not in found
        if gone:
            with self.lock:
                self.session.close()
                self.session = None
                self.files, self.files_msg = [], ""
            self._say("The tinySA was unplugged. Plug it in again.", error=True)
        connected = self.session and self.session.tinysa
        if not connected:
            if len(found) > 1:
                self._say("More than one tinySA is plugged in. Pick its port, then press CONNECT.")
            elif len(found) == 1 and found[0] not in self.failed_ports:
                with self.lock:
                    self.failed_ports.add(found[0])
                self.connect(found[0])

    def stop(self) -> None:
        self._stop.set()
        if self.session:
            self.session.close()

    # ---- actions the page calls -----------------------------------------------------------

    def connect(self, port: str = "") -> bool:
        if not port:
            found = [p.device for p in self.env.list_ports()]
            if not found:
                self._say("No tinySA found. Plug it in with USB and turn it on.", error=True)
                return False
            port = found[0]

        def work(log, progress):
            s = jobs.Session(port, env=self.env)
            s.connect()
            if self.latest is None:
                try:
                    self.latest = self.env.latest_release()
                except FirmwareError:
                    pass
            files, msg = [], ""
            try:
                files = s.tinysa.sd_list()
                msg = "" if files else "THE SD CARD IS EMPTY."
            except LinkError as e:
                msg = str(e).upper()
            return s, files, msg

        def done(result):
            s, files, msg = result
            with self.lock:
                if self.session:
                    self.session.close()
                self.session, self.files, self.files_msg = s, files, msg
                self.failed_ports.discard(port)
            self._status_after_connect()

        return self._run(f"Connecting to {port}", work, done)

    def _status_after_connect(self) -> None:
        info = self.session.info
        if not info.sd_update:
            self._say("This firmware is too old to update from the SD card. Press UPDATE FIRMWARE "
                      "for the one-time update.", error=True)
        elif self.latest and info.version and self.latest.version > info.version:
            self._say(f"Firmware {dev.version_label(self.latest.version)} is available.")
        elif self.latest:
            self._say("The firmware is up to date.")
        else:
            self._say("Connected. The firmware page can't be reached.", error=True)

    def check(self) -> bool:
        def work(log, progress):
            return self.env.latest_release()

        def done(rel):
            self.latest = rel
            if self.session and self.session.tinysa:
                self._status_after_connect()
            else:
                self._say(f"Newest firmware is {dev.version_label(rel.version)}.")

        return self._run("Looking up the newest firmware", work, done)

    def update_target(self) -> dict:
        """What UPDATE FIRMWARE would do now: the one-time update, nothing, or the SD card update."""
        if not (self.session and self.session.tinysa):
            return {"action": "none"}
        info = self.session.info
        if not info.sd_update:
            return {"action": "onetime",
                    "version": dev.version_label(self.latest.version) if self.latest else "THE NEWEST FIRMWARE"}
        if self.latest and info.version and info.version >= self.latest.version:
            self._say("The firmware is up to date.")
            return {"action": "none"}
        return {"action": "confirm",
                "version": dev.version_label(self.latest.version) if self.latest else "THE NEWEST FIRMWARE"}

    def update(self) -> bool:
        def work(log, progress):
            return jobs.update_firmware(self.session, log, progress)

        def done(_v):
            with self.lock:
                self.progress = 1.0
            try:
                files = self.session.tinysa.sd_list()
                with self.lock:
                    self.files = files
            except LinkError:
                pass
            self._say(f"Done: the tinySA runs {dev.version_label(self.session.info.version)}.")

        return self._run("Starting the update", work, done)

    # ---- the one-time update (USB DFU), for firmware older than the SD card update -----------

    def _ot_set(self, i: int, state: str, extra: str = "") -> None:
        with self.lock:
            if self.onetime:
                self.onetime["steps"][i]["state"] = state
                if extra:
                    self.onetime["steps"][i]["extra"] = extra

    def one_time_update(self) -> bool:
        self.cancel_flag.clear()
        rel_label = dev.version_label(self.latest.version) if self.latest else ""
        with self.lock:
            self.onetime = {"title": f"ONE-TIME UPDATE TO {rel_label}".strip(), "done": False, "failed": False,
                            "steps": [{"label": t, "hint": h, "state": "todo", "extra": ""} for t, h in ONE_TIME_STEPS]}

        def wait_for(cond, seconds, step):
            end = time.monotonic() + seconds
            while not cond():
                if self.cancel_flag.is_set():
                    raise jobs.JobError("Canceled. Nothing was installed. Turn the tinySA off and on to use it.")
                if time.monotonic() > end:
                    self._ot_set(step, "fail")
                    raise jobs.JobError("Timed out. Nothing was installed. Press UPDATE FIRMWARE to try again.")
                self.env.sleep(2.0)

        def work(log, progress):
            try:
                return run(log, progress)
            except Exception:
                with self.lock:
                    if self.onetime:
                        self.onetime["failed"] = True
                        for st in self.onetime["steps"]:
                            if st["state"] == "now":
                                st["state"] = "fail"
                raise

        def run(log, progress):
            self._ot_set(0, "now")
            rel = self.latest or self.env.latest_release()
            self.latest = rel
            data = self.env.download(rel)
            folder = dfu.cache_dir()
            folder.mkdir(parents=True, exist_ok=True)
            image = folder / rel.filename
            image.write_bytes(data)
            self._ot_set(0, "done")

            self._ot_set(1, "now")
            tools = dfu.ensure_tools(folder, self.tools_getter or firmware._get)
            runner = self.dfu_runner or dfu.Runner(tools["dfu-util-static.exe"])
            self._ot_set(1, "done")

            with self.lock:
                old_port = self.session.port if self.session else ""
                if self.session:
                    self.session.close()
                    self.session = None
                self.files, self.files_msg = [], ""
            self._ot_set(2, "now")
            log("Waiting for update mode")
            wait_for(lambda: dfu.found_in_list(runner.list_dfu()) or runner.driverless_present()
                     or runner.other_driver_present(), WAIT_UPDATE_MODE, 2)
            self._ot_set(2, "done")

            if dfu.found_in_list(runner.list_dfu()):
                self._ot_set(3, "done", "ALREADY INSTALLED")
            else:
                self._ot_set(3, "now")
                log("Installing the USB driver")
                # another program's driver: Zadig must list devices that have one, to replace it with WinUSB
                dfu.write_zadig_ini(folder, list_all=runner.other_driver_present())
                runner.start_zadig(tools["zadig-2.9.exe"])
                wait_for(lambda: dfu.found_in_list(runner.list_dfu()), WAIT_DRIVER, 3)
                self._ot_set(3, "done")

            self._ot_set(4, "now")
            log("Installing the firmware")

            def pct(a, b):
                progress(a, b)
                self._ot_set(4, "now", f"{a}%")

            rc, out = runner.flash(image, pct)
            if not dfu.flash_ok(rc, out):
                last = [ln.strip() for ln in out.splitlines() if ln.strip()][-1:] or ["no output"]
                self._ot_set(4, "fail")
                raise jobs.JobError(f"The install did not finish ({last[0]}). The tinySA is still in update "
                                    "mode: press UPDATE FIRMWARE to try again.")
            self._ot_set(4, "done", "100%")

            self._ot_set(5, "now")
            log("Waiting for the tinySA to restart")
            s = jobs.Session(old_port or "COM?", env=self.env)
            info = jobs._reconnect_after_restart(s, self.env, None, gone_first=False)
            if info.version != rel.version:
                self._ot_set(5, "fail")
                raise jobs.JobError(f"The tinySA restarted with {dev.version_label(info.version)} instead of "
                                    f"{dev.version_label(rel.version)}. Press UPDATE FIRMWARE to try again.")
            files, msg = [], ""
            try:
                files = s.tinysa.sd_list()
                msg = "" if files else "THE SD CARD IS EMPTY."
            except LinkError as e:
                msg = str(e).upper()
            with self.lock:
                self.session, self.files, self.files_msg = s, files, msg
                self.progress = 1.0
                self.onetime["done"] = True
            self._ot_set(5, "done", dev.version_label(info.version).upper())
            return info

        def done(info):
            self._say(f"Done: the tinySA runs {dev.version_label(info.version)}. Every later update uses the SD card.")

        return self._run("Starting the one-time update", work, done)

    def cancel_one_time(self) -> None:
        """Cancel while waiting (before anything is written); close the checklist when it is finished."""
        with self.lock:
            ot = self.onetime
            installing = ot and ot["steps"][4]["state"] == "now"
        if installing:
            return                          # never stop a firmware write halfway
        if self.busy:
            self.cancel_flag.set()
        else:
            with self.lock:
                self.onetime = None

    def refresh(self) -> bool:
        def work(log, progress):
            return self.session.tinysa.sd_list()

        def done(files):
            with self.lock:
                self.files, self.files_msg = files, "" if files else "THE SD CARD IS EMPTY."
            self._say(f"{plural(len(files), 'file')} on the SD card.")

        return self._run("Reading the SD card", work, done)

    def copy(self, names: list[str]) -> bool:
        by_name = {f.name: f for f in self.files}
        files = [by_name[n] for n in names if n in by_name and file_type(by_name[n]) != "Folder"]
        if not files:
            return False
        folder = self.folder

        def work(log, progress):
            return jobs.copy_files(self.session, files, folder, log, progress)

        def done(saved):
            self._say(f"Copied {plural(len(saved), 'file')} to the SAVE TO folder.")

        return self._run("Copying from the SD card", work, done)

    def delete(self, names: list[str]) -> bool:
        """Delete the ticked files from the tinySA's SD card, then read the card again."""
        by_name = {f.name: f for f in self.files}
        files = [by_name[n] for n in names if n in by_name and file_type(by_name[n]) != "Folder"]
        if not files:
            return False

        def work(log, progress):
            failed = []
            for i, f in enumerate(files):
                log(f"Deleting {f.name}")
                if not self.session.tinysa.sd_delete(f.name):
                    failed.append(f.name)
                progress(i + 1, len(files))
            return failed, self.session.tinysa.sd_list()

        def done(result):
            failed, left = result
            with self.lock:
                self.files, self.files_msg = left, "" if left else "THE SD CARD IS EMPTY."
            if failed:
                self._say("Could not delete " + ", ".join(failed) + ". Check the card is not write protected, "
                          "then try again.", error=True)
            else:
                self._say(f"Deleted {plural(len(files), 'file')} from the SD card.")

        return self._run("Deleting from the SD card", work, done)

    def reset(self, presets: bool = False, files: bool = False) -> bool:
        """The tinySA's own PRESET > STORE > FACTORY DEFAULTS over USB: default settings, stored as the startup preset
        (main.c: recall defaults, save 0). Calibration lives in the config area, which these never write."""
        if not (self.session and self.session.tinysa):
            return False

        def work(log, progress):
            t = self.session.tinysa
            log("Resetting to factory defaults")
            t.reset_defaults(presets)
            deleted, failed = 0, []
            if files:
                cards = [f for f in t.sd_list() if file_type(f) != "Folder"]
                for i, f in enumerate(cards):
                    log(f"Deleting {f.name}")
                    if t.sd_delete(f.name):
                        deleted += 1
                    else:
                        failed.append(f.name)
                    progress(i + 1, len(cards))
            return deleted, failed, t.sd_list()

        def done(result):
            deleted, failed, left = result
            with self.lock:
                self.files, self.files_msg = left, "" if left else "THE SD CARD IS EMPTY."
                self.progress = 1.0
            parts = ["The tinySA is back to factory defaults"]
            if presets:
                parts.append("presets 1-4 reset")
            if files:
                parts.append(f"{plural(deleted, 'file')} deleted")
            if failed:
                self._say("; ".join(parts) + ". Could not delete " + ", ".join(failed) + ".", error=True)
            else:
                self._say("; ".join(parts) + ".")

        return self._run("Resetting to factory defaults", work, done)

    # ---- first-use setup -----------------------------------------------------------------

    def set_clock(self) -> bool:
        """The tinySA's clock to this PC's local time, then read back."""
        if not (self.session and self.session.tinysa):
            return False

        def work(log, progress):
            return self.session.tinysa.set_clock(self.now())

        def done(back):
            with self.lock:
                self.progress = 1.0
            if back:
                self._say(f"The tinySA clock is set to {back}.")
            else:
                self._say("The tinySA did not report its clock. Press SET CLOCK to try again.", error=True)

        return self._run("Setting the tinySA clock", work, done)

    def calibrate_touch(self) -> bool:
        """touchcal on the tinySA: the person taps two corners on its screen, then the app saves it."""
        if not (self.session and self.session.tinysa):
            return False

        def work(log, progress):
            log("Tap the upper left corner, then the lower right corner on the tinySA screen.")
            self.session.tinysa.touch_calibrate()

        def done(_r):
            with self.lock:
                self.progress = 1.0
            self._say("Touch calibration saved on the tinySA.")

        return self._run("Calibrating the touch screen", work, done)

    def ultra_on(self) -> bool:
        """Ultra mode on and saved on the tinySA, after the person accepted the limits in the window."""
        if not (self.session and self.session.tinysa):
            return False

        def work(log, progress):
            self.session.tinysa.ultra_on()

        def done(_r):
            with self.lock:
                self.progress = 1.0
            self._say("Ultra mode is on and saved on the tinySA.")

        return self._run("Turning on Ultra mode", work, done)

    def presets_get(self) -> list[dict]:
        """The set last written or saved, or the starting set."""
        try:
            return pre.load(self.presets_file)
        except pre.PresetError:
            return pre.clean(pre.DEFAULT_ROWS)

    def presets_write(self, rows: list[dict]) -> str:
        """'' when the write started; otherwise why it cannot (shown in the PRESETS box)."""
        try:
            want = pre.check_all(rows)
        except pre.PresetError as e:
            return str(e)
        if not (self.session and self.session.tinysa):
            return "THE TINYSA IS NOT CONNECTED."
        try:
            pre.save(self.presets_file, rows)
        except OSError:
            pass                            # the write to the tinySA still goes ahead

        def work(log, progress):
            t = self.session.tinysa
            cut = []
            for i, p in enumerate(want):
                log(f"Writing {pre.SLOT_NAMES[i].lower() if i else 'the startup'} preset")
                start, stop = t.write_preset(p)
                if stop < p.stop_hz:
                    cut.append((pre.SLOT_NAMES[i], stop))
                progress(i + 1, len(want))
            t.recall(0)
            return cut

        def done(cut):
            with self.lock:
                self.progress = 1.0
            if cut:
                names = ", ".join(n for n, _ in cut)
                word = "PRESET" if len(cut) == 1 else "PRESETS"
                self._say(f"{word} {names} STOP LIMITED TO {pre.fmt_freq(cut[0][1])}. TURN ON ULTRA MODE.", error=True)
            else:
                self._say("Presets written: STARTUP, 1, 2, 3 and 4.")

        return "" if self._run("Writing the presets", work, done) else "THE APP IS BUSY. TRY AGAIN IN A MOMENT."

    def presets_save_file(self, rows: list[dict]) -> str:
        """Save the rows to a file the person picks. '' when saved or canceled; otherwise why not."""
        try:
            pre.check_all(rows)
        except pre.PresetError as e:
            return str(e)
        path = self._pick_file(save=True)
        if not path:
            return ""
        try:
            pre.save(path, rows)
        except OSError as e:
            return f"CAN'T SAVE {path.name}: {e.strerror or e}".upper()
        self._say(f"Presets saved to {path}.")
        return ""

    def presets_load_file(self) -> dict:
        """{'rows': [...]} from a file the person picks, {'error': text}, or {} when canceled."""
        path = self._pick_file(save=False)
        if not path:
            return {}
        try:
            return {"rows": pre.load(path)}
        except pre.PresetError as e:
            return {"error": str(e)}

    def _pick_file(self, save: bool) -> Path | None:
        if self.window is None:
            return None
        import webview
        start = self.folder if self.folder.is_dir() else Path.home()
        chosen = self.window.create_file_dialog(webview.FileDialog.SAVE if save else webview.FileDialog.OPEN,
                                                directory=str(start), save_filename="tinySA presets.json",
                                                file_types=("Preset files (*.json)",))
        if not chosen:
            return None
        return Path(chosen[0] if isinstance(chosen, (list, tuple)) else chosen)

    # ---- about -----------------------------------------------------------------------------

    def licenses(self) -> dict:
        return licenses.view()

    def open_project(self) -> None:
        threading.Thread(target=webbrowser.open, args=(licenses.PROJECT_URL,), daemon=True).start()

    def change_folder(self) -> str:
        if self.window is None:
            return str(self.folder)
        import webview
        start = self.folder if self.folder.is_dir() else Path.home()
        chosen = self.window.create_file_dialog(webview.FileDialog.FOLDER, directory=str(start))
        if chosen:
            self.folder = Path(chosen[0] if isinstance(chosen, (list, tuple)) else chosen)
        return str(self.folder)

    def open_folder(self) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(self.folder)  # noqa: S606
            else:
                webbrowser.open(self.folder.as_uri())
        except OSError as e:
            self._say(f"Can't open {self.folder}: {e}", error=True)
