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
