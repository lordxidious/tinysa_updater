"""End-to-end runs of both jobs against the simulated tinySA, its SD card and a restart."""

from pathlib import Path

import pytest
from sim_tinysa import SimSerial, SimTinySA, make_firmware

from tinysa_updater import firmware, jobs
from tinysa_updater.ports import PortInfo


class World:
    """One simulated tinySA on a COM port, with a card folder and a restart after flashing."""

    def __init__(self, tmp: Path, *, new_port_after_restart=None, down_polls=3, **sim_kw):
        self.card = tmp / "card"
        self.card.mkdir()
        self.sim = SimTinySA(self.card, **sim_kw)
        self.port = "COM7"
        self.new_port = new_port_after_restart
        self.down_polls = None          # counts polls while restarting
        self.down_len = down_polls
        self.stream = None
        self.fw = make_firmware("tinySA4_v1.4-345-gf38c7d7")
        self.rel = firmware.Release("tinySA4_v1.4-345-gf38c7d7.bin", (1, 4, 345),
                                    "http://x/tinySA4_v1.4-345-gf38c7d7.bin")
        self.downloads = 0
        self.unplugged = False
        self.cycle_polls = None         # polls until the person has turned the tinySA off and on (update mode)

    def cycle(self):
        """Update mode: counts down while the person turns the tinySA off and on."""
        if self.sim.in_dfu and self.cycle_polls is not None:
            self.cycle_polls -= 1
            if self.cycle_polls <= 0:
                self.sim.in_dfu, self.cycle_polls = False, None

    def list_ports(self):
        if self.unplugged:
            return []
        if self.sim.in_dfu:                 # update mode: no serial port until turned off and on, or :leave
            self.cycle()
            return []
        if self.sim.restarted_with and self.down_polls is None:
            self.down_polls = 0
        if self.down_polls is not None and self.down_polls < self.down_len:
            self.down_polls += 1
            return []
        if self.sim.restarted_with and self.down_polls is not None:
            # restart finished: new firmware running
            self.sim.version = self.sim.restarted_with
            self.sim.restarted_with = None
            self.sim.disk_mode = False
            if self.new_port:
                self.port = self.new_port
        return [PortInfo(self.port, "tinySA")]

    def open_stream(self, port):
        if port != self.port:
            raise OSError(f"{port} not found")
        self.stream = SimSerial(self.sim)
        return self.stream

    def download(self, rel):
        self.downloads += 1
        firmware.check_image(self.fw)
        return self.fw

    def wait_for_drive(self, before, timeout):
        if self.sim.disk_mode and self.sim.card is not None:
            return str(self.card) + "/"
        raise TimeoutError

    def env(self, restart_timeout=5):
        return jobs.Env(list_ports=self.list_ports, open_stream=self.open_stream,
                        latest_release=lambda: self.rel, download=self.download,
                        removable_letters=set, wait_for_drive=self.wait_for_drive,
                        sleep=lambda s: None, restart_timeout=restart_timeout)


def session(w):
    s = jobs.Session(w.port, env=w.env())
    s.connect()
    return s


def test_update_full_run(tmp_path):
    w = World(tmp_path)
    s = session(w)
    log = []
    result = jobs.update_firmware(s, log=log.append)
    assert result.startswith("tinySA4_v1.4-345")
    # exact order of tinySA commands, as the firmware needs them
    cmds = [c for c in w.sim.log if c]
    i_on, i_off = cmds.index("usbdisk on"), cmds.index("usbdisk off")
    i_chk, i_fl = cmds.index("fwupdate TSAFW.BIN"), cmds.index("fwupdate TSAFW.BIN flash")
    assert i_on < i_off < i_chk < i_fl
    assert not (w.card / "TSAFW.BIN").exists()          # cleaned up after the restart
    assert log[-1] == "Done: the tinySA runs v1.4-345"


def test_update_new_com_port_after_restart(tmp_path):
    w = World(tmp_path, new_port_after_restart="COM9")
    s = session(w)
    jobs.update_firmware(s)
    assert s.port == "COM9"
    assert s.info.version == (1, 4, 345)


def test_update_already_current_does_nothing(tmp_path):
    w = World(tmp_path, version="tinySA4_v1.4-345-gf38c7d7")
    s = session(w)
    jobs.update_firmware(s)
    assert w.downloads == 0
    assert "usbdisk on" not in w.sim.log


def test_update_old_firmware_needs_manual(tmp_path):
    w = World(tmp_path, sd_update=False)
    s = session(w)
    with pytest.raises(jobs.NeedsManualUpdate):
        jobs.update_firmware(s)


def test_update_low_battery(tmp_path):
    w = World(tmp_path, battery_mv=3400)
    s = session(w)
    with pytest.raises(jobs.JobError, match="Charge"):
        jobs.update_firmware(s)
    assert "usbdisk on" not in w.sim.log


def test_update_no_card_leaves_disk_mode(tmp_path):
    w = World(tmp_path)
    w.sim.card = None
    s = session(w)
    with pytest.raises(jobs.JobError, match="did not show up"):
        jobs.update_firmware(s)
    assert w.sim.disk_mode is False                      # usbdisk off was sent


def test_update_tinysa_refuses_bad_file(tmp_path):
    w = World(tmp_path)
    s = session(w)
    # break the file between copy and check, as a failing card would
    import tinysa_updater.device as dev
    real_fw_check = dev.TinySA.fw_check

    def fw_check(self, name=dev.SD_FW_NAME):
        (w.card / name).write_bytes(b"\0" * 100)
        return real_fw_check(self, name)

    dev.TinySA.fw_check = fw_check
    try:
        with pytest.raises(jobs.JobError, match="refused the file"):
            jobs.update_firmware(s)
    finally:
        dev.TinySA.fw_check = real_fw_check
    assert "fwupdate TSAFW.BIN flash" not in w.sim.log


def test_update_tinysa_never_returns(tmp_path):
    w = World(tmp_path, down_polls=float("inf"))
    s = jobs.Session(w.port, env=w.env(restart_timeout=0.5))
    s.connect()
    with pytest.raises(jobs.JobError, match="did not come back"):
        jobs.update_firmware(s)


def test_copy_files_keeps_older_copies(tmp_path):
    w = World(tmp_path)
    (w.card / "SA_000001_000002.csv").write_bytes(b"freq,level\r\n100,-80\r\n")
    (w.card / "TRACE 2.csv").write_bytes(b"x" * 3000)
    s = session(w)
    files = jobs.list_files(s)
    dest = tmp_path / "out dir (1) #&"                     # Windows-legal special characters
    seen = []
    saved = jobs.copy_files(s, files, dest, progress=lambda a, b: seen.append((a, b)))
    assert sorted(p.name for p in saved) == ["SA_000001_000002.csv", "TRACE 2.csv"]
    again = jobs.copy_files(s, files, dest)
    assert sorted(p.name for p in again) == ["SA_000001_000002_1.csv", "TRACE 2_1.csv"]
    assert (dest / "TRACE 2.csv").read_bytes() == b"x" * 3000
    assert seen[-1][0] == seen[-1][1]


def test_reconnect_after_update_mode_does_not_wait_for_the_port_to_go(tmp_path):
    import time as _t
    w = World(tmp_path)
    s = jobs.Session(w.port, env=w.env(restart_timeout=60))
    w.env_sleep = []
    env = s.env
    env.sleep = lambda secs: _t.sleep(0.01)
    start = _t.monotonic()
    info = jobs._reconnect_after_restart(s, env, None, gone_first=False)
    assert info.version == (1, 4, 300) and _t.monotonic() - start < 2
