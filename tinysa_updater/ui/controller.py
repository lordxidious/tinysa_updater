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
from tinysa_updater.ui import checklist as ck
from tinysa_updater.ui.files import file_type, size_text

WAIT_UPDATE_MODE = 15 * 60          # seconds to wait for the jog wheel step
WAIT_DRIVER = 10 * 60               # seconds to wait for the driver install
WAIT_POWER_CYCLE = 10 * 60          # seconds to wait for the tinySA to be turned off and on after a backup
WAIT_PLUG_BACK = 15 * 60            # seconds to wait for the tinySA after it was unplugged during a transfer



BATTERY_EMPTY_MV, BATTERY_FULL_MV = 3300, 4200      # one Li-ion cell: about empty and full


def battery_fraction(mv: int | None) -> float:
    """0..1 for the battery bar, straight from the voltage the tinySA reports."""
    if not mv:
        return 0.0
    return round(min(1.0, max(0.0, (mv - BATTERY_EMPTY_MV) / (BATTERY_FULL_MV - BATTERY_EMPTY_MV))), 3)


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _copy(check: dict | None) -> dict | None:
    if not check:
        return None
    return {**check, "steps": [{**st, "hints": [list(h) for h in st["hints"]]} for st in check["steps"]]}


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
        self.status = ""
        self.error = False
        self.progress = 0.0
        self.ports: list[str] = []
        self.onetime: dict | None = None    # the open checklist box (install, one-time update, back up, restore)
        self.clock: dict | None = None      # the CLOCK SET popup: the time the tinySA reports
        self.pick_backup = None             # tests: replaces the file picker for RESTORE
        self.backup_file: Path | None = None
        self.in_dfu = False                 # a tinySA is in update mode and no serial port is there
        self._dfu_seen = 0.0
        self._tools = None
        self.cancel_flag = threading.Event()
        self.zadig_go = threading.Event()      # OPEN ZADIG pressed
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
                "onetime": _copy(self.onetime),
                "clock": dict(self.clock) if self.clock else None,
                "in_dfu": self.in_dfu and not info,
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
            self._say("")
        connected = self.session and self.session.tinysa
        if not connected:
            if len(found) > 1:
                self._say("More than one tinySA is plugged in. Pick its port, then press CONNECT.", error=True)
            elif len(found) == 1 and found[0] not in self.failed_ports:
                with self.lock:
                    self.failed_ports.add(found[0])
                self.connect(found[0])
        if not connected and not found:
            self._look_for_update_mode()
        elif self.in_dfu:
            with self.lock:
                self.in_dfu = False

    def _runner(self):
        """The tools ready in the cache folder, and the runner for them."""
        if self._tools is None:
            self._tools = dfu.ensure_tools(dfu.cache_dir(), self.tools_getter or firmware._get)
        return self._tools, self.dfu_runner or dfu.Runner(self._tools["dfu-util-static.exe"])

    def _look_for_update_mode(self) -> None:
        """No serial port: is a tinySA in update mode (a stopped install, a backup not yet turned off and on)?"""
        if time.monotonic() - self._dfu_seen < 6:
            return
        self._dfu_seen = time.monotonic()
        try:
            _tools, runner = self._runner()
            there = dfu.found_in_list(runner.list_dfu()) or runner.driverless_present()
        except (dfu.DfuError, OSError):
            there = False
        with self.lock:
            self.in_dfu = there

    def stop(self) -> None:
        self._stop.set()
        if self.session:
            self.session.close()

    # ---- actions the page calls -----------------------------------------------------------

    def connect(self, port: str = "") -> bool:
        if not port:
            found = [p.device for p in self.env.list_ports()]
            if not found:
                self._say("")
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
            self._say("")
        elif self.latest:
            self._say("")
        else:
            self._say("Connected. Firmware page unreachable.", error=True)

    def check(self) -> bool:
        def work(log, progress):
            return self.env.latest_release()

        def done(rel):
            self.latest = rel
            if self.session and self.session.tinysa:
                self._status_after_connect()
            else:
                self._say("")

        return self._run("Checking latest firmware", work, done)

    # ---- the checklist boxes ------------------------------------------------------------------

    def _mark(self, i: int, state: str | None = None, **fields) -> None:
        with self.lock:
            if self.onetime:
                ck.set_step(self.onetime, i, state, **fields)


    def _open(self, kind: str, title: str) -> dict:
        check = ck.new(kind, title)
        with self.lock:
            self.onetime = check
        return check

    def _installed_label(self) -> str:
        info = self.session.info if self.session and self.session.tinysa else None
        return dev.version_label(info.version).upper() if info and info.version else ""

    def update_target(self) -> dict:
        """UPDATE FIRMWARE: open the install box (SD card update) or the one-time update box, or nothing."""
        connected = bool(self.session and self.session.tinysa)
        if not connected and not self.in_dfu:
            return {"action": "none"}
        latest = dev.version_label(self.latest.version).upper() if self.latest else ""
        if connected:
            info = self.session.info
            if info.sd_update:
                if self.latest and info.version and info.version >= self.latest.version:
                    return {"action": "none"}
                self._open("install", f"INSTALL {latest or 'THE NEWEST FIRMWARE'}?")
                self._mark(0, "done", extra=self._installed_label())
                if latest:
                    self._mark(1, "done", extra=latest)
                return {"action": "confirm"}
        self._open("onetime", f"ONE-TIME UPDATE TO {latest or 'THE NEWEST FIRMWARE'}")
        if connected:
            self._mark(2, "done", extra=self._installed_label())
        return {"action": "onetime"}

    def backup_target(self) -> dict:
        """BACKUP: open the back up box (it has RESTORE too)."""
        connected = bool(self.session and self.session.tinysa)
        if not connected and not self.in_dfu:
            return {"action": "none"}
        self._open("backup", "BACK UP TINYSA?")
        if connected:
            self._mark(0, "done", extra=self._installed_label())
        return {"action": "backup"}

    def restore_target(self) -> dict:
        """RESTORE (or OTHER FILE): pick a backup, check it, and open the restore box with its version."""
        connected = bool(self.session and self.session.tinysa)
        if not connected and not self.in_dfu:
            return {"action": "none"}
        path = (self.pick_backup or self._pick_backup)()
        if not path:
            return {"action": "none"}
        why = dfu.check_backup(path)
        if why:
            self._say(why, error=True)
            return {"action": "none"}
        self.backup_file = path
        self._open("restore", "RESTORE BACKUP?")
        self._mark(0, "done", extra=dfu.backup_version(path))
        return {"action": "restore"}

    def _pick_backup(self) -> Path | None:
        if self.window is None:
            return None
        import webview
        start = self.folder if self.folder.is_dir() else Path.home()
        chosen = self.window.create_file_dialog(webview.FileDialog.OPEN, directory=str(start),
                                                file_types=("tinySA backups (*.bin)",))
        if not chosen:
            return None
        return Path(chosen[0] if isinstance(chosen, (list, tuple)) else chosen)

    def start(self) -> bool:
        """The box's go button: INSTALL, START, BACKUP or RESTORE."""
        with self.lock:
            check = self.onetime
            if not check or check["phase"] != "confirm":
                return False
            check["phase"] = "run"
            check["title"] = check["title"].rstrip("?")
        kind = check["kind"]
        return {"install": self.update, "onetime": self.one_time_update, "backup": self.backup,
                "restore": self.restore}[kind]()

    def _job(self, label: str, run) -> bool:
        """Run a checklist job: a failure marks the step that was running."""
        self.cancel_flag.clear()
        self.zadig_go.clear()

        def work(log, progress):
            try:
                return run(log, progress)
            except Exception:
                with self.lock:
                    if self.onetime:
                        ck.fail_running(self.onetime)
                raise

        def done(_r):
            with self.lock:
                self.progress = 1.0
                if self.onetime:
                    self.onetime["done"] = True
            self._say("")

        return self._run(label, work, done)

    def _wait_for(self, cond, seconds: float, step: int, what: str) -> None:
        end = time.monotonic() + seconds
        while not cond():
            if self.cancel_flag.is_set():
                raise jobs.JobError(f"Canceled. {what}")
            if time.monotonic() > end:
                self._mark(step, "fail")
                raise jobs.JobError(f"Timed out. {what}")
            self.env.sleep(2.0)

    def _dfu_there(self, runner) -> bool:
        return dfu.found_in_list(runner.list_dfu())

    def _write(self, runner, step: int, write, ok, what: str):
        """One transfer in update mode, with its percentage. Unplugged: the return mark and KEEP PLUGGED IN go
        red, and the transfer starts over once the tinySA is back in update mode. Failed with the tinySA still
        there: the step fails."""
        while True:
            self._mark(step, "now", plug="on", pct="0%", retry=False)

            def pct(a, b, step=step):
                self._mark(step, None, pct=f"{a}%")
                self._progress(a, b)

            with self.lock:
                self.onetime["writing"] = True
            try:
                rc, out = write(pct)
            finally:
                with self.lock:
                    self.onetime["writing"] = False
            if ok(rc, out):
                return out
            if not self._dfu_there(runner):
                self._mark(step, None, plug="off", retry=True)
                self._wait_for(lambda: self._dfu_there(runner), WAIT_PLUG_BACK, step,
                               "Plug the tinySA back in, then try again. " + what)
                continue
            last = [ln.strip() for ln in str(out).splitlines() if ln.strip()][-1:] or ["no output"]
            self._mark(step, "fail", retry=True)
            raise jobs.JobError(f"The transfer did not finish ({last[0]}). {what}")

    def _progress(self, a, b) -> None:
        with self.lock:
            self.progress = a / b if b else 0.0

    def _update_mode(self, step_mode: int, step_driver: int, what: str):
        """reset dfu, then wait for exactly one tinySA in update mode and a driver dfu-util can use.
        Returns the tools and the runner."""
        folder = dfu.cache_dir()
        tools, runner = self._runner()
        self._mark(step_mode, "now")
        with self.lock:
            s, self.session = self.session, None
            self.files, self.files_msg = [], ""
        if s and s.tinysa:
            try:
                s.tinysa.reset_dfu()        # firmware without "reset dfu" restarts normally: the bullets cover it
            except (LinkError, OSError):
                pass
        if s:
            s.close()
        self._wait_for(lambda: dfu.found_in_list(runner.list_dfu()) or runner.driverless_present()
                       or runner.other_driver_present(), WAIT_UPDATE_MODE, step_mode, what)
        listed = runner.list_dfu()
        if dfu.count_in_list(listed) > 1:
            self._mark(step_mode, "fail")
            raise jobs.JobError("More than one device is in update mode. Unplug the others, then try again. " + what)
        self._mark(step_mode, "done")
        if dfu.found_in_list(listed):
            self._mark(step_driver, "done", extra="INSTALLED")
        else:
            self._driver(runner, tools, folder, step_driver, what)
        return tools, runner

    def _hint(self, step: int, *which: int) -> None:
        """Turn these bullets of a step green."""
        with self.lock:
            if self.onetime:
                for i in which:
                    self.onetime["steps"][step]["hints"][i][0] = "on"

    def _driver(self, runner, tools, folder, step: int, what: str) -> None:
        """USB DRIVER: nothing opens until OPEN ZADIG is pressed. Then each bullet turns green when the app sees it
        happen: Zadig started (Yes in the Windows prompt), the driver there (picked, WinUSB, Install Driver: Windows
        keeps the app from reading Zadig's own window, so those three show together), Zadig closed. The step ends
        only once Zadig has closed with the driver there."""
        self._mark(step, "now")
        with self.lock:
            if self.onetime:
                self.onetime["ask"] = "zadig"
        self.zadig_go.clear()
        try:
            self._wait_for(self.zadig_go.is_set, WAIT_DRIVER, step, what)
        finally:
            with self.lock:
                if self.onetime:
                    self.onetime["ask"] = ""
        # another program's driver: Zadig must list devices that have one, to replace it with WinUSB
        dfu.write_zadig_ini(folder, list_all=runner.other_driver_present())
        try:
            proc = runner.start_zadig(tools["zadig-2.9.exe"])
        except dfu.ZadigRefused as e:
            self._mark(step, "fail")
            raise jobs.JobError(f"{e} {what}") from e
        self._hint(step, 0)
        state = {"driver": False, "open": True}

        def closed_with_driver() -> bool:
            if not state["driver"] and dfu.found_in_list(runner.list_dfu()):
                state["driver"] = True
                self._hint(step, 1, 2, 3)
            running = proc.running() if proc is not None else None
            if running is None:             # no handle to watch: the driver alone ends the step
                return state["driver"]
            state["open"] = running
            return not running

        self._wait_for(closed_with_driver, WAIT_DRIVER, step, what)
        if not state["driver"] and dfu.found_in_list(runner.list_dfu()):
            state["driver"] = True
            self._hint(step, 1, 2, 3)
        if not state["driver"]:
            self._mark(step, "fail")
            raise jobs.JobError(f"Zadig closed before the driver was installed. {what}")
        self._hint(step, 4)
        self._mark(step, "done", extra="INSTALLED")

    def zadig_open(self) -> None:
        """OPEN ZADIG on the USB DRIVER step."""
        with self.lock:
            asked = bool(self.onetime and self.onetime.get("ask") == "zadig")
        if asked:
            self.zadig_go.set()

    def _off_on(self, runner, step_off: int, what: str) -> jobs.Session:
        """TURN TINYSA OFF (update mode is gone), TURN TINYSA ON (a serial port is back), then connect."""
        self._mark(step_off, "now")
        self._wait_for(lambda: not (self._dfu_there(runner) or runner.driverless_present()), WAIT_POWER_CYCLE,
                       step_off, what)
        self._mark(step_off, "done", status=["off", "DISCONNECTED"])
        self._mark(step_off + 1, "now")
        self._wait_for(lambda: bool(self.env.list_ports()), WAIT_POWER_CYCLE, step_off + 1, what)
        s = jobs.Session("COM?", env=self.env)
        jobs._reconnect_after_restart(s, self.env, None, gone_first=False)
        self._mark(step_off, None, status=None)
        self._mark(step_off + 1, "done", status=["on", "CONNECTED"])
        return s

    def _after_restart(self, s: jobs.Session) -> None:
        files, msg = [], ""
        try:
            files = s.tinysa.sd_list()
            msg = "" if files else "THE SD CARD IS EMPTY."
        except LinkError as e:
            msg = str(e).upper()
        with self.lock:
            self.session, self.files, self.files_msg = s, files, msg
            self.in_dfu = False

    # ---- UPDATE FIRMWARE: the SD card update -------------------------------------------------

    def update(self) -> bool:
        def run(log, progress):
            def wait_back():
                self._wait_for(lambda: bool(self.env.list_ports()), WAIT_PLUG_BACK, 3,
                               "Plug the tinySA back in, then press UPDATE FIRMWARE.")
                s = self.session
                for name in [p.device for p in self.env.list_ports()]:
                    try:
                        jobs.leave_usbdisk(self.env, name)
                        s.port = name
                        break
                    except (OSError, LinkError):
                        pass
                jobs._reconnect_after_restart(s, self.env, None, gone_first=False)

            v = jobs.update_firmware(self.session, log, progress, step=self._mark, wait_back=wait_back)
            try:
                files = self.session.tinysa.sd_list()
                with self.lock:
                    self.files = files
            except LinkError:
                pass
            return v

        return self._job("Starting update", run)

    # ---- the one-time update (USB DFU), for firmware older than the SD card update -----------

    def one_time_update(self) -> bool:
        if not self.onetime or self.onetime["kind"] != "onetime":
            self.update_target()
            with self.lock:
                self.onetime["phase"] = "run"
                self.onetime["title"] = self.onetime["title"].rstrip("?")
        quit_text = "Nothing was installed. Press UPDATE FIRMWARE to try again."

        def run(log, progress):
            self._mark(0, "now")
            rel = self.latest or self.env.latest_release()
            self.latest = rel
            data = self.env.download(rel)
            folder = dfu.cache_dir()
            folder.mkdir(parents=True, exist_ok=True)
            image = folder / rel.filename
            image.write_bytes(data)
            self._mark(0, "done")

            self._mark(1, "now")
            tools, runner = self._runner()
            self._mark(1, "done")
            with self.lock:
                if self.onetime["steps"][2]["state"] == "todo":     # from update mode: nothing to read it from
                    ck.set_step(self.onetime, 2, "done")

            log("Waiting for update mode")
            tools, runner = self._update_mode(3, 4, quit_text)

            log("Installing the firmware")
            self._write(runner, 5, lambda pct: runner.flash(image, pct), dfu.flash_ok,
                        "The tinySA is still in update mode: press UPDATE FIRMWARE to try again.")
            self._mark(5, "done", plug="", pct="100%")

            self._mark(6, "now")
            log("Waiting for the tinySA to restart")
            s = jobs.Session("COM?", env=self.env)
            info = jobs._reconnect_after_restart(s, self.env, None, gone_first=False)
            if info.version != rel.version:
                self._mark(6, "fail")
                raise jobs.JobError(f"The tinySA restarted with {dev.version_label(info.version)} instead of "
                                    f"{dev.version_label(rel.version)}. Press UPDATE FIRMWARE to try again.")
            self._after_restart(s)
            self._mark(6, "done", extra=dev.version_label(info.version).upper())
            return info

        return self._job("Starting one-time update", run)

    # ---- BACKUP and RESTORE: the whole flash, firmware, settings and calibration -------------

    def backup(self) -> bool:
        quit_text = "Nothing was saved. Turn the tinySA off and on to use it."

        def run(log, progress):
            log("Switching the tinySA to update mode")
            _tools, runner = self._update_mode(1, 2, quit_text)
            log("Backing up the tinySA")
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                self._mark(3, "fail")
                raise jobs.JobError(f"Can't create the SAVE TO folder ({e}). Turn the tinySA off and on, pick "
                                    "another folder, then try again.") from e
            stamp = f"{self.now():%Y-%m-%d %H%M%S}"
            holder = {}

            def write(pct):
                holder["out"] = jobs.free_name(self.folder, f"tinySA backup {stamp}.bin")
                return runner.upload(holder["out"], pct)

            def ok(rc, _text):
                good = dfu.upload_ok(rc, holder["out"])
                if not good:
                    try:
                        holder["out"].unlink()
                    except OSError:
                        pass
                return good

            self._write(runner, 3, write, ok, quit_text)
            tmp = holder["out"]
            data = tmp.read_bytes()
            version = dfu.backup_version(tmp, data)
            out = tmp
            if version:                     # the version in the name too, for the person looking at the folder
                named = jobs.free_name(self.folder, f"tinySA backup {version} {stamp}.bin")
                try:
                    tmp.rename(named)
                    out = named
                except OSError:
                    pass
            try:
                out.with_name(out.name + ".sha256").write_text(f"{dfu.sha256(data)}  {out.name}\n", encoding="ascii")
            except OSError:
                pass
            self._mark(0, "done", extra=version)
            self._mark(3, "done", plug="", pct="", extra=version)

            log("Turn the tinySA off and on")
            s = self._off_on(runner, 4, f"The backup is saved as {out.name}. Turn the tinySA off and on to use it.")
            self._mark(6, "now")
            self._after_restart(s)
            self._mark(6, "done", extra=dev.version_label(s.info.version).upper() if s.info.version else "")
            return out

        return self._job("Backing up the tinySA", run)

    def restore(self) -> bool:
        path = self.backup_file
        if not path:
            return False
        quit_text = "Nothing was written. Turn the tinySA off and on to use it."
        from_dfu = not (self.session and self.session.tinysa)

        def run(log, progress):
            why = dfu.check_backup(path)
            if why:
                self._mark(0, "fail")
                raise jobs.JobError(why + " Nothing was written.")
            data = path.read_bytes()
            want = dfu.backup_version(path, data)
            image = dfu.cache_dir() / "restore.bin"
            image.parent.mkdir(parents=True, exist_ok=True)
            image.write_bytes(data)
            if dfu.sha256(image.read_bytes()) != dfu.sha256(data):
                self._mark(0, "fail")
                raise jobs.JobError("The backup could not be copied whole. Nothing was written.")
            log("Switching the tinySA to update mode")
            _tools, runner = self._update_mode(1, 2, quit_text)
            if from_dfu:                    # no serial port: prove it is the tinySA the backup came from
                area = dfu.cache_dir() / "config-check.bin"
                try:
                    area.unlink()
                except OSError:
                    pass
                rc, _out = runner.upload(area, None, dfu.CONFIG_START, dfu.CONFIG_SIZE)
                try:
                    got = area.read_bytes() if rc == 0 else b""
                except OSError:
                    got = b""
                if not dfu.same_unit(data, got):
                    self._mark(0, "fail")
                    raise jobs.JobError("Not the tinySA this backup came from. Nothing was written.")

            log("Restoring the backup")
            self._write(runner, 3, lambda pct: runner.flash(image, pct), dfu.flash_ok,
                        "Turn the tinySA off, hold the jog wheel in, turn it on, then press RESTORE again.")
            self._mark(3, "done", plug="", pct="100%")

            log("Waiting for the tinySA to restart")
            s = self._off_on(runner, 4, quit_text)
            self._mark(6, "now")
            self._after_restart(s)
            got = dev.version_label(s.info.version).upper() if s.info.version else ""
            if want and got and want != got and not want.startswith("RX"):
                self._mark(6, "fail", extra=got)
                raise jobs.JobError(f"The tinySA restarted with {got} instead of {want}. Press BACKUP, then RESTORE "
                                    "to try again.")
            self._mark(6, "done", extra=got or want)
            return s.info

        return self._job("Restoring the backup", run)

    def cancel_one_time(self) -> None:
        """CANCEL or CLOSE on the checklist box: close it before it starts or once it is finished; while it runs,
        cancel the waiting (never a transfer halfway)."""
        with self.lock:
            ot = self.onetime
            if not ot:
                return
            writing = ot["writing"]
            running = ot["phase"] == "run" and bool(self.busy)
        if writing:
            return
        if running:
            self.cancel_flag.set()
        else:
            with self.lock:
                self.onetime = None

    def clock_close(self) -> None:
        with self.lock:
            self.clock = None

    def refresh(self) -> bool:
        def work(log, progress):
            return self.session.tinysa.sd_list()

        def done(files):
            with self.lock:
                self.files, self.files_msg = files, "" if files else "THE SD CARD IS EMPTY."
            self._say("")

        return self._run("Reading SD card", work, done)

    def copy(self, names: list[str]) -> bool:
        by_name = {f.name: f for f in self.files}
        files = [by_name[n] for n in names if n in by_name and file_type(by_name[n]) != "Folder"]
        if not files:
            return False
        folder = self.folder

        def work(log, progress):
            return jobs.copy_files(self.session, files, folder, log, progress)

        def done(saved):
            self._say("")

        return self._run("Copying", work, done)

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
                self._say("")

        return self._run("Deleting", work, done)

    def reset(self, presets: bool = False, files: bool = False) -> bool:
        """The tinySA's own PRESET > STORE > FACTORY DEFAULTS over USB: default settings, stored as the startup preset
        (main.c: recall defaults, save 0). Calibration lives in the config area, which these never write."""
        if not (self.session and self.session.tinysa):
            return False

        def work(log, progress):
            t = self.session.tinysa
            log("Resetting")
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
                self._say("")

        return self._run("Resetting", work, done)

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
                t, d = ck.clock_parts(back)
                with self.lock:
                    self.clock = {"time": t, "date": d}
                self._say("")
            else:
                self._say("The tinySA did not report its clock. Press SET CLOCK to try again.", error=True)

        return self._run("Setting clock", work, done)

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
            self._say("")

        return self._run("Calibrating touch", work, done)

    def ultra_on(self) -> bool:
        """Ultra mode on and saved on the tinySA, after the person accepted the limits in the window."""
        if not (self.session and self.session.tinysa):
            return False

        def work(log, progress):
            self.session.tinysa.ultra_on()

        def done(_r):
            with self.lock:
                self.progress = 1.0
            self._say("")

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
                self._say("")

        return "" if self._run("Writing presets", work, done) else "THE APP IS BUSY. TRY AGAIN IN A MOMENT."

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
        self._say("")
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
