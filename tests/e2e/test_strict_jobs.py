"""Exact checks of the jobs: every log line, checklist mark, message, time limit and file they touch."""

import time
from pathlib import Path

import pytest
from test_jobs_e2e import World, session

from tinysa_updater import device as dev
from tinysa_updater import jobs
from tinysa_updater import link as link_mod
from tinysa_updater.link import LinkError
from tinysa_updater.ports import PortInfo

FULL_LOG = ["Checking latest firmware", "Downloading tinySA4_v1.4-345-gf38c7d7.bin",
            "Switching the tinySA to USB DISK mode", "Copying the firmware to the SD card", "Left USB DISK mode",
            "The tinySA is checking the file", "Installing, don't unplug the tinySA", "Waiting for the tinySA to restart",
            "Removed TSAFW.BIN from the SD card", "Done: the tinySA runs v1.4-345"]
FULL_STEPS = [((1, "done"), {"extra": "V1.4-345"}), ((2, "now"), {}), ((2, "done"), {}),
              ((3, "now"), {"plug": "on", "pct": "0%", "retry": False}), ((3, None), {"pct": "100%"}),
              ((3, "done"), {"plug": "", "pct": "100%"}), ((4, "now"), {}), ((4, "done"), {}), ((5, "now"), {}),
              ((5, "done"), {}), ((6, "now"), {}), ((6, "done"), {"extra": "V1.4-345"})]


class Clock:
    """time.monotonic for the jobs: moves `step` seconds each time it is read."""

    def __init__(self, step=1.0):
        self.t, self.step = 1000.0, step

    def __call__(self):
        self.t += self.step
        return self.t


def run(w, s=None, **kw):
    s = s or session(w)
    log, steps, prog = [], [], []
    out = jobs.update_firmware(s, log.append, lambda a, b: prog.append((a, b)),
                               lambda *a, **k: steps.append((a, k)), **kw)
    return out, log, steps, prog


def refused(w, s=None, exc=jobs.JobError, **kw):
    s = s or session(w)
    log = []
    with pytest.raises(exc) as e:
        jobs.update_firmware(s, log.append, **kw)
    return str(e.value), log


def test_env_defaults():
    e = jobs.Env()
    assert e.restart_timeout == 120.0 == jobs.RESTART_TIMEOUT and e.usbdisk_timeout == 30.0
    assert e.sleep is time.sleep
    assert jobs.MIN_BATTERY_MV == 3500 and jobs.CHUNK == 16384
    assert jobs.check_latest(jobs.Env(latest_release=lambda: "rel")) == "rel"


def test_full_update_exact(tmp_path):
    w = World(tmp_path)
    out, log, steps, prog = run(w)
    assert out == "tinySA4_v1.4-345-gf38c7d7"
    assert log == FULL_LOG and steps == FULL_STEPS
    assert prog[0] == (4096, 4096)
    assert [c for c in w.sim.log if c] == [
        "version", "vbat", "fwupdate", "usbdisk", "usbdisk on", "usbdisk off", "usbdisk", "fwupdate TSAFW.BIN",
        "fwupdate TSAFW.BIN flash", "version", "vbat", "fwupdate", "usbdisk", 'sd_delete "TSAFW.BIN"']
    assert not (w.card / "TSAFW.BIN").exists() and w.downloads == 1


def test_update_connects_when_needed(tmp_path):
    w = World(tmp_path)
    s = jobs.Session(w.port, env=w.env())
    out, log, _, _ = run(w, s)
    assert log == FULL_LOG


def test_update_runs_without_log_progress_or_steps(tmp_path):
    w = World(tmp_path)
    assert jobs.update_firmware(session(w)) == "tinySA4_v1.4-345-gf38c7d7"


def test_old_firmware_message(tmp_path):
    msg, log = refused(World(tmp_path, sd_update=False), exc=jobs.NeedsManualUpdate)
    assert msg == ("The firmware on this tinySA (v1.4-300) is too old to update from the SD card. "
                   "Press UPDATE FIRMWARE for the one-time update.")
    assert log == []


@pytest.mark.parametrize("mv, ok", [(3499, False), (1, False), (3500, True), (0, True)])
def test_battery_limit(tmp_path, mv, ok):
    w = World(tmp_path, battery_mv=mv)
    if ok:
        w.sim.battery_mv = 4000 if mv == 0 else mv          # the tinySA's own check is not the one tested here
        s = session(w)
        s.info.battery_mv = mv
        assert run(w, s)[1] == FULL_LOG
    else:
        msg, log = refused(w)
        assert msg == (f"Battery is at {mv} mV. The tinySA needs at least 3500 mV to update. "
                       "Charge it, then try again.")
        assert log == []


def test_battery_unknown_is_allowed(tmp_path):
    w = World(tmp_path)
    s = session(w)
    s.info.battery_mv = None
    assert run(w, s)[1] == FULL_LOG


@pytest.mark.parametrize("version", ["tinySA4_v1.4-345-gf38c7d7", "tinySA4_v1.4-346-gf38c7d7"])
def test_already_up_to_date(tmp_path, version):
    w = World(tmp_path, version=version)
    out, log, steps, prog = run(w)
    assert out == version and steps == [] and prog == [] and w.downloads == 0
    assert log == ["Checking latest firmware", f"Already up to date ({dev.version_label(dev.parse_version(version))})"]


def test_unknown_version_is_updated(tmp_path):
    w = World(tmp_path)
    s = session(w)
    s.info.version = None
    assert run(w, s)[1] == FULL_LOG


def test_no_card_message_and_disk_mode_left(tmp_path):
    w = World(tmp_path)
    w.sim.card = None
    seen = []
    w.wait_for_drive = lambda before, timeout: (seen.append((before, timeout)), (_ for _ in ()).throw(TimeoutError))
    msg, log = refused(w)
    assert msg == "The SD card did not show up as a drive. Check that a card is in the tinySA, then try again."
    assert seen == [(set(), 30.0)] and w.sim.disk_mode is False
    assert log == FULL_LOG[:3]


def test_drive_letters_are_read_before_usb_disk_mode(tmp_path):
    w = World(tmp_path)
    s = session(w)
    order = []
    s.env.removable_letters = lambda: (order.append(("letters", w.sim.disk_mode)), {"D"})[1]
    real = w.wait_for_drive
    s.env.wait_for_drive = lambda before, timeout: (order.append(("wait", before)), real(before, timeout))[1]
    run(w, s)
    assert order == [("letters", False), ("wait", {"D"})]


def test_file_check_and_install_refusals(tmp_path, monkeypatch):
    def no(self, name=dev.SD_FW_NAME):
        raise dev.FwCheckError("bad crc")
    monkeypatch.setattr(dev.TinySA, "fw_check", no)
    msg, log = refused(World(tmp_path / "a" if (tmp_path / "a").mkdir() is None else None))
    assert msg == "The tinySA refused the file: bad crc"
    assert log == FULL_LOG[:6]
    monkeypatch.undo()
    monkeypatch.setattr(dev.TinySA, "fw_flash", no)
    (tmp_path / "b").mkdir()
    msg, log = refused(World(tmp_path / "b"))
    assert msg == "The tinySA refused the file: bad crc"
    assert log == FULL_LOG[:7]


def test_wrong_version_after_restart(tmp_path):
    w = World(tmp_path)
    w.fw = jobs.firmware.check_image and __import__("sim_tinysa").make_firmware("tinySA4_v1.4-344-gf38c7d7")
    msg, log = refused(w)
    assert msg == "The tinySA restarted with v1.4-344 instead of v1.4-345. Run Update Firmware again."
    assert log == FULL_LOG[:8]


def test_file_left_on_the_card_is_harmless(tmp_path, monkeypatch):
    def broken(self, name):
        raise LinkError("x")
    monkeypatch.setattr(dev.TinySA, "sd_delete", broken)
    out, log, steps, _ = run(World(tmp_path))
    assert log == FULL_LOG[:8] + ["Could not remove TSAFW.BIN from the SD card (harmless)", FULL_LOG[9]]
    assert steps == FULL_STEPS


def test_unplugged_while_copying_waits_and_starts_over(tmp_path, monkeypatch):
    w = World(tmp_path)
    drive = tmp_path / "drive"
    w.wait_for_drive = lambda before, timeout: (drive.mkdir(exist_ok=True), str(drive) + "/")[1]
    s = session(w)
    s.env.wait_for_drive = w.wait_for_drive
    real, calls, waits = jobs._write_verified, [], []

    def write(path, data, progress=None):
        calls.append(path)
        if len(calls) == 1:
            drive.rmdir()
            raise jobs.JobError("gone")
        real(path, data, progress)
        (w.card / path.name).write_bytes(data)
    monkeypatch.setattr(jobs, "_write_verified", write)

    def back():
        waits.append(s.link)
        jobs.leave_usbdisk(s.env, s.port)
        s.connect()
    out, log, steps, _ = run(w, s, wait_back=back)
    assert waits == [None] and calls == [drive / "TSAFW.BIN"] * 2
    assert steps[:6] == FULL_STEPS[:4] + [((3, None), {"plug": "off", "retry": True}),
                                          ((3, None), {"plug": "on", "retry": False, "pct": ""})]
    assert steps[6:] == FULL_STEPS[1:]
    assert log == FULL_LOG[:4] + FULL_LOG[2:]


def test_copy_failure_is_reported_when_the_drive_is_still_there_or_no_wait(tmp_path, monkeypatch):
    def write(path, data, progress=None):
        raise jobs.JobError("card full")
    monkeypatch.setattr(jobs, "_write_verified", write)
    (tmp_path / "a").mkdir()
    w = World(tmp_path / "a")
    msg, _ = refused(w, wait_back=lambda: pytest.fail("no wait: the drive is still there"))
    assert msg == "card full" and w.sim.disk_mode is False
    (tmp_path / "b").mkdir()
    w = World(tmp_path / "b")
    w.wait_for_drive = lambda before, timeout: str(tmp_path / "gone") + "/"
    msg, _ = refused(w)
    assert msg == "card full"


def test_copy_progress_goes_to_the_checklist_and_the_caller(tmp_path):
    w = World(tmp_path)
    w.fw = __import__("sim_tinysa").make_firmware("tinySA4_v1.4-345-gf38c7d7", size=40000)
    out, log, steps, prog = run(w)
    assert [k for a, k in steps if a == (3, None)] == [{"pct": "40%"}, {"pct": "81%"}, {"pct": "100%"}]
    assert prog[:3] == [(16384, 40000), (32768, 40000), (40000, 40000)]


def test_write_verified(tmp_path, monkeypatch):
    data = bytes(range(256)) * 160
    f = tmp_path / "F.BIN"
    seen = []
    jobs._write_verified(f, data, lambda a, b: seen.append((a, b)))
    assert f.read_bytes() == data and seen == [(16384, 40960), (32768, 40960), (40960, 40960)]
    jobs._write_verified(f, b"x")
    assert f.read_bytes() == b"x"
    with pytest.raises(jobs.JobError) as e:
        jobs._write_verified(tmp_path / "no" / "F.BIN", b"x")
    assert str(e.value).startswith("Can't write to the SD card ([Errno 2] No such file or directory")
    assert str(e.value).endswith("). Check that the card is not full or write protected.")
    synced = []
    monkeypatch.setattr(jobs.os, "fsync", lambda fd: synced.append(fd))
    monkeypatch.setattr(Path, "read_bytes", lambda self: b"other")
    with pytest.raises(jobs.JobError) as e:
        jobs._write_verified(f, b"x")
    assert str(e.value) == "The file on the SD card does not match the download. The card may be failing."
    assert len(synced) == 1 and isinstance(synced[0], int)


def test_usbdisk_off_waits_15_seconds_half_a_second_at_a_time(monkeypatch):
    class T:
        def __init__(self, on_for):
            self.on_for, self.calls = on_for, []

        def usbdisk(self, on):
            self.calls.append(on)

        def usbdisk_state(self):
            self.on_for -= 1
            return self.on_for >= 0
    monkeypatch.setattr(jobs.time, "monotonic", Clock())
    sleeps = []
    env = jobs.Env(sleep=sleeps.append)
    t = T(on_for=3)
    jobs._usbdisk_off(t, env)
    assert t.calls == [False] and sleeps == [0.5] * 3
    sleeps.clear()
    with pytest.raises(jobs.JobError) as e:
        jobs._usbdisk_off(T(on_for=100), env)
    assert str(e.value) == "The tinySA did not leave USB DISK mode. Touch its screen, then try again."
    assert sleeps == [0.5] * 15


def test_leave_usbdisk_sends_off_and_always_closes(tmp_path, monkeypatch):
    w = World(tmp_path)
    w.sim.disk_mode = True
    jobs.leave_usbdisk(w.env(), "COM7")
    assert w.sim.disk_mode is False and w.stream.closed
    assert [c for c in w.sim.log] == ["", "", "usbdisk off"]
    monkeypatch.setattr(link_mod.time, "monotonic", Clock(10))
    with pytest.raises(LinkError):
        jobs.leave_usbdisk(jobs.Env(open_stream=lambda p: Bad()), "COM7")
    assert Bad.closed


class Bad:
    closed = False

    def write(self, b):
        return len(b)

    def read(self, n=1):
        return b""

    def close(self):
        Bad.closed = True


class Ports:
    """COM ports that appear and go away on a schedule of polls."""

    def __init__(self, schedule):
        self.schedule = list(schedule)
        self.polls = 0

    def __call__(self):
        names = self.schedule[min(self.polls, len(self.schedule) - 1)]
        self.polls += 1
        return [PortInfo(n, "tinySA") for n in names]


class Conn:
    def __init__(self, port, good):
        self.port, self.good, self.tried, self.closed = port, good, [], 0
        self.info = None

    def connect(self):
        self.tried.append(self.port)
        if self.port in self.good:
            return "info " + self.port
        raise (OSError if self.port.endswith("1") else LinkError)("no")

    def close(self):
        self.closed += 1


def test_reconnect_waits_for_the_port_to_go_then_tries_the_old_one_first(monkeypatch):
    monkeypatch.setattr(jobs.time, "monotonic", Clock(0.5))
    sleeps, prog = [], []
    env = jobs.Env(list_ports=Ports([["COM7"], ["COM7"], [], [], ["COM1", "COM7", "COM8"]]), sleep=sleeps.append,
                   restart_timeout=60)
    s = Conn("COM7", good={"COM8"})
    assert jobs._reconnect_after_restart(s, env, lambda a, b: prog.append((a, b))) == "info COM8"
    assert s.tried == ["COM7", "COM1", "COM8"] and s.closed == 2
    assert sleeps == [1.0, 1.0, 2.0]
    assert prog == [(1.0, 60), (2.0, 60), (2.5, 60), (3.0, 60)]


def test_reconnect_gives_up_waiting_for_the_port_after_30_seconds(monkeypatch):
    monkeypatch.setattr(jobs.time, "monotonic", Clock(10))
    sleeps = []
    s = Conn("COM7", good={"COM7"})
    env = jobs.Env(list_ports=Ports([["COM7"]]), sleep=sleeps.append, restart_timeout=1000)
    assert jobs._reconnect_after_restart(s, env) == "info COM7"
    assert sleeps == [1.0]


def test_reconnect_without_waiting_for_the_port_to_go(monkeypatch):
    monkeypatch.setattr(jobs.time, "monotonic", Clock(1))
    sleeps = []
    s = Conn("COM7", good={"COM7"})
    env = jobs.Env(list_ports=Ports([["COM7"]]), sleep=sleeps.append)
    assert jobs._reconnect_after_restart(s, env, gone_first=False) == "info COM7" and sleeps == []


def test_reconnect_time_limit_and_message(monkeypatch):
    monkeypatch.setattr(jobs.time, "monotonic", Clock(1))
    prog = []
    s = Conn("COM7", good=set())
    env = jobs.Env(list_ports=Ports([[], ["COM7"]]), sleep=lambda x: None, restart_timeout=3)
    with pytest.raises(jobs.JobError) as e:
        jobs._reconnect_after_restart(s, env, lambda a, b: prog.append(a))
    assert str(e.value) == ("The tinySA did not come back after the update. Unplug it, turn it off and on, then press "
                            "Connect. If the screen stays black, follow section 5 of the How-To guide.")
    assert prog == [1.0, 2.0, 3.0, 3]
    s = Conn("COM7", good=set())
    with pytest.raises(jobs.JobError):
        jobs._reconnect_after_restart(s, env)


def test_session_connect_and_close(tmp_path):
    w = World(tmp_path)
    s = jobs.Session("COM7", env=w.env())
    info = s.connect()
    assert info is s.info and info.version == (1, 4, 300) and s.tinysa.link is s.link
    first = w.stream
    s.connect()
    assert first.closed and w.stream is not first
    s.close()
    assert s.link is None and s.tinysa is None and w.stream.closed and s.info is info or s.info is not None
    s.close()
    w.sim.keypad_open = True
    w.sim.version = "tinySA_v1.4-300"
    with pytest.raises(LinkError):
        s.connect()
    assert s.link is None and s.tinysa is None and w.stream.closed


def test_list_files_connects_when_needed(tmp_path):
    w = World(tmp_path)
    (w.card / "A.CSV").write_bytes(b"12")
    s = jobs.Session("COM7", env=w.env())
    assert jobs.list_files(s) == [dev.SdFile("A.CSV", 2)]


def test_copy_files_exact(tmp_path):
    w = World(tmp_path)
    (w.card / "A.CSV").write_bytes(b"1" * 100)
    (w.card / "B.BMP").write_bytes(b"2" * 300)
    s = jobs.Session("COM7", env=w.env())
    files = [dev.SdFile("A.CSV", 100), dev.SdFile("B.BMP", 300)]
    log, prog = [], []
    dest = tmp_path / "x" / "out"
    saved = jobs.copy_files(s, files, dest, log.append, lambda a, b: prog.append((a, b)))
    assert saved == [dest / "A.CSV", dest / "B.BMP"]
    assert (dest / "B.BMP").read_bytes() == b"2" * 300
    assert log == ["Copying A.CSV", "Copying B.BMP", f"Copied 2 file(s) to {dest}"]
    assert prog == [(100, 400), (100, 400), (400, 400), (400, 400)]
    assert jobs.copy_files(s, [], dest, log.append) == [] and log[-1] == f"Copied 0 file(s) to {dest}"
    assert jobs.copy_files(s, files, dest) == [dest / "A_1.CSV", dest / "B_1.BMP"]


def test_copy_files_zero_bytes_progress(tmp_path):
    w = World(tmp_path)
    (w.card / "E.TXT").write_bytes(b"")
    s = session(w)
    prog = []
    jobs.copy_files(s, [dev.SdFile("E.TXT", 0)], tmp_path / "o", progress=lambda a, b: prog.append((a, b)))
    assert prog == [(0, 1)]


def test_copy_files_folder_and_write_errors(tmp_path):
    w = World(tmp_path)
    (w.card / "A.CSV").write_bytes(b"1")
    s = session(w)
    (tmp_path / "file").write_text("x")
    with pytest.raises(jobs.JobError) as e:
        jobs.copy_files(s, [dev.SdFile("A.CSV", 1)], tmp_path / "file" / "sub")
    assert str(e.value).startswith(f"Can't create the folder {tmp_path / 'file' / 'sub'} (")
    assert str(e.value).endswith("). Pick another folder.")
    dest = tmp_path / "d"
    (dest / "A.CSV").mkdir(parents=True)
    real = jobs.free_name
    try:
        jobs.free_name = lambda folder, name: folder / name
        with pytest.raises(jobs.JobError) as e:
            jobs.copy_files(s, [dev.SdFile("A.CSV", 1)], dest)
    finally:
        jobs.free_name = real
    assert str(e.value).startswith(f"Can't save {dest / 'A.CSV'} (")
    assert str(e.value).endswith("). Check the folder and free space.")


def test_free_name_numbers_and_cleans(tmp_path):
    assert jobs.free_name(tmp_path, "A.CSV") == tmp_path / "A.CSV"
    (tmp_path / "A.CSV").write_text("")
    assert jobs.free_name(tmp_path, "A.CSV") == tmp_path / "A_1.CSV"
    (tmp_path / "A_1.CSV").write_text("")
    assert jobs.free_name(tmp_path, "A.CSV") == tmp_path / "A_2.CSV"
    (tmp_path / "NOEXT").write_text("")
    assert jobs.free_name(tmp_path, "NOEXT") == tmp_path / "NOEXT_1"
    assert jobs.free_name(tmp_path, " .x. ") == tmp_path / "x"
    assert jobs.free_name(tmp_path, 'a<b>c:d"e|f?g*h\x01i\x1fj.t') == tmp_path / "a_b_c_d_e_f_g_h_i_j.t"
    assert jobs.free_name(tmp_path, "dir\\sub/B.BMP") == tmp_path / "B.BMP"
    assert jobs.free_name(tmp_path, "C:\\x\\") == tmp_path / "file"
    assert jobs.free_name(tmp_path, "") == tmp_path / "file"
    assert jobs.free_name(tmp_path, "a b") == tmp_path / "a b"
    assert jobs.free_name(tmp_path, "~!@#$%^&()_+=-[]{};',é") == tmp_path / "~!@#$%^&()_+=-[]{};',é"


def test_update_downloads_the_release_it_looked_up(tmp_path):
    w = World(tmp_path)
    s = session(w)
    got = []
    real = s.env.download
    s.env.download = lambda rel: (got.append(rel), real(rel))[1]
    run(w, s)
    assert got == [w.rel]


def test_update_waits_for_usb_disk_mode_to_end_and_reports_restart_progress(tmp_path):
    w = World(tmp_path)
    s = session(w)
    sleeps = []
    s.env.sleep = sleeps.append
    real_off = w.sim.c_usbdisk
    lag = {"n": 0}

    def usbdisk(a):
        if a == ["off"]:
            lag["n"] = 2                     # still on for two more polls
            return real_off(a)
        if not a and lag["n"]:
            lag["n"] -= 1
            return b"on\r\nch> "
        return real_off(a)
    w.sim.c_usbdisk = usbdisk
    _, log, _, prog = run(w, s)
    assert log == FULL_LOG and sleeps[:2] == [0.5, 0.5]
    assert len(prog) > 1 and all(b == 5 for _, b in prog[1:])


def test_free_name_keeps_x_letters():
    assert jobs.free_name(Path("/none"), "XAX") == Path("/none") / "XAX"
