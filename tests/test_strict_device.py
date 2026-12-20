"""Exact checks of the tinySA commands: the lines sent, the time limits, the parsing and the messages."""

import pytest

from tinysa_updater import device as dev
from tinysa_updater.link import LinkError


class FakeLink:
    """Answers each command from a table and records how it was called."""

    def __init__(self, replies=None, no_prompt_error=None):
        self.replies = replies or {}
        self.calls = []
        self.no_prompt_error = no_prompt_error

    def command(self, line, timeout=None):
        self.calls.append(("command", line, timeout))
        return list(self.replies.get(line, []))

    def command_binary(self, line, size, progress=None, timeout=None):
        self.calls.append(("binary", line, size, progress, timeout))
        return b"data"

    def command_no_prompt(self, line, expect, timeout=None):
        self.calls.append(("no_prompt", line, expect, timeout))
        if self.no_prompt_error:
            raise self.no_prompt_error
        return [expect]


ZS407 = ["tinySA4_v1.4-300-gabc1234", "HW Version:V0.5.4 extra", "other"]
SD_OK = {"fwupdate": ["usage: fwupdate file [flash]"], "usbdisk": ["off"]}


def info(replies):
    return dev.TinySA(FakeLink(replies)).info()


def test_version_label_and_unknown():
    assert dev.version_label((1, 4, 300)) == "v1.4-300"
    assert dev.version_label(None) == "Unknown"
    assert dev.version_label(()) == "Unknown"


def test_info_reads_everything():
    i = info({"version": ZS407, "vbat": ["4123 mV"], **SD_OK})
    assert i == dev.DeviceInfo("tinySA4_v1.4-300-gabc1234", (1, 4, 300), "V0.5.4", "Ultra+ ZS407", 4123, True)


def test_info_hw_text_takes_the_first_word_after_the_first_colon():
    i = info({"version": ["tinySA4_v1.4-300", "HW Version:V0.4.6:x y"], "vbat": []})
    assert i.hw_text == "V0.4.6:x" and i.model == "Ultra"
    i = info({"version": ["tinySA4_v1.4-300", "HW Version: V0.4.6 rev:2"], "vbat": []})
    assert i.hw_text == "V0.4.6" and i.model == "Ultra+ ZS406"
    i = info({"version": ["tinySA4_v1.4-300", "HW Version:V0.4.6:"], "vbat": []})
    assert i.hw_text == "V0.4.6:"
    i = info({"version": ["tinySA4_v1.4-300", "HW Version: :X"], "vbat": []})
    assert i.hw_text == ":X"
    i = info({"version": ["tinySA4_v1.4-300", "HW Version:   "], "vbat": []})
    assert i.hw_text == "" and i.model == "Ultra"
    i = info({"version": ["tinySA4_v1.4-300", "HW Version:"], "vbat": []})
    assert i.hw_text == ""
    i = info({"version": ["tinySA4_v1.4-300"], "vbat": []})
    assert i.hw_text == ""


def test_info_battery_only_from_a_mv_reply():
    assert info({"version": ZS407, "vbat": ["4100 mV"]}).battery_mv == 4100
    assert info({"version": ZS407, "vbat": []}).battery_mv is None
    assert info({"version": ZS407, "vbat": ["4100 V"]}).battery_mv is None
    assert info({"version": ZS407, "vbat": ["x mV"]}).battery_mv is None


def test_info_refuses_the_basic_model_and_no_answer():
    for lines in (["tinySA_v1.4-300"], []):
        with pytest.raises(LinkError) as e:
            info({"version": lines})
        assert str(e.value) == "this is not a tinySA Ultra or Ultra+ (the Basic model has no SD card)"


def test_info_sd_update_needs_new_firmware_and_both_commands():
    assert info({"version": ["tinySA4_v1.4-252"], **SD_OK}).sd_update
    assert not info({"version": ["tinySA4_v1.4-251"], **SD_OK}).sd_update
    assert not info({"version": ["tinySA4_v1.4-300"], "fwupdate": ["fwupdate?"], "usbdisk": ["off"]}).sd_update
    assert not info({"version": ["tinySA4_v1.4-300"], "fwupdate": [], "usbdisk": ["usbdisk?"]}).sd_update
    assert not info({"version": ["tinySA4_x"], **SD_OK}).sd_update


def test_sd_list_parses_names_and_sizes_and_reports_no_card():
    t = dev.TinySA(FakeLink({"sd_list": ["A B.BMP 10", "noname", " 5", "C.CSV x", "D.TXT 0"]}))
    assert t.sd_list() == [dev.SdFile("A B.BMP", 10), dev.SdFile("D.TXT", 0)]
    t = dev.TinySA(FakeLink({"sd_list": ["A 1", "err: no card"]}))
    with pytest.raises(LinkError) as e:
        t.sd_list()
    assert str(e.value) == "No SD card in the tinySA, or the card can't be read."


def test_sd_read_sends_the_quoted_name_with_progress_and_30_seconds():
    lk = FakeLink()

    def prog(a, b):
        return None
    assert dev.TinySA(lk).sd_read(dev.SdFile("A B.BMP", 12), prog) == b"data"
    assert lk.calls == [("binary", 'sd_read "A B.BMP"', 12, prog, 30)]


def test_sd_delete_needs_the_ok_line():
    lk = FakeLink({'sd_delete "A.BMP"': ["delete: A.BMP OK"]})
    assert dev.TinySA(lk).sd_delete("A.BMP")
    assert not dev.TinySA(FakeLink({'sd_delete "A.BMP"': ["delete: A.BMP fail"]})).sd_delete("A.BMP")


def test_clock_finds_the_time_or_nothing():
    t = dev.TinySA(FakeLink({"time ?": ["x", "now 2026/12/20 10:11:12 ok"]}))
    assert t.clock() == "2026/12/20 10:11:12"
    assert dev.TinySA(FakeLink({"time ?": ["no clock"]})).clock() == ""


def test_reset_dfu_waits_five_seconds_for_its_line():
    lk = FakeLink()
    dev.TinySA(lk).reset_dfu()
    assert lk.calls == [("no_prompt", "reset dfu", "Performing reset to DFU mode", 5)]


def test_usbdisk_on_off_and_state():
    lk = FakeLink({"usbdisk": [" on "]})
    t = dev.TinySA(lk)
    t.usbdisk(True)
    t.usbdisk(False)
    assert t.usbdisk_state()
    assert [c[1] for c in lk.calls] == ["usbdisk on", "usbdisk off", "usbdisk"]
    assert not dev.TinySA(FakeLink({"usbdisk": ["off"]})).usbdisk_state()
    assert not dev.TinySA(FakeLink({"usbdisk": []})).usbdisk_state()


def test_fw_check_ok_error_and_no_answer():
    lk = FakeLink({"fwupdate TSAFW.BIN": ["x", "file TSAFW.BIN 1234", "TSAFW.BIN: OK"]})
    assert dev.TinySA(lk).fw_check() == "file TSAFW.BIN 1234"
    assert lk.calls == [("command", "fwupdate TSAFW.BIN", 60)]
    assert dev.TinySA(FakeLink({"fwupdate F.BIN": ["F.BIN: OK"]})).fw_check("F.BIN") == ""
    with pytest.raises(dev.FwCheckError) as e:
        dev.TinySA(FakeLink({"fwupdate TSAFW.BIN": ["a", "error:  wrong model ", "b: OK"]})).fw_check()
    assert str(e.value) == "wrong model"
    with pytest.raises(dev.FwCheckError) as e:
        dev.TinySA(FakeLink({"fwupdate TSAFW.BIN": ["a", "b"]})).fw_check()
    assert str(e.value) == "a / b"
    with pytest.raises(dev.FwCheckError) as e:
        dev.TinySA(FakeLink()).fw_check()
    assert str(e.value) == "no answer to the firmware check"


def test_fw_flash_sends_flash_and_turns_errors_into_the_tinysa_reason():
    lk = FakeLink()
    dev.TinySA(lk).fw_flash("F.BIN")
    assert lk.calls == [("no_prompt", "fwupdate F.BIN flash", "updating, the tinySA restarts when done", 60)]
    lk = FakeLink(no_prompt_error=LinkError("x / error:  bad crc error: again "))
    with pytest.raises(dev.FwCheckError) as e:
        dev.TinySA(lk).fw_flash()
    assert str(e.value) == "bad crc error: again"
    lk = FakeLink(no_prompt_error=LinkError("no reply from the tinySA"))
    with pytest.raises(LinkError) as e:
        dev.TinySA(lk).fw_flash()
    assert type(e.value) is LinkError and str(e.value) == "no reply from the tinySA"


def calls(lk):
    return [(c[1], c[2]) for c in lk.calls]


def test_reset_defaults_saves_slot_0_or_all_five():
    lk = FakeLink()
    dev.TinySA(lk).reset_defaults()
    assert calls(lk) == [("recall defaults", 30), ("save 0", 30)]
    lk = FakeLink()
    dev.TinySA(lk).reset_defaults(presets=True)
    assert calls(lk) == [("recall defaults", 30)] + [(f"save {n}", 30) for n in range(5)]


def test_touch_calibrate_waits_then_saves():
    lk = FakeLink({"touchcal": ["x", "touch done"], "saveconfig": ["Config saved."]})
    dev.TinySA(lk).touch_calibrate()
    assert calls(lk) == [("touchcal", 180), ("saveconfig", 30)] and dev.TOUCH_WAIT == 180
    lk = FakeLink({"touchcal": ["done"], "saveconfig": ["Config saved."]})
    dev.TinySA(lk).touch_calibrate(timeout=7)
    assert calls(lk)[0] == ("touchcal", 7)
    with pytest.raises(LinkError) as e:
        dev.TinySA(FakeLink({"touchcal": ["Done"]})).touch_calibrate()
    assert str(e.value) == "The touch calibration did not finish. Press CALIBRATE TOUCH to try again."
    with pytest.raises(LinkError) as e:
        dev.TinySA(FakeLink({"touchcal": ["done"], "saveconfig": ["Config saved"]})).touch_calibrate()
    assert str(e.value) == "The tinySA did not save the touch calibration. Press CALIBRATE TOUCH to try again."


def test_ultra_on_needs_the_command_then_saves():
    lk = FakeLink({"saveconfig": ["Config saved."], "ultra on": ["ok"]})
    dev.TinySA(lk).ultra_on()
    assert calls(lk) == [("ultra on", None), ("saveconfig", 30)]
    for reply in (["usage: ultra on|off"], [" ultra? "], ["x", "ultra?"]):
        with pytest.raises(LinkError) as e:
            dev.TinySA(FakeLink({"ultra on": reply, "saveconfig": ["Config saved."]})).ultra_on()
        assert str(e.value) == "This firmware cannot turn on Ultra mode. Update the firmware, then try again."
    dev.TinySA(FakeLink({"ultra on": ["ultra? no", "x usage"], "saveconfig": ["Config saved."]})).ultra_on()
    with pytest.raises(LinkError) as e:
        dev.TinySA(FakeLink({"saveconfig": []})).ultra_on()
    assert str(e.value) == "The tinySA did not save Ultra mode. Press ULTRA MODE to try again."


def test_sweep_reads_the_first_two_numbers():
    assert dev.TinySA(FakeLink({"sweep": ["x", "5", "a 7", "100 200 450"]})).sweep() == (100, 200)
    assert dev.TinySA(FakeLink({"sweep": ["3 x", "10 20"]})).sweep() == (10, 20)
    for reply in ([], ["1"], ["-1 5"], ["1 -5"]):
        with pytest.raises(LinkError) as e:
            dev.TinySA(FakeLink({"sweep": reply})).sweep()
        assert str(e.value) == "The tinySA did not report its sweep."


def test_write_preset_and_recall():
    from tinysa_updater.presets import Preset
    lk = FakeLink({"sweep": ["100 7000 450"]})
    t = dev.TinySA(lk)
    assert t.write_preset(Preset(3, 100, 9000, None, 5, True)) == (100, 7000)
    assert calls(lk) == [("recall defaults", 30), ("sweep 100 9000", 30), ("rbw auto", 30), ("attenuate 5", 30),
                         ("lna on", 30), ("sweep", None), ("save 3", 30)]
    lk = FakeLink()
    dev.TinySA(lk).recall(2)
    assert calls(lk) == [("recall 2", 30)]
