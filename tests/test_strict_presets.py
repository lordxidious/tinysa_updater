"""Exact checks of the presets: every limit, message, command and the presets file."""

import json

import pytest

from tinysa_updater import presets as P

GOOD = {"start": "100 kHz", "stop": "800 MHz", "rbw": "AUTO", "atten": "AUTO", "lna": False}


def msg(slot, row):
    with pytest.raises(P.PresetError) as e:
        P.check(slot, row)
    return str(e.value)


def test_parse_and_format_frequencies():
    assert P.parse_freq("88") == 88_000_000
    assert P.parse_freq(" 2.4 GHz ") == 2_400_000_000
    assert P.parse_freq("100khz") == 100_000 and P.parse_freq("5 Hz") == 5 and P.parse_freq("1.5mhz") == 1_500_000
    for bad in ("", "x", "1e5", "-5", "1 THz", "9" * 13):
        with pytest.raises(ValueError):
            P.parse_freq(bad)
    assert P.fmt_freq(1_000_000) == "1 MHz" and P.fmt_freq(999_999) == "999.999 kHz"
    assert P.fmt_freq(1_000) == "1 kHz" and P.fmt_freq(999) == "999 Hz" and P.fmt_freq(2_450_000_000) == "2450 MHz"


def test_check_names_and_frequency_messages():
    assert msg(0, {**GOOD, "start": "x"}) == "THE STARTUP PRESET: START IS NOT A FREQUENCY."
    assert msg(1, {**GOOD, "start": "x"}) == "PRESET 1: START IS NOT A FREQUENCY."
    assert msg(2, {**GOOD, "stop": "x"}) == "PRESET 2: STOP IS NOT A FREQUENCY."
    assert msg(3, {"stop": "1"}) == "PRESET 3: START IS NOT A FREQUENCY."
    assert msg(3, {"start": "1"}) == "PRESET 3: STOP IS NOT A FREQUENCY."
    assert msg(4, {**GOOD, "start": "100", "stop": "100"}) == "PRESET 4: STOP MUST BE ABOVE START."
    assert msg(4, {**GOOD, "start": "100", "stop": "99"}) == "PRESET 4: STOP MUST BE ABOVE START."
    assert msg(4, {**GOOD, "stop": "12000.000001"}) == "PRESET 4: STOP MUST BE ABOVE START."
    assert P.check(4, {**GOOD, "stop": "12 GHz"}).stop_hz == 12_000_000_000


def test_check_rbw_and_attenuation_limits():
    assert P.check(1, GOOD) == P.Preset(1, 100_000, 800_000_000, None, None, False)
    assert P.check(1, {**GOOD, "rbw": " auto "}).rbw_khz is None
    assert P.check(1, {**GOOD, "rbw": "0.2"}).rbw_khz == 0.2
    assert P.check(1, {**GOOD, "rbw": "850 kHz"}).rbw_khz == 850.0
    for bad in ("0.19", "850.1", "x", "", "-1", "1 MHz"):
        assert msg(1, {**GOOD, "rbw": bad}) == "PRESET 1: RBW IS AUTO OR 0.2 TO 850 kHz."
    assert msg(1, {k: v for k, v in GOOD.items() if k != "rbw"}) == "PRESET 1: RBW IS AUTO OR 0.2 TO 850 kHz."
    assert P.check(1, {**GOOD, "atten": "0"}).atten_db == 0
    assert P.check(1, {**GOOD, "atten": "31 dB"}).atten_db == 31
    assert P.check(1, {**GOOD, "atten": "Auto"}).atten_db is None
    for bad in ("32", "-1", "x", "", "1.5"):
        assert msg(1, {**GOOD, "atten": bad}) == "PRESET 1: ATTEN IS AUTO OR 0 TO 31 dB."
    assert msg(1, {k: v for k, v in GOOD.items() if k != "atten"}) == "PRESET 1: ATTEN IS AUTO OR 0 TO 31 dB."
    assert P.check(1, {**GOOD, "lna": 1}).lna is True and P.check(1, {**GOOD, "lna": ""}).lna is False


def test_commands():
    assert P.Preset(2, 1, 2, None, None, False).commands() == [
        "recall defaults", "sweep 1 2", "rbw auto", "attenuate auto", "lna off"]
    assert P.Preset(2, 1, 2, 3.5, 0, True).commands() == [
        "recall defaults", "sweep 1 2", "rbw 3.5", "attenuate 0", "lna on"]


def test_check_all_needs_five_rows():
    rows = [dict(r) for r in P.DEFAULT_ROWS]
    assert [p.slot for p in P.check_all(rows)] == [0, 1, 2, 3, 4]
    for bad in (rows[:4], rows + [GOOD], rows[:4] + ["x"], []):
        with pytest.raises(P.PresetError) as e:
            P.check_all(bad)
        assert str(e.value) == "FIVE PRESETS ARE NEEDED."


def test_clean_fills_and_cuts():
    assert P.clean(None) == P.DEFAULT_ROWS
    assert P.clean([]) == P.DEFAULT_ROWS
    rows = P.clean([{"start": "1" * 30, "lna": 1}, "x"])
    assert rows[0] == {"start": "1" * 20, "stop": "800 MHz", "rbw": "AUTO", "atten": "AUTO", "lna": True}
    assert rows[1] == P.DEFAULT_ROWS[1] and rows[2:] == P.DEFAULT_ROWS[2:]
    assert P.clean([{"lna": None, "rbw": None}])[0]["lna"] is False
    assert P.clean([{"rbw": None}])[0]["rbw"] == "None"


def test_save_and_load(tmp_path):
    rows = [dict(r) for r in P.DEFAULT_ROWS]
    f = tmp_path / "a" / "b" / "presets.json"
    P.save(f, rows)
    assert json.loads(f.read_text(encoding="utf-8")) == {"app": "tinySA Updater", "presets": P.clean(rows)}
    assert f.read_text(encoding="utf-8") == json.dumps({"app": "tinySA Updater", "presets": P.clean(rows)}, indent=1)
    assert P.load(f) == P.clean(rows)
    rows[1]["start"] = "é 30 MHz"
    with pytest.raises(P.PresetError):
        P.save(f, rows)
    f.write_text(json.dumps({"presets": P.DEFAULT_ROWS[:1] * 4 + [{"start": "é"}]}), encoding="utf-8")
    assert P.load(f)[4]["start"] == "é"
    for bad in (b"\xff", b"[]", b"{}", json.dumps({"presets": [1, 2]}).encode(), b"x"):
        f.write_bytes(bad)
        with pytest.raises(P.PresetError) as e:
            P.load(f)
        assert str(e.value) == "THAT FILE IS NOT A PRESETS FILE."
    with pytest.raises(P.PresetError) as e:
        P.load(tmp_path / "none.json")
    assert str(e.value) == "THAT FILE IS NOT A PRESETS FILE."
