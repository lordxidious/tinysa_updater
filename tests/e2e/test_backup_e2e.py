"""BACKUP, RESTORE, update mode and the transfers' unplug and retry, end to end against the simulated tinySA."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_jobs_e2e import World  # noqa: E402

from tinysa_updater import dfu, jobs  # noqa: E402
from tinysa_updater.ui import controller as ctl  # noqa: E402

FLASH = bytes([0xA5]) * 1000 + b"tinySA4_v1.4-300-gabc1234" + bytes([0xA5]) * (262144 - 1025)


class FakeZadig:
    """Zadig after Yes in the Windows prompt: open for a moment, then it closes itself (exit_on_success)."""

    def __init__(self, open_polls=1):
        self.open_polls = open_polls

    def running(self):
        self.open_polls -= 1
        return self.open_polls >= 0


class FakeBackupDfu:
    """The tinySA in update mode after reset dfu, as dfu-util and Windows would show it."""

    def __init__(self, world, driver=True):
        self.world, self.driver = world, driver
        self.zadig, self.uploads, self.flashed = 0, [], None
        self.zadig_proc, self.zadig_refuse, self.zadig_no_driver = None, False, False
        self.upload_results = []                  # (rc, size, unplug) for the next uploads; then whole ones
        self.flash_results = []                   # (rc, unplug) for the next flashes; then good ones
        self.config = b""
        self.restore_version = "tinySA4_v1.4-300-gabc1234"
        self.hold = False                         # page tests: the tinySA stays unplugged until this is False

    def list_dfu(self):
        self.world.cycle()
        if self.world.sim.in_dfu and self.driver:
            return ('Found DFU: [0483:df11] ver=2200, devnum=5, cfg=1, intf=0, path="1-4", alt=0, '
                    'name="@Internal Flash"')
        return "dfu-util 0.9\n"

    def driverless_present(self):
        return self.world.sim.in_dfu and not self.driver

    def other_driver_present(self):
        return False

    def start_zadig(self, zadig):
        self.zadig += 1
        if self.zadig_refuse:                                   # No in the Windows prompt
            raise dfu.ZadigRefused("Zadig was not allowed to run.")
        if not self.zadig_no_driver:
            self.driver = True
        return self.zadig_proc or FakeZadig()

    def unplug(self, polls=3):
        """The cable comes out: update mode is gone for a few polls, then the tinySA is back in it."""
        sim, world = self.world.sim, self.world
        sim.in_dfu = False
        back = {"n": polls}
        old = world.cycle

        def cycle():
            if self.hold:
                return
            back["n"] -= 1
            if back["n"] <= 0:
                sim.in_dfu = True
                world.cycle = old
        world.cycle = cycle

    def upload(self, out, progress=None, start=dfu.FLASH_START, length=dfu.FLASH_SIZE):
        assert self.world.sim.in_dfu and not out.exists()
        if (start, length) == (dfu.CONFIG_START, dfu.CONFIG_SIZE):
            out.write_bytes(self.config)
            return 0, "Upload\t[=========================] 100%\n"
        rc, size, unplug = self.upload_results.pop(0) if self.upload_results else (0, len(FLASH), False)
        for pct in (30, 100 if rc == 0 else 45):
            if progress:
                progress(pct, 100)
        out.write_bytes(FLASH[:size])
        self.uploads.append(out)
        if unplug:
            self.unplug()
            return 74, "dfu-util: Error during upload\n"
        if rc == 0 and self.world.cycle_polls is None:
            self.world.cycle_polls = 4            # the person turns the tinySA off and on
        return rc, "Upload\t[=========================] 100%\n" if rc == 0 else "dfu-util: Error during upload\n"

    def flash(self, image, progress=None):
        assert self.world.sim.in_dfu and len(image.read_bytes()) == dfu.FLASH_SIZE
        rc, unplug = self.flash_results.pop(0) if self.flash_results else (0, False)
        for pct in (10, 55 if (rc or unplug) else 100):
            if progress:
                progress(pct, 100)
        if unplug:
            self.unplug()
            return 74, "dfu-util: Error during download\n"
        if rc:
            return rc, "dfu-util: Error during download\n"
        self.flashed = image.read_bytes()
        self.world.sim.in_dfu = False             # :leave: the tinySA restarts by itself
        self.world.sim.restarted_with = self.restore_version
        return 74, "Download\t[=========================] 100%\nFile downloaded successfully\n"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    tools = {n: (u, dfu.sha256(n.encode())) for n, (u, _h) in dfu.TOOLS.items()}
    monkeypatch.setattr(dfu, "TOOLS", tools)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    w = World(tmp_path, version="tinySA4_v1.4-300-gabc1234")
    c = ctl.Controller(env=w.env(), folder=tmp_path / "Documents" / "tinySA", watch=False)
    c.tools_getter = lambda url, timeout=0: next(n for n, (u, _h) in tools.items() if u == url).encode()
    fake = FakeBackupDfu(w)
    c.dfu_runner = fake
    c.connect("COM7")
    c.wait()
    return w, c, fake


def steps(c):
    return {s["label"]: s for s in c.state()["onetime"]["steps"]}


def make_backup(folder: Path, name="tinySA backup 2026-12-06 140509.bin", data=FLASH) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    p.write_bytes(data)
    p.with_name(p.name + ".sha256").write_text(f"{dfu.sha256(data)}  {p.name}\n", encoding="ascii")
    return p


def test_backup_whole_run(setup):
    w, c, fake = setup
    assert c.backup_target() == {"action": "backup"}
    st = c.state()["onetime"]
    assert st["title"] == "BACK UP TINYSA?" and st["phase"] == "confirm"
    assert [s["label"] for s in st["steps"]] == ["INSTALLED FIRMWARE", "UPDATE MODE", "USB DRIVER", "BACKUP",
                                                 "TURN TINYSA OFF", "TURN TINYSA ON", "CONFIRM VERSION"]
    assert steps(c)["INSTALLED FIRMWARE"]["extra"] == "V1.4-300"
    assert c.start()
    c.wait(20)
    s = steps(c)
    assert all(x["state"] == "done" for x in s.values()), s
    assert s["BACKUP"]["extra"] == "V1.4-300" and not s["BACKUP"]["plug"]
    assert s["TURN TINYSA OFF"]["status"] is None and s["TURN TINYSA ON"]["status"] == ["on", "CONNECTED"]
    assert s["CONFIRM VERSION"]["extra"] == "V1.4-300"
    saved = [p for p in c.folder.iterdir() if p.suffix == ".bin"]
    assert len(saved) == 1 and saved[0].name.startswith("tinySA backup V1.4-300 20")
    assert dfu.check_backup(saved[0]) == ""
    assert c.state()["connected"] and c.state()["status"] == ""


def test_backup_unplugged_then_back_starts_over(setup):
    w, c, fake = setup
    fake.upload_results = [(74, 1000, True)]
    seen = []
    real = c._wait_for

    def watch(cond, seconds, step, what):
        seen.append(dict(steps(c)["BACKUP"]))
        return real(cond, seconds, step, what)
    c._wait_for = watch
    c.backup_target()
    c.start()
    c.wait(20)
    gone = [x for x in seen if x["retry"]]
    assert gone and gone[0]["plug"] == "off" and gone[0]["pct"] == "45%"
    s = steps(c)
    assert s["BACKUP"]["state"] == "done" and not s["BACKUP"]["retry"]
    assert len(fake.uploads) == 2 and not fake.uploads[0].exists()            # the broken one is gone
    assert len([p for p in c.folder.iterdir() if p.suffix == ".bin"]) == 1


def test_backup_fails_while_plugged_in(setup):
    w, c, fake = setup
    fake.upload_results = [(74, 1000, False)]
    c.backup_target()
    c.start()
    c.wait(20)
    s = steps(c)["BACKUP"]
    assert s["state"] == "fail" and s["retry"] and s["pct"] == "45%" and s["plug"] == "on"
    assert c.state()["onetime"]["failed"] and c.state()["error"]
    assert steps(c)["TURN TINYSA OFF"]["state"] == "todo"
    assert not [p for p in c.folder.iterdir() if p.suffix == ".bin"]


def test_restore_whole_run_reads_the_version_inside(setup, tmp_path):
    w, c, fake = setup
    p = make_backup(tmp_path / "picked", "renamed by hand.bin")
    c.pick_backup = lambda: p
    assert c.restore_target() == {"action": "restore"}
    st = c.state()["onetime"]
    assert st["title"] == "RESTORE BACKUP?"
    assert steps(c)["BACKUP FILE"]["extra"] == "V1.4-300"                       # from inside the file
    assert c.start()
    c.wait(20)
    s = steps(c)
    assert all(x["state"] == "done" for x in s.values()), s
    assert fake.flashed == FLASH
    assert s["RESTORE"]["pct"] == "100%" and s["CONFIRM VERSION"]["extra"] == "V1.4-300"


def test_restore_unplugged_then_back_and_failed(setup, tmp_path):
    w, c, fake = setup
    p = make_backup(tmp_path / "picked")
    c.pick_backup = lambda: p
    fake.flash_results = [(0, True)]                 # unplugged halfway, then a whole run
    c.restore_target()
    c.start()
    c.wait(20)
    assert steps(c)["RESTORE"]["state"] == "done" and fake.flashed == FLASH
    c.cancel_one_time()                              # CLOSE
    fake.flashed = None
    fake.flash_results = [(1, False)]                # fails with the tinySA still there
    c.restore_target()
    c.start()
    c.wait(20)
    s = steps(c)["RESTORE"]
    assert s["state"] == "fail" and s["retry"] and s["pct"] == "55%" and s["plug"] == "on"
    assert fake.flashed is None


def test_restore_from_update_mode_checks_it_is_the_same_tinysa(setup, tmp_path):
    w, c, fake = setup
    p = make_backup(tmp_path / "picked")
    c.pick_backup = lambda: p
    with c.lock:
        c.session.close()
        c.session = None
    w.sim.in_dfu = True
    c._dfu_seen = 0
    c.tick()
    assert c.state()["in_dfu"]
    fake.config = b"\x00" * dfu.CONFIG_SIZE          # another tinySA's calibration
    c.restore_target()
    c.start()
    c.wait(20)
    assert steps(c)["BACKUP FILE"]["state"] == "fail" and fake.flashed is None
    assert "NOT THE TINYSA" in c.state()["status"]


def test_update_mode_is_seen_and_unlocks_update_and_backup(setup):
    w, c, fake = setup
    with c.lock:
        c.session.close()
        c.session = None
    w.sim.in_dfu = True
    c._dfu_seen = 0
    c.tick()
    st = c.state()
    assert st["in_dfu"] and not st["connected"] and st["status"] == ""
    assert c.update_target() == {"action": "onetime"}
    assert c.backup_target() == {"action": "backup"}
    assert steps(c)["INSTALLED FIRMWARE"]["extra"] == ""


def test_sd_copy_unplugged_then_back_starts_over(tmp_path):
    w = World(tmp_path, version="tinySA4_v1.4-300-gabc1234")
    drive = tmp_path / "drive"
    w.wait_for_drive = lambda before, timeout: (drive.mkdir(exist_ok=True), str(drive) + "/")[1]
    c = ctl.Controller(env=w.env(), folder=tmp_path / "docs", watch=False)
    c.connect("COM7")
    c.wait()
    real = jobs._write_verified
    calls = []

    def write(path, data, progress=None):
        calls.append(1)
        if len(calls) == 1:                          # the cable comes out halfway through the copy
            progress(len(data) // 2, len(data))
            drive.rmdir()
            raise jobs.JobError("Can't write to the SD card.")
        real(path, data, progress)
        (w.card / path.name).write_bytes(path.read_bytes())     # what the tinySA sees on its card

    jobs._write_verified, saved = write, jobs._write_verified
    try:
        seen = []
        real_wait = c._wait_for

        def watch(cond, seconds, step, what):
            seen.append(dict(steps(c)["COPY TO SD CARD"]))
            return real_wait(cond, seconds, step, what)
        c._wait_for = watch
        assert c.update_target() == {"action": "confirm"}
        c.start()
        c.wait(30)
    finally:
        jobs._write_verified = saved
    assert seen and seen[0]["retry"] and seen[0]["plug"] == "off" and seen[0]["pct"] == "50%"
    s = steps(c)
    assert all(x["state"] == "done" for x in s.values()), s
    assert s["COPY TO SD CARD"]["pct"] == "100%" and not s["COPY TO SD CARD"]["retry"]
    assert c.state()["installed"] == "v1.4-345" and len(calls) == 2


DRIVER_BULLETS = ["YES IN THE WINDOWS PROMPT", "PICK STM32 BOOTLOADER", "WINUSB IN THE DRIVER BOX", "PRESS INSTALL DRIVER",
                  "ZADIG CLOSES BY ITSELF"]


def until(cond, limit=15.0):
    import time
    end = time.monotonic() + limit
    while not cond():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.05)


def at_driver(setup):
    """A backup on a PC without the driver, stopped at USB DRIVER waiting for OPEN ZADIG."""
    w, c, fake = setup
    fake.driver = False
    c.backup_target()
    assert c.start()
    until(lambda: c.state()["onetime"]["ask"] == "zadig")
    return w, c, fake


def test_zadig_opens_only_when_asked_and_must_close(setup):
    w, c, fake = at_driver(setup)
    s = steps(c)
    assert fake.zadig == 0 and s["USB DRIVER"]["state"] == "now"
    assert s["USB DRIVER"]["hints"] == [["", t] for t in DRIVER_BULLETS]
    fake.zadig_proc = FakeZadig(open_polls=10 ** 9)                # nobody has closed Zadig yet
    c.zadig_open()
    until(lambda: [h[0] for h in steps(c)["USB DRIVER"]["hints"]] == ["on", "on", "on", "on", ""])
    assert steps(c)["USB DRIVER"]["state"] == "now" and fake.zadig == 1 and not fake.uploads
    fake.zadig_proc.open_polls = 0                                  # Zadig closes
    c.wait(20)
    s = steps(c)
    assert all(x["state"] == "done" for x in s.values()), s
    assert [h[0] for h in s["USB DRIVER"]["hints"]] == ["on"] * 5 and s["USB DRIVER"]["extra"] == "INSTALLED"


def test_zadig_cancel_before_it_opens(setup):
    w, c, fake = at_driver(setup)
    c.cancel_one_time()
    c.wait(20)
    assert fake.zadig == 0 and not fake.uploads
    assert "CANCELED" in c.state()["status"].upper()


def test_zadig_refused_in_the_windows_prompt(setup):
    w, c, fake = at_driver(setup)
    fake.zadig_refuse = True
    c.zadig_open()
    c.wait(20)
    assert steps(c)["USB DRIVER"]["state"] == "fail" and not fake.uploads
    assert "ZADIG WAS NOT ALLOWED TO RUN" in c.state()["status"].upper()


def test_zadig_closed_without_the_driver(setup):
    w, c, fake = at_driver(setup)
    fake.zadig_no_driver = True
    c.zadig_open()
    c.wait(20)
    s = steps(c)
    assert s["USB DRIVER"]["state"] == "fail" and not fake.uploads
    assert [h[0] for h in s["USB DRIVER"]["hints"]] == ["on", "", "", "", ""]
    assert "ZADIG CLOSED BEFORE THE DRIVER WAS INSTALLED" in c.state()["status"].upper()
