"""The two jobs of the app, free of any window code so they can be tested end to end.

Update Firmware (SD card method, firmware main.c cmd_usbdisk / cmd_fwupdate):
  download the newest file -> USB DISK mode -> copy it to the card -> leave USB DISK mode
  -> the tinySA checks the file (dry run) -> the tinySA installs it and restarts
  -> reconnect and confirm the new version -> delete the file from the card.
Copy Files: sd_list, then sd_read for each selected file.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from tinysa_updater import device as dev
from tinysa_updater import drives, firmware, ports
from tinysa_updater.link import Link, LinkError

MIN_BATTERY_MV = 3500        # fw_update.c FWU_MIN_BATTERY_MV
RESTART_TIMEOUT = 120.0


class JobError(Exception):
    """A plain-language failure with what to do about it."""


class NeedsManualUpdate(JobError):
    """The tinySA firmware is too old for the SD card update."""


@dataclass
class Env:
    """Everything that touches the outside world, replaceable in tests."""
    list_ports: object = ports.list_tinysa_ports
    open_stream: object = ports.open_serial
    latest_release: object = firmware.latest_release
    download: object = firmware.download
    removable_letters: object = drives.removable_letters
    wait_for_drive: object = drives.wait_for_drive
    sleep: object = time.sleep
    restart_timeout: float = RESTART_TIMEOUT
    usbdisk_timeout: float = 30.0


@dataclass
class Session:
    port: str
    env: Env = field(default_factory=Env)
    link: Link | None = None
    tinysa: dev.TinySA | None = None
    info: dev.DeviceInfo | None = None

    def connect(self) -> dev.DeviceInfo:
        self.close()
        self.link = Link(self.env.open_stream(self.port))
        try:
            self.link.sync()
            self.tinysa = dev.TinySA(self.link)
            self.info = self.tinysa.info()
        except LinkError:
            self.close()
            raise
        return self.info

    def close(self) -> None:
        if self.link:
            self.link.close()
        self.link = None
        self.tinysa = None


def _say(log, text: str) -> None:
    if log:
        log(text)


# ---- Update Firmware --------------------------------------------------------------------

def check_latest(env: Env) -> firmware.Release:
    return env.latest_release()


def update_firmware(s: Session, log=None, progress=None, step=None, wait_back=None) -> str:
    """Run the whole update. Returns the version text the tinySA reports afterwards.

    step(i, state, **fields) marks the install checklist (checklist.INSTALL: 0 installed firmware, 1 firmware file,
    2 USB disk mode, 3 copy to SD card, 4 file check, 5 install, 6 confirm version). wait_back() is called when the
    tinySA goes away while the file is copied: it returns once the tinySA is connected again, and the copy starts
    over from USB disk mode.
    """
    mark = step or (lambda *a, **k: None)
    env = s.env
    info = s.info or s.connect()
    if not info.sd_update:
        raise NeedsManualUpdate(
            f"The firmware on this tinySA ({dev.version_label(info.version)}) is too old to "
            "update from the SD card. Press UPDATE FIRMWARE for the one-time update.")
    if info.battery_mv is not None and 0 < info.battery_mv < MIN_BATTERY_MV:
        raise JobError(f"Battery is at {info.battery_mv} mV. The tinySA needs at least "
                       f"{MIN_BATTERY_MV} mV to update. Charge it, then try again.")

    _say(log, "Checking latest firmware")
    rel = env.latest_release()
    if info.version and info.version >= rel.version:
        _say(log, f"Already up to date ({dev.version_label(info.version)})")
        return info.version_text

    _say(log, f"Downloading {rel.filename}")
    data = env.download(rel)
    mark(1, "done", extra=dev.version_label(rel.version).upper())

    while True:
        t = s.tinysa
        before = env.removable_letters()
        mark(2, "now")
        _say(log, "Switching the tinySA to USB DISK mode")
        t.usbdisk(True)
        try:
            try:
                root = env.wait_for_drive(before, timeout=env.usbdisk_timeout)
            except TimeoutError:
                raise JobError("The SD card did not show up as a drive. Check that a card is in "
                               "the tinySA, then try again.") from None
            mark(2, "done")
            mark(3, "now", plug="on", pct="0%", retry=False)
            _say(log, "Copying the firmware to the SD card")
            target = Path(root) / dev.SD_FW_NAME

            def pct(a, b):
                mark(3, None, pct=f"{a * 100 // b}%")
                if progress:
                    progress(a, b)

            try:
                _write_verified(target, data, pct)
            except JobError:
                if wait_back is None or Path(root).exists():
                    raise
                mark(3, None, plug="off", retry=True)        # unplugged while copying: wait, then start over
                s.close()
                wait_back()
                mark(3, None, plug="on", retry=False, pct="")
                continue
            mark(3, "done", plug="", pct="100%")
        finally:
            if s.tinysa:
                _usbdisk_off(s.tinysa, env)
        break
    _say(log, "Left USB DISK mode")

    mark(4, "now")
    _say(log, "The tinySA is checking the file")
    try:
        t.fw_check()
    except dev.FwCheckError as e:
        raise JobError(f"The tinySA refused the file: {e}") from None
    mark(4, "done")
    mark(5, "now")
    _say(log, "Installing, don't unplug the tinySA")
    try:
        t.fw_flash()
    except dev.FwCheckError as e:
        raise JobError(f"The tinySA refused the file: {e}") from None
    s.close()

    _say(log, "Waiting for the tinySA to restart")
    info2 = _reconnect_after_restart(s, env, progress)
    mark(5, "done")
    mark(6, "now")
    if info2.version != rel.version:
        raise JobError(f"The tinySA restarted with {dev.version_label(info2.version)} instead "
                       f"of {dev.version_label(rel.version)}. Run Update Firmware again.")
    try:
        s.tinysa.sd_delete(dev.SD_FW_NAME)
        _say(log, f"Removed {dev.SD_FW_NAME} from the SD card")
    except LinkError:
        _say(log, f"Could not remove {dev.SD_FW_NAME} from the SD card (harmless)")
    mark(6, "done", extra=dev.version_label(info2.version).upper())
    _say(log, f"Done: the tinySA runs {dev.version_label(info2.version)}")
    return info2.version_text


CHUNK = 16 * 1024


def _write_verified(path: Path, data: bytes, progress=None) -> None:
    try:
        with open(path, "wb") as f:
            for i in range(0, len(data), CHUNK):
                f.write(data[i:i + CHUNK])
                if progress:
                    progress(min(i + CHUNK, len(data)), len(data))
            f.flush()
            os.fsync(f.fileno())
        if path.read_bytes() != data:
            raise JobError("The file on the SD card does not match the download. "
                           "The card may be failing.")
    except OSError as e:
        raise JobError(f"Can't write to the SD card ({e}). Check that the card is not "
                       "full or write protected.") from e


def leave_usbdisk(env: Env, port: str) -> None:
    """A tinySA plugged back in while it was in USB DISK mode is still in it: its console takes "usbdisk off"
    (main.c: the console stays up in USB DISK mode since v1.4-252), so connect can read it again."""
    link = Link(env.open_stream(port))
    try:
        link.sync()
        link.command("usbdisk off")
    finally:
        link.close()


def _usbdisk_off(t: dev.TinySA, env: Env) -> None:
    t.usbdisk(False)
    deadline = time.monotonic() + 15
    while t.usbdisk_state():
        if time.monotonic() > deadline:
            raise JobError("The tinySA did not leave USB DISK mode. Touch its screen, then "
                           "try again.")
        env.sleep(0.5)


def _reconnect_after_restart(s: Session, env: Env, progress=None, gone_first: bool = True) -> dev.DeviceInfo:
    """Wait for the restart (port goes away), then connect again as soon as the tinySA answers.

    The new firmware can bring a new COM port (new USB IDs since v1.4-273), so any tinySA
    port is accepted, the old one first. gone_first=False: the port is already gone (update mode), so a port that
    is there is the tinySA back again.
    """
    old = s.port
    start = time.monotonic()

    def tick():
        elapsed = time.monotonic() - start
        if progress:
            progress(min(elapsed, env.restart_timeout), env.restart_timeout)
        if elapsed > env.restart_timeout:
            raise JobError("The tinySA did not come back after the update. Unplug it, turn "
                           "it off and on, then press Connect. If the screen stays black, "
                           "follow section 5 of the How-To guide.")

    # 1. the port goes away when the install starts (give up waiting for that after 30 s)
    while gone_first and old in [p.device for p in env.list_ports()] and time.monotonic() - start < 30:
        tick()
        env.sleep(1.0)
    # 2. connect as soon as a tinySA answers
    while True:
        tick()
        names = [p.device for p in env.list_ports()]
        for name in ([old] if old in names else []) + [n for n in names if n != old]:
            s.port = name
            try:
                return s.connect()
            except (OSError, LinkError):
                s.close()
        env.sleep(2.0)


# ---- Copy Files -------------------------------------------------------------------------

def list_files(s: Session) -> list[dev.SdFile]:
    if not s.tinysa:
        s.connect()
    return s.tinysa.sd_list()


def free_name(folder: Path, name: str) -> Path:
    """name, or name_1, name_2 ... so an older copy is never overwritten. Only the last part of the name the
    tinySA sends is used, without characters Windows forbids, so the file always lands in folder."""
    name = re.sub(r'[\x00-\x1f<>:"|?*]', "_", name.replace("\\", "/").rsplit("/", 1)[-1]).strip(" .")
    name = name or "file"
    p = folder / name
    stem, suffix = os.path.splitext(name)
    n = 1
    while p.exists():
        p = folder / f"{stem}_{n}{suffix}"
        n += 1
    return p


def copy_files(s: Session, files: list[dev.SdFile], folder: Path, log=None,
               progress=None) -> list[Path]:
    if not s.tinysa:
        s.connect()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise JobError(f"Can't create the folder {folder} ({e}). Pick another folder.") from e
    total = sum(f.size for f in files) or 1
    done = 0
    saved = []
    for f in files:
        _say(log, f"Copying {f.name}")
        data = s.tinysa.sd_read(
            f, (lambda got, _n, base=done: progress(base + got, total)) if progress else None)
        out = free_name(folder, f.name)
        try:
            out.write_bytes(data)
        except OSError as e:
            raise JobError(f"Can't save {out} ({e}). Check the folder and free space.") from e
        saved.append(out)
        done += f.size
        if progress:
            progress(done, total)
    _say(log, f"Copied {len(saved)} file(s) to {folder}")
    return saved
