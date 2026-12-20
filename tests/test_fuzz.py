"""Fuzz tests: every parser gets random and hostile input; only the app's own errors may come out."""
import struct
import tempfile
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tinysa_updater import device as dev
from tinysa_updater import dfu, jobs, presets
from tinysa_updater import firmware as fw
from tinysa_updater.link import PROMPT, Link, LinkError

settings.register_profile("fuzz", database=None)
settings.load_profile("fuzz")
S = settings(max_examples=1000, deadline=None, database=None, suppress_health_check=list(HealthCheck))
txt = st.text(max_size=400)
raw = st.binary(max_size=600)


@S
@given(txt)
def test_parse_listing(s):
    try:
        r = fw.parse_listing(s)
        assert r.filename in s
    except fw.FirmwareError:
        pass


@S
@given(raw, st.integers(0, 40), st.integers(0, 2**32 - 1), st.integers(0, 3), st.booleans())
def test_check_image(junk, pos, size, hv, cut):
    data = bytearray(junk.ljust(64 + pos * 4, b"\0")[: 64 + pos * 4])
    data += fw.HEADER_MAGIC + struct.pack("<HHIIII", hv, 0, fw.MODEL_TINYSA4, fw.LOAD_ADDR, size, 0)
    if cut:
        data = data[: len(data) - 10]
    data += junk
    try:
        fw.check_image(bytes(data), "f")
    except fw.FirmwareError:
        pass


@S
@given(raw)
def test_check_image_raw(b):
    try:
        fw.check_image(b)
    except fw.FirmwareError:
        pass



@S
@given(txt)
def test_device_parsers(s):
    v = dev.parse_version(s)
    assert v is None or len(v) == 3
    dev.version_label(v)


@S
@given(txt)
def test_dfu_text(s):
    assert dfu.count_in_list(s) >= 0
    assert dfu.found_in_list(s) == (dfu.count_in_list(s) > 0)
    dfu.flash_ok(1, s)


@S
@given(raw, txt)
def test_backup_version(b, name):
    dfu.backup_version(Path("x" + name.replace("/", "").replace("\0", "")[:50]), b)


class Stream:
    def __init__(self, data):
        self.data = bytearray(data)
        self.sent = b""

    def read(self, n):
        out = bytes(self.data[:n])
        del self.data[:n]
        return out

    def write(self, b):
        self.sent += b

    def close(self):
        pass


def fake(cmd, reply):
    return Link(Stream(cmd.encode() + b"\r\n" + reply), timeout=0.01)


@S
@given(raw, st.sampled_from([b"", PROMPT]))
def test_link_command(reply, tail):
    try:
        fake("version", reply + tail).command("version")
    except LinkError:
        pass


@S
@given(raw, st.integers(0, 5000))
def test_link_binary(reply, n):
    try:
        out = fake('sd_read "A"', reply).command_binary('sd_read "A"', n, timeout=0.01)
        assert len(out) == n
    except LinkError:
        pass


@S
@given(st.lists(st.text(max_size=40), max_size=8), st.lists(st.text(max_size=40), max_size=4))
def test_tinysa_info(version_lines, vbat):
    class L:
        def command(self, line, timeout=None):
            return {"version": version_lines, "vbat": vbat}.get(line, [])
    try:
        dev.TinySA(L()).info()
    except LinkError:
        pass


@S
@given(st.lists(st.text(max_size=60), max_size=10))
def test_tinysa_lines(lines):
    class L:
        def command(self, line, timeout=None):
            return lines
    t = dev.TinySA(L())
    try:
        for f in t.sd_list():
            assert f.size >= 0
    except LinkError:
        pass
    t.clock()
    t.usbdisk_state()
    try:
        t.fw_check()
    except dev.FwCheckError:
        pass


@settings(max_examples=1000, deadline=None, database=None, suppress_health_check=list(HealthCheck))
@given(st.text(min_size=1, max_size=40))
def test_free_name_stays_in_folder(name):
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d) / "out"
        folder.mkdir()
        try:
            p = jobs.free_name(folder, name)
        except (ValueError, OSError):
            return
        assert p.resolve().parent == folder.resolve(), (name, p)


cell = st.one_of(st.text(max_size=30), st.integers(), st.floats(), st.none(), st.booleans(),
                 st.from_regex(r"[0-9]{1,400}(\.[0-9]{1,400})?( ?[kMG]Hz)?", fullmatch=True))
row = st.dictionaries(st.sampled_from(["start", "stop", "rbw", "atten", "lna", "x"]), cell, max_size=6)


@S
@given(st.lists(row, max_size=7) | cell)
def test_presets(rows):
    presets.clean(rows)
    try:
        for p in presets.check_all(rows):
            assert p.start < p.stop
            p.commands()
    except (presets.PresetError, TypeError):
        pass


@S
@given(st.text(max_size=40))
def test_parse_freq(s):
    try:
        presets.fmt_freq(presets.parse_freq(s))
    except ValueError:
        pass


@S
@given(raw)
def test_presets_load(b):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "p.json"
        p.write_bytes(b)
        try:
            presets.load(p)
        except presets.PresetError:
            pass


@S
@given(st.integers(1, 500), st.integers(0, 500), st.sampled_from(["", " MHz", "GHz", "khz"]))
def test_preset_long_numbers(a, b, unit):
    text = "9" * a + ("." + "9" * b if b else "") + unit
    try:
        presets.check(1, {"start": text, "stop": "100"})
    except presets.PresetError:
        pass
