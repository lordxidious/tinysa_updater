from pathlib import Path

import pytest
from sim_tinysa import SimSerial, SimTinySA, make_firmware

from tinysa_updater import device as dev
from tinysa_updater import drives, firmware
from tinysa_updater.link import Link, LinkError

LISTING = '''<a href="old/">old/</a> <a href="tinySA4_v1.4-333-gaaaaaaa.bin">x</a>
<a href="tinySA4_v1.4-345-gf38c7d7.bin">x</a> <a href="tinySA4_v1.4-345-gf38c7d7.dfu">x</a>
<a href="tinySA4_v1.4-99-gbbbbbbb.bin">x</a>'''


def link_for(sim):
    lk = Link(SimSerial(sim), timeout=2)
    lk.sync()
    return lk


def test_listing_picks_newest_bin():
    r = firmware.parse_listing(LISTING)
    assert r.filename == "tinySA4_v1.4-345-gf38c7d7.bin"
    assert r.version == (1, 4, 345)
    assert r.url.endswith("/tinySA4/DFU/tinySA4_v1.4-345-gf38c7d7.bin")


def test_listing_without_bin_fails():
    with pytest.raises(firmware.FirmwareError):
        firmware.parse_listing("<html>nothing</html>")


def test_check_image_good_and_bad():
    good = make_firmware()
    assert firmware.check_image(good) == "tinySA4_v1.4-345-gf38c7d7"
    with pytest.raises(firmware.FirmwareError):
        firmware.check_image(good[:-100])                 # incomplete
    with pytest.raises(firmware.FirmwareError):
        firmware.check_image(make_firmware(model=3))      # other model
    with pytest.raises(firmware.FirmwareError):
        firmware.check_image(b"\0" * 5000)                # no header


REAL_BIN = Path("/home/claude/dl/tinySA4_v1.4-345-gf38c7d7.bin")


@pytest.mark.skipif(not REAL_BIN.exists(), reason="real firmware file not downloaded here")
def test_check_image_real_release():
    assert firmware.check_image(REAL_BIN.read_bytes()) == "tinySA4_v1.4-345-gf38c7d7"


def test_version_parse_and_compare():
    assert dev.parse_version("tinySA4_v1.4-345-gf38c7d7") == (1, 4, 345)
    assert dev.parse_version("tinySA4_v1.4-99-g1") < dev.parse_version("tinySA4_v1.4-345-g2")
    assert dev.version_label((1, 4, 345)) == "v1.4-345"


def test_info_reads_model_battery_and_sd_update(tmp_path):
    info = dev.TinySA(link_for(SimTinySA(tmp_path, hw="ZS407", battery_mv=4012))).info()
    assert info.model == "Ultra+ ZS407"
    assert info.battery_mv == 4012
    assert info.sd_update is True
    old = dev.TinySA(link_for(SimTinySA(tmp_path, sd_update=False))).info()
    assert old.sd_update is False


def test_basic_model_is_refused(tmp_path):
    sim = SimTinySA(tmp_path, version="tinySA_v1.4-100-gabc")
    with pytest.raises(LinkError):
        dev.TinySA(link_for(sim)).info()


def test_sd_list_names_with_spaces_and_read(tmp_path):
    (tmp_path / "MY TRACE 1.csv").write_bytes(b"f,l\r\n1,2\r\n")
    (tmp_path / "SA_000001_000002.bmp").write_bytes(bytes(range(256)) * 10)
    t = dev.TinySA(link_for(SimTinySA(tmp_path)))
    files = {f.name: f for f in t.sd_list()}
    assert files["MY TRACE 1.csv"].size == 10
    assert t.sd_read(files["MY TRACE 1.csv"]) == b"f,l\r\n1,2\r\n"
    assert t.sd_read(files["SA_000001_000002.bmp"]) == bytes(range(256)) * 10


def test_sd_read_error_text_is_reported(tmp_path):
    t = dev.TinySA(link_for(SimTinySA(tmp_path)))
    with pytest.raises(LinkError, match="no file"):
        t.sd_read(dev.SdFile("GONE.CSV", 12))


def test_no_card(tmp_path):
    t = dev.TinySA(link_for(SimTinySA(None)))
    with pytest.raises(LinkError, match="No SD card"):
        t.sd_list()


def test_keypad_open_is_explained(tmp_path):
    t = dev.TinySA(link_for(SimTinySA(tmp_path, keypad_open=True)))
    with pytest.raises(LinkError, match="keypad"):
        t.sd_list()


def test_command_too_long_is_refused(tmp_path):
    lk = link_for(SimTinySA(tmp_path))
    with pytest.raises(LinkError, match="too long"):
        lk.command("sd_read " + "x" * 60)


def test_wait_for_drive_prefers_tinysa_disk(tmp_path):
    (tmp_path / "E").mkdir()
    root = drives.wait_for_drive(set(), timeout=1, finder=lambda: {"E"}, lister=lambda: {"E", "F"},
                                 sleep=lambda s: None, root_of=lambda ltr: str(tmp_path / ltr))
    assert root.endswith("E")


def test_wait_for_drive_fallback_new_letter(tmp_path):
    (tmp_path / "G").mkdir()
    root = drives.wait_for_drive({"D"}, timeout=1, finder=set, lister=lambda: {"D", "G"},
                                 sleep=lambda s: None, root_of=lambda ltr: str(tmp_path / ltr))
    assert root.endswith("G")


def test_wait_for_drive_times_out():
    with pytest.raises(TimeoutError):
        drives.wait_for_drive(set(), timeout=0, finder=set, lister=set, sleep=lambda s: None)


def test_sd_update_needs_v1_4_252(tmp_path):
    early = dev.TinySA(link_for(SimTinySA(tmp_path, version="tinySA4_v1.4-251-gabc"))).info()
    assert early.sd_update is False
    ok = dev.TinySA(link_for(SimTinySA(tmp_path, version="tinySA4_v1.4-252-gabc"))).info()
    assert ok.sd_update is True


def test_dfu_helpers(tmp_path):
    from tinysa_updater import dfu
    assert dfu.found_in_list('Found DFU: [0483:df11] ver=2200, devnum=5')
    assert not dfu.found_in_list("dfu-util 0.9")
    assert dfu.flash_ok(0, "")
    assert dfu.flash_ok(74, "File downloaded successfully\nError during download get_status")
    assert not dfu.flash_ok(74, "dfu-util: Cannot open DFU device 0483:df11")
    assert dfu.PROGRESS_RE.findall("Download\t[=====                    ]  21%    40960 bytes") == ["21"]


def test_dfu_tools_must_match_their_hash(tmp_path, monkeypatch):
    from tinysa_updater import dfu
    monkeypatch.setattr(dfu, "TOOLS", {"tool.exe": ("http://x/tool.exe", dfu.sha256(b"good"))})
    with pytest.raises(dfu.DfuError, match="not the expected file"):
        dfu.ensure_tools(tmp_path, lambda url, timeout=0: b"tampered")
    assert not (tmp_path / "tool.exe").exists()
    got = dfu.ensure_tools(tmp_path, lambda url, timeout=0: b"good")
    assert got["tool.exe"].read_bytes() == b"good"
    assert "exit_on_success = true" in (tmp_path / "zadig.ini").read_text()


def test_packed_tools_match_their_hashes_and_need_no_download(tmp_path):
    from tinysa_updater import dfu
    packed = dfu.bundled_dir()
    for name, (_url, want) in dfu.TOOLS.items():
        assert dfu.sha256((packed / name).read_bytes()) == want
    for lic in ("NOTICE.txt", "dfu-util GPL-2.0.txt", "libusb LGPL-2.1.txt", "Zadig GPL-3.0.txt"):
        assert (packed / "licenses" / lic).is_file()

    def no_internet(url, timeout=0):
        raise OSError("offline")

    got = dfu.ensure_tools(tmp_path, no_internet)
    assert all(p.is_file() for p in got.values())


def test_damaged_packed_copy_is_downloaded_instead(tmp_path, monkeypatch):
    from tinysa_updater import dfu
    monkeypatch.setattr(dfu, "TOOLS", {"tool.exe": ("http://x/tool.exe", dfu.sha256(b"good"))})
    packed = tmp_path / "packed"
    packed.mkdir()
    (packed / "tool.exe").write_bytes(b"damaged")
    got = dfu.ensure_tools(tmp_path / "cache", lambda url, timeout=0: b"good", packed=packed)
    assert got["tool.exe"].read_bytes() == b"good"


def test_sd_delete_reports_result(tmp_path):
    (tmp_path / "FIELD SITE 3.csv").write_bytes(b"x")
    t = dev.TinySA(link_for(SimTinySA(tmp_path)))
    assert t.sd_delete("FIELD SITE 3.csv") is True
    assert not (tmp_path / "FIELD SITE 3.csv").exists()
    assert t.sd_delete("GONE.CSV") is False


def test_battery_bar_and_plurals():
    from tinysa_updater.ui.controller import battery_fraction, plural
    assert battery_fraction(None) == 0.0
    assert battery_fraction(4200) == 1.0 and battery_fraction(4500) == 1.0
    assert battery_fraction(3300) == 0.0 and battery_fraction(3000) == 0.0
    assert battery_fraction(3750) == 0.5
    assert plural(1, "file") == "1 file" and plural(6, "file") == "6 files"


# ---- first-use setup: clock, touch calibration, presets, licenses -------------------------

def test_set_clock_writes_bcd_and_reads_back():
    from datetime import datetime
    sim = SimTinySA(None)
    t = dev.TinySA(link_for(sim))
    back = t.set_clock(datetime(2026, 12, 5, 9, 7, 42))
    assert "time b 0x261205 0x090742" in sim.log
    assert sim.clock == (26, 12, 5, 9, 7, 42)
    assert back == "2026/12/05 09:07:42"
    assert len("time b 0x261205 0x090742") <= 47


def test_touch_calibration_saves_config():
    sim = SimTinySA(None)
    t = dev.TinySA(link_for(sim))
    t.touch_calibrate(timeout=2)
    assert sim.touch_done and sim.config_saved == 1


def test_touch_calibration_not_tapped_saves_nothing():
    sim = SimTinySA(None, )
    sim.touch_taps = False
    t = dev.TinySA(link_for(sim))
    with pytest.raises(LinkError):
        t.touch_calibrate(timeout=0.5)
    assert sim.config_saved == 0


def test_ultra_on_lifts_the_top_and_saves():
    sim = SimTinySA(None)
    sim.max_hz = 900_000_000                           # Ultra mode off
    t = dev.TinySA(link_for(sim))
    t.ultra_on()
    assert "ultra on" in sim.log and sim.config_saved == 1
    t.link.command("sweep 100000 6000000000")
    assert t.sweep() == (100_000, 6_000_000_000)


def test_ultra_on_without_the_command_saves_nothing():
    sim = SimTinySA(None)
    sim.has_ultra = False
    t = dev.TinySA(link_for(sim))
    with pytest.raises(LinkError, match="cannot turn on Ultra mode"):
        t.ultra_on()
    assert sim.config_saved == 0


def test_preset_rows_are_checked():
    from tinysa_updater import presets as pre
    rows = pre.clean(pre.DEFAULT_ROWS)
    got = pre.check_all(rows)
    assert [p.slot for p in got] == [0, 1, 2, 3, 4]
    assert got[0].start_hz == 100_000 and got[0].stop_hz == 800_000_000
    assert got[4].start_hz == 2_400_000_000 and got[4].lna is True
    assert pre.parse_freq("2.4 GHz") == 2_400_000_000 and pre.parse_freq("88") == 88_000_000
    assert pre.fmt_freq(900_000_000) == "900 MHz" and pre.fmt_freq(100_000) == "100 kHz"
    bad = [dict(r) for r in rows]
    bad[2]["stop"] = "100 MHz"                          # below its start, 136 MHz
    with pytest.raises(pre.PresetError, match="PRESET 2: STOP MUST BE ABOVE START"):
        pre.check_all(bad)
    for k, v, msg in [("start", "abc", "START IS NOT A FREQUENCY"), ("rbw", "900", "RBW IS AUTO"),
                      ("rbw", "0.1", "RBW IS AUTO"), ("atten", "32", "ATTEN IS AUTO"), ("atten", "1.5", "ATTEN IS AUTO")]:
        bad = [dict(r) for r in rows]
        bad[0][k] = v
        with pytest.raises(pre.PresetError, match=msg):
            pre.check_all(bad)
    ok = [dict(r) for r in rows]
    ok[1].update(rbw="3 kHz", atten="10 dB")
    p = pre.check_all(ok)[1]
    assert p.rbw_khz == 3.0 and p.atten_db == 10
    assert p.commands() == ["recall defaults", "sweep 30000000 88000000", "rbw 3", "attenuate 10", "lna off"]
    assert all(len(c) <= 47 for q in pre.check_all(ok) for c in q.commands() + [f"save {q.slot}"])


def test_presets_file_round_trip(tmp_path):
    from tinysa_updater import presets as pre
    rows = pre.clean(pre.DEFAULT_ROWS)
    rows[3]["start"] = "420 MHz"
    f = tmp_path / "x presets.json"
    pre.save(f, rows)
    assert pre.load(f) == rows
    (tmp_path / "bad.json").write_text("{}")
    with pytest.raises(pre.PresetError):
        pre.load(tmp_path / "bad.json")


def test_write_preset_reports_what_the_tinysa_kept():
    from tinysa_updater import presets as pre
    sim = SimTinySA(None)
    sim.max_hz = 900_000_000                           # Ultra mode off
    t = dev.TinySA(link_for(sim))
    rows = pre.clean(pre.DEFAULT_ROWS)
    want = pre.check_all(rows)
    assert t.write_preset(want[1]) == (30_000_000, 88_000_000)
    assert sim.saved[1] == {"start": 30_000_000, "stop": 88_000_000, "rbw": "auto", "atten": "auto", "lna": "off"}
    assert t.write_preset(want[4]) == (900_000_000, 900_000_000)
    assert sim.saved[4]["lna"] == "on"


def test_licenses_list_every_part_with_its_text():
    from tinysa_updater import APP_VERSION, licenses
    v = licenses.view("win32")
    names = [p["name"] for p in v["parts"]]
    assert names[0] == "tinySA Updater" and v["parts"][0]["version"] == APP_VERSION
    for want in ("Python", "pywebview", "pyserial", "dfu-util", "Zadig", "libusb (in dfu-util)", "WebView2 SDK",
                 "PyInstaller bootloader"):
        assert want in names
    assert all(p["text"] for p in v["parts"]), [p["name"] for p in v["parts"] if not p["text"]]
    assert v["project"] == "https://github.com/lordxidious/tinysa_updater"
    assert "WebView2 SDK" not in [p["name"] for p in licenses.view("linux")["parts"]]
    for p in licenses.parts("win32"):                    # every text file named in parts.json is in the folder
        assert (licenses.folder() / p["text"]).is_file(), p["text"]


def test_a_failed_windows_device_check_is_an_empty_list(monkeypatch):
    from tinysa_updater import dfu

    def fail(*a, **k):
        raise OSError("powershell not found")
    monkeypatch.setattr(dfu.sys, "platform", "win32")
    monkeypatch.setattr(dfu.subprocess, "run", fail)
    r = dfu.Runner(Path("dfu-util-static.exe"))
    assert r.pnp_states() == []
    assert r.driverless_present() is False and r.other_driver_present() is False


# ---- 1.0.12: backup files, the checklist boxes and the clock popup ------------------------------

def test_backup_version_from_inside_then_from_the_name(tmp_path):
    from tinysa_updater import dfu
    inside = tmp_path / "anything.bin"
    inside.write_bytes(b"\xff" * 300 + b"tinySA4_v1.4-345-gf38c7d7\0" + b"\xff" * 300)
    assert dfu.backup_version(inside) == "V1.4-345"
    rx = tmp_path / "x.bin"
    rx.write_bytes(b"\0" * 64 + b"tinySA4_RX-1.0.1\0")
    assert dfu.backup_version(rx) == "RX-1.0.1"
    named = tmp_path / "tinySA backup v1.4-300 2026-12-06 140509.bin"
    named.write_bytes(b"\0" * 1024)
    assert dfu.backup_version(named) == "V1.4-300"
    bare = tmp_path / "tinySA backup 2026-12-06 140509.bin"
    bare.write_bytes(b"\0" * 1024)
    assert dfu.backup_version(bare) == ""


def test_check_backup_size_and_sha256(tmp_path):
    from tinysa_updater import dfu
    p = tmp_path / "b.bin"
    p.write_bytes(b"\1" * dfu.FLASH_SIZE)
    assert ".sha256 is missing" in dfu.check_backup(p)
    p.with_name(p.name + ".sha256").write_text(dfu.sha256(p.read_bytes()) + "  b.bin\n")
    assert dfu.check_backup(p) == ""
    p.write_bytes(b"\2" * dfu.FLASH_SIZE)
    assert "damaged" in dfu.check_backup(p)
    p.write_bytes(b"\2" * 100)
    assert "not a whole" in dfu.check_backup(p)


def test_count_in_list_counts_devices_not_alt_settings():
    from tinysa_updater import dfu
    two_alts = ('Found DFU: [0483:df11] ver=2200, devnum=5, path="1-4", alt=1, name="@Option Bytes"\n'
                'Found DFU: [0483:df11] ver=2200, devnum=5, path="1-4", alt=0, name="@Internal Flash"\n')
    assert dfu.count_in_list(two_alts) == 1
    assert dfu.count_in_list(two_alts + two_alts.replace('"1-4"', '"1-5"')) == 2
    assert dfu.count_in_list("dfu-util 0.9\n") == 0


def test_same_unit_compares_the_config_area():
    from tinysa_updater import dfu
    off = dfu.CONFIG_START - dfu.FLASH_START
    img = bytearray(dfu.FLASH_SIZE)
    img[off:off + dfu.CONFIG_SIZE] = b"\x42" * dfu.CONFIG_SIZE
    assert dfu.same_unit(bytes(img), b"\x42" * dfu.CONFIG_SIZE)
    assert not dfu.same_unit(bytes(img), b"\x41" * dfu.CONFIG_SIZE)
    assert not dfu.same_unit(bytes(img), b"")


def test_checklists_have_seven_steps_and_bullets():
    from tinysa_updater.ui import checklist as ck
    for kind in ("install", "onetime", "backup", "restore"):
        assert len(ck.new(kind, "T")["steps"]) == 7
    c = ck.new("onetime", "T")
    mode = c["steps"][ck.find(c, "UPDATE MODE")]
    assert mode["hints"] == [["off", "TURN TINYSA OFF"], ["", "HOLD JOG WHEEL IN"], ["on", "TURN ON"]]
    driver = c["steps"][ck.find(c, "USB DRIVER (ONE TIME)")]
    assert [h[1] for h in driver["hints"]] == ["YES IN THE WINDOWS PROMPT", "PICK STM32 BOOTLOADER", "WINUSB IN THE DRIVER BOX",
                                               "PRESS INSTALL DRIVER", "ZADIG CLOSES BY ITSELF"]
    assert c["ask"] == ""
    ck.set_step(c, 5, "now", pct="45%", plug="on")
    ck.fail_running(c)
    assert c["failed"] and c["steps"][5]["state"] == "fail" and c["steps"][5]["retry"]
    assert c["steps"][6]["state"] == "todo"


def test_clock_parts_for_the_popup():
    from tinysa_updater.ui import checklist as ck
    assert ck.clock_parts("2026/12/06 23:41:07") == ("23:41:07", "SUN 2026-12-06")
    assert ck.clock_parts("2026/12/05 09:07:42") == ("09:07:42", "SAT 2026-12-05")
    assert ck.clock_parts("garbled") == ("garbled", "")


def test_zadig_starts_only_on_windows(tmp_path):
    import sys

    import pytest

    from tinysa_updater import dfu
    if sys.platform == "win32":
        pytest.skip("starts the real Zadig on Windows")
    with pytest.raises(dfu.DfuError):
        dfu.Runner(tmp_path / "dfu-util-static.exe").start_zadig(tmp_path / "zadig-2.9.exe")
    assert issubclass(dfu.ZadigRefused, dfu.DfuError)


def test_zadig_process_structure_matches_windows():
    """SHELLEXECUTEINFOW as the Windows SDK lays it out: 112 bytes on 64-bit Windows."""
    import ctypes

    from tinysa_updater import winproc
    names = [f[0] for f in winproc.SHELLEXECUTEINFOW._fields_]
    assert names == ["cbSize", "fMask", "hwnd", "lpVerb", "lpFile", "lpParameters", "lpDirectory", "nShow", "hInstApp",
                     "lpIDList", "lpClass", "hkeyClass", "dwHotKey", "hIconOrMonitor", "hProcess"]
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(winproc.SHELLEXECUTEINFOW) == 112
    assert winproc.Process(None).running() is None


def _builder():
    """tools/builder.py, loaded the way build.bat runs it."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("builder", Path(__file__).resolve().parents[1] / "tools" / "builder.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return b


def test_install_app_puts_the_onedir_build_in_place_of_the_old_app(tmp_path, monkeypatch):
    b = _builder()
    inst = tmp_path / "Programs" / "tinySA Updater"
    (inst / "_internal").mkdir(parents=True)
    (inst / "_internal" / "old.pyd").write_bytes(b"old")
    (inst / "tinySA Updater 1.0.0.exe").write_bytes(b"the old one-file app")
    new = tmp_path / "dist" / "tinySA Updater 9.9.9"
    (new / "_internal").mkdir(parents=True)
    (new / "_internal" / "base_library.zip").write_bytes(b"new")
    (new / "tinySA Updater 9.9.9.exe").write_bytes(b"exe")
    seen = {}

    def shortcut(cmd, env=None, **kw):
        seen["target"] = env["TSA_TARGET"]
        return 0

    monkeypatch.setattr(b, "INSTALL_DIR", str(inst))
    monkeypatch.setattr(b.subprocess, "call", shortcut)
    log = tmp_path / "log.txt"
    assert b.install_app(str(new), str(log), b.Paint(False)) == ""
    assert {p.name for p in inst.iterdir()} == {"tinySA Updater 9.9.9.exe", "_internal", "licenses"}
    assert [p.name for p in (inst / "_internal").iterdir()] == ["base_library.zip"]
    assert (inst / "licenses" / "NOTICE.txt").is_file()                # the licenses stay next to the exe
    assert seen["target"] == str(inst / "tinySA Updater 9.9.9.exe")            # the Desktop shortcut opens the new exe

    (inst / "tinySA Updater 1.0.0.exe").write_bytes(b"still open")

    def in_use(p):
        raise PermissionError(p)

    monkeypatch.setattr(b.os, "remove", in_use)
    open_msg = "FAILED · TINYSA UPDATER IS OPEN · CLOSE IT AND RUN SETUP AGAIN"
    assert b.install_app(str(new), str(log), b.Paint(False)) == open_msg
