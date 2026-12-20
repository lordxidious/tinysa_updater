"""Exact checks of update mode: the tool commands, the Windows driver checks, the tool cache and the backups."""

import io
import subprocess
from pathlib import Path

import pytest

from tinysa_updater import dfu, winproc


class Ran:
    def __init__(self, stdout="", stderr=""):
        self.stdout, self.stderr = stdout, stderr


def test_folders(monkeypatch, tmp_path):
    monkeypatch.delattr(dfu.sys, "_MEIPASS", raising=False)
    assert dfu.bundled_dir() == Path(dfu.__file__).resolve().parent / "bundled"
    monkeypatch.setattr(dfu.sys, "_MEIPASS", str(tmp_path), raising=False)
    assert dfu.bundled_dir() == tmp_path / "tinysa_updater" / "bundled"
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "L"))
    assert dfu.cache_dir() == tmp_path / "L" / "tinySA Updater" / "cache"
    monkeypatch.delenv("LOCALAPPDATA")
    monkeypatch.setenv("HOME", str(tmp_path / "H"))
    assert dfu.cache_dir() == tmp_path / "H" / "tinySA Updater" / "cache"


def test_zadig_ini_exact(tmp_path):
    dfu.write_zadig_ini(tmp_path)
    assert (tmp_path / "zadig.ini").read_bytes() == dfu.ZADIG_INI.encode("ascii")
    dfu.write_zadig_ini(tmp_path, list_all=True)
    assert (tmp_path / "zadig.ini").read_text() == dfu.ZADIG_INI.replace("list_all = false", "list_all = true")
    assert "list_all = false" in dfu.ZADIG_INI


def test_ensure_tools_exact(tmp_path, monkeypatch):
    monkeypatch.setattr(dfu, "TOOLS", {"a.exe": ("http://x/a.exe", dfu.sha256(b"A")),
                                       "b.exe": ("http://x/b.exe", dfu.sha256(b"B"))})
    packed = tmp_path / "packed"
    packed.mkdir()
    (packed / "a.exe").write_bytes(b"A")
    asked = []

    def getter(url, timeout):
        asked.append((url, timeout))
        return b"B"
    cache = tmp_path / "x" / "cache"
    got = dfu.ensure_tools(cache, getter, packed)
    assert got == {"a.exe": cache / "a.exe", "b.exe": cache / "b.exe"}
    assert asked == [("http://x/b.exe", 120)]
    assert (cache / "a.exe").read_bytes() == b"A" and (cache / "b.exe").read_bytes() == b"B"
    assert (cache / "zadig.ini").read_text() == dfu.ZADIG_INI
    asked.clear()
    (cache / "zadig.ini").write_text("old")
    assert dfu.ensure_tools(cache, getter, packed) == got and asked == []     # good copies are kept
    assert (cache / "zadig.ini").read_text() == dfu.ZADIG_INI
    (cache / "b.exe").write_bytes(b"bad")
    dfu.ensure_tools(cache, getter, packed)
    assert asked == [("http://x/b.exe", 120)] and (cache / "b.exe").read_bytes() == b"B"

    def offline(url, timeout):
        raise OSError("down")
    with pytest.raises(dfu.DfuError) as e:
        dfu.ensure_tools(tmp_path / "c2", offline, packed)
    assert str(e.value) == "Can't download b.exe (down). Check the internet connection."
    with pytest.raises(dfu.DfuError) as e:
        dfu.ensure_tools(tmp_path / "c3", lambda url, timeout: b"evil", packed)
    assert str(e.value) == "The downloaded b.exe is not the expected file. Nothing was run."
    assert not (tmp_path / "c3" / "b.exe").exists()


def test_ensure_tools_uses_the_packed_folder_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(dfu, "TOOLS", {"a.exe": ("http://x/a.exe", dfu.sha256(b"A"))})
    packed = tmp_path / "packed"
    packed.mkdir()
    (packed / "a.exe").write_bytes(b"A")
    monkeypatch.setattr(dfu, "bundled_dir", lambda: packed)
    assert dfu.ensure_tools(tmp_path / "c", lambda url, timeout: b"no")["a.exe"].read_bytes() == b"A"


def test_list_dfu_exact(monkeypatch):
    seen = []

    def run(cmd, **kw):
        seen.append((cmd, kw))
        return Ran("out ", "err")
    monkeypatch.setattr(dfu.subprocess, "run", run)
    assert dfu.Runner(Path("d.exe")).list_dfu() == "out err"
    assert seen == [(["d.exe", "-l"], {"capture_output": True, "text": True, "timeout": 20,
                                       "creationflags": dfu.NO_WINDOW})]
    for exc in (OSError("x"), subprocess.TimeoutExpired("d", 20)):
        def fail(cmd, exc=exc, **kw):
            raise exc
        monkeypatch.setattr(dfu.subprocess, "run", fail)
        assert dfu.Runner(Path("d.exe")).list_dfu() == ""


PS = ("Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | "
      "Where-Object { $_.InstanceId -like 'USB\\VID_0483&PID_DF11*' } | "
      "ForEach-Object { [string]$_.Status }")


def test_pnp_states_on_windows(monkeypatch):
    seen = []

    def run(cmd, **kw):
        seen.append((cmd, kw))
        return Ran(" OK \n\nError\r\n  \nUnknown")
    monkeypatch.setattr(dfu.sys, "platform", "win32")
    monkeypatch.setattr(dfu.subprocess, "run", run)
    r = dfu.Runner(Path("d"))
    assert r.pnp_states() == ["OK", "Error", "Unknown"]
    assert seen == [(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS],
                     {"capture_output": True, "text": True, "timeout": 30, "creationflags": dfu.NO_WINDOW})]
    for exc in (OSError("x"), subprocess.TimeoutExpired("p", 30)):
        def fail(cmd, exc=exc, **kw):
            raise exc
        monkeypatch.setattr(dfu.subprocess, "run", fail)
        assert r.pnp_states() == []


def test_pnp_states_off_windows(monkeypatch):
    monkeypatch.setattr(dfu.sys, "platform", "linux")
    monkeypatch.setattr(dfu.subprocess, "run", lambda *a, **k: Ran("OK"))
    assert dfu.Runner(Path("d")).pnp_states() == []


@pytest.mark.parametrize("states, driverless, other", [
    ([], False, False), (["Error"], True, False), (["Unknown", "Error"], True, False),
    (["OK"], False, True), (["Error", "OK"], False, True), (["OKAY"], True, False)])
def test_driver_checks(monkeypatch, states, driverless, other):
    monkeypatch.setattr(dfu.Runner, "pnp_states", lambda self: list(states))
    r = dfu.Runner(Path("d"))
    assert r.driverless_present() is driverless
    assert r.other_driver_present() is other


def test_start_zadig_on_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(dfu.sys, "platform", "win32")
    r = dfu.Runner(Path("d"))
    monkeypatch.setattr(winproc, "start", lambda z: ("started", z))
    assert r.start_zadig(tmp_path / "z.exe") == ("started", tmp_path / "z.exe")

    def refused(z):
        raise winproc.Refused("no")
    monkeypatch.setattr(winproc, "start", refused)
    with pytest.raises(dfu.ZadigRefused) as e:
        r.start_zadig(tmp_path / "z.exe")
    assert str(e.value) == "Zadig was not allowed to run."

    def broken(z):
        raise OSError("gone")
    monkeypatch.setattr(winproc, "start", broken)
    with pytest.raises(dfu.DfuError) as e:
        r.start_zadig(tmp_path / "z.exe")
    assert type(e.value) is dfu.DfuError and str(e.value) == "Zadig did not start (gone)."
    monkeypatch.setattr(dfu.sys, "platform", "linux")
    with pytest.raises(dfu.DfuError) as e:
        r.start_zadig(tmp_path / "z.exe")
    assert str(e.value) == "The driver can only be installed on Windows."


def test_flash_and_upload_pass_progress(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(dfu.Runner, "_run", lambda self, cmd, progress=None: (seen.append((cmd, progress)), (0, "x"))[1])
    r = dfu.Runner(Path("d.exe"))

    def prog(a, b):
        return None
    assert r.flash(tmp_path / "f.bin", prog) == (0, "x")
    assert r.upload(tmp_path / "u.bin", prog, start=0x0803C000, length=4096) == (0, "x")
    assert seen == [(["d.exe", "-d", "0483:df11", "-a", "0", "-s", "0x08000000:leave", "-D", str(tmp_path / "f.bin")],
                     prog),
                    (["d.exe", "-d", "0483:df11", "-a", "0", "-s", "0x0803C000:4096", "-U", str(tmp_path / "u.bin")],
                     prog)]


class Proc:
    def __init__(self, out, rc=0):
        self.stdout = io.BytesIO(out)
        self.rc = rc

    def wait(self):
        return self.rc


def test_run_reads_every_byte_and_reports_progress(monkeypatch):
    seen = []
    out = (b"start\rDownload\t[==   ]  21%   4096 bytes\rDownload\t[===  ]  35%\n"
           b"x\r" + b"y" * 300 + b"\nUpload [=] 99%\nend \xff")

    def popen(cmd, **kw):
        seen.append((cmd, kw))
        return Proc(out, rc=74)
    monkeypatch.setattr(dfu.subprocess, "Popen", popen)
    prog = []
    rc, text = dfu.Runner(Path("d"))._run(["d", "-l"], lambda a, b: prog.append((a, b)))
    assert rc == 74
    assert text == out.decode("ascii", "replace")
    assert seen == [(["d", "-l"], {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT,
                                   "creationflags": dfu.NO_WINDOW})]
    assert prog == [(21, 100), (35, 100), (35, 100), (99, 100)]
    rc, text = dfu.Runner(Path("d"))._run(["d"])
    assert (rc, text) == (74, out.decode("ascii", "replace"))


def test_run_progress_only_looks_at_the_last_200_bytes(monkeypatch):
    out = b"Download [=] 50%\n" + b"z" * 250 + b"\n"
    monkeypatch.setattr(dfu.subprocess, "Popen", lambda cmd, **kw: Proc(out))
    prog = []
    dfu.Runner(Path("d"))._run(["d"], lambda a, b: prog.append(a))
    assert prog == [50]


def test_run_that_cannot_start(monkeypatch):
    def popen(cmd, **kw):
        raise OSError("no exe")
    monkeypatch.setattr(dfu.subprocess, "Popen", popen)
    with pytest.raises(dfu.DfuError) as e:
        dfu.Runner(Path("d"))._run(["d"])
    assert str(e.value) == "Can't start dfu-util (no exe)."


def test_count_in_list_without_a_path_counts_each_line():
    a = "Found DFU: [0483:DF11] ver=2200, devnum=5"
    b = "Found DFU: [0483:df11] ver=2200, devnum=6"
    assert dfu.count_in_list(a + "\n" + b) == 2
    assert dfu.count_in_list(a + "\n" + a) == 1


def test_check_backup_messages(tmp_path, monkeypatch):
    f = tmp_path / "b.bin"
    data = bytes(range(256)) * (dfu.FLASH_SIZE // 256)
    f.write_bytes(data)
    assert dfu.check_backup(f) == "b.bin.sha256 is missing. Pick a backup this app made, with its .sha256 file next to it."
    (tmp_path / "b.bin.sha256").write_bytes(dfu.sha256(data).encode() + b" \xff name\n")
    assert dfu.check_backup(f) == ""
    (tmp_path / "b.bin.sha256").write_text("0" * 64)
    assert dfu.check_backup(f) == "b.bin does not match its SHA-256. The file is damaged."
    f.write_bytes(b"x" * 1000)
    assert dfu.check_backup(f) == "b.bin is not a whole tinySA backup (1,000 of 262,144 bytes)."
    assert dfu.check_backup(tmp_path / "none.bin").startswith("Can't read none.bin (")
    assert dfu.check_backup(tmp_path / "none.bin") == "Can't read none.bin (No such file or directory)."

    def boom(self):
        raise OSError("weird")
    monkeypatch.setattr(Path, "read_bytes", boom)
    assert dfu.check_backup(f) == "Can't read b.bin (weird)."


def test_backup_version_exact(tmp_path):
    assert dfu.backup_version(Path("x.bin"), b"..tinySA4_v1.4-345-g..") == "V1.4-345"
    assert dfu.backup_version(Path("x.bin"), b"..tinySA4_RX-1.0.28..") == "RX-1.0.28"
    assert dfu.backup_version(Path("backup rx-1.0.2 a.bin"), b"none") == "RX-1.0.2"
    assert dfu.backup_version(Path("backup a.bin"), b"none") == ""
    f = tmp_path / "v1.4-7.bin"
    f.write_bytes(b"tinySA4_v1.4-300")
    assert dfu.backup_version(f) == "V1.4-300"
    assert dfu.backup_version(tmp_path / "missing v1.4-9.bin") == "V1.4-9"


def test_same_unit_and_results(tmp_path):
    off = dfu.CONFIG_START - dfu.FLASH_START
    backup = bytes(dfu.FLASH_SIZE)
    cfg = bytes(dfu.CONFIG_SIZE)
    assert dfu.same_unit(backup, cfg)
    assert not dfu.same_unit(backup, cfg[:-1])
    other = bytearray(backup)
    other[off + dfu.CONFIG_SIZE - 1] = 1
    assert not dfu.same_unit(bytes(other), cfg)
    other = bytearray(backup)
    other[off + dfu.CONFIG_SIZE] = 1
    assert dfu.same_unit(bytes(other), cfg)
    assert dfu.flash_ok(0, "x") and not dfu.flash_ok(1, "file downloaded successfully")


def test_run_progress_window_is_exactly_200_bytes_and_survives_bad_bytes(monkeypatch):
    msg = b"Download [=] 50%"
    out = b"\n" + msg + b"z" * (201 - len(msg) - 1) + b"\n"      # the D is 201 bytes back: just outside
    monkeypatch.setattr(dfu.subprocess, "Popen", lambda cmd, **kw: Proc(out))
    prog = []
    dfu.Runner(Path("d"))._run(["d"], lambda a, b: prog.append(a))
    assert prog == []
    out = b"\xffDownload [=] 60%\xfe\n"
    monkeypatch.setattr(dfu.subprocess, "Popen", lambda cmd, **kw: Proc(out))
    dfu.Runner(Path("d"))._run(["d"], lambda a, b: prog.append(a))
    assert prog == [60]


def test_upload_ok_needs_rc_0_and_the_whole_flash(tmp_path):
    f = tmp_path / "b.bin"
    f.write_bytes(bytes(dfu.FLASH_SIZE))
    assert dfu.upload_ok(0, f) is True
    assert dfu.upload_ok(1, f) is False
    f.write_bytes(bytes(10))
    assert dfu.upload_ok(0, f) is False
    assert dfu.upload_ok(0, tmp_path / "none.bin") is False
