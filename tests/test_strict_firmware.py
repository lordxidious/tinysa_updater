"""Exact checks of the firmware files: the header and trailer rules, the messages, the downloads and the cache."""

import struct

import pytest

from tinysa_updater import firmware as fw

FE = fw.FirmwareError


def image(at=0x1A0, size=4096, hv=1, model=fw.MODEL_TINYSA4, load=fw.LOAD_ADDR, size_field=None, version=b"tinySA4_v1.4-345",
          tmagic=fw.TRAILER_MAGIC, tsize=None):
    body = bytearray(size)
    hdr = fw.HEADER_MAGIC + struct.pack("<HHIIII", hv, 76, model, load, size if size_field is None else size_field, 0)
    hdr += version.ljust(48, b"\0")[:48]
    body[at:at + len(hdr)] = hdr
    body[size - 12:] = struct.pack("<III", tmagic, size if tsize is None else tsize, 0)
    return bytes(body)


def err(data, name="F.BIN"):
    with pytest.raises(FE) as e:
        fw.check_image(data, name)
    return str(e.value)


def test_check_image_good_and_the_exact_version():
    assert fw.check_image(image(), "F.BIN") == "tinySA4_v1.4-345"
    assert fw.check_image(image(at=64), "F.BIN") == "tinySA4_v1.4-345"
    full = bytearray(image(version=b"V" * 48))
    full[0x1A0 + 76] = ord("Z")                         # the byte right after the 48 version bytes
    assert fw.check_image(bytes(full), "F") == "V" * 48
    assert fw.check_image(image(version=b"caf\xc3\xa9"), "F") == "caf\ufffd\ufffd"
    assert fw.check_image(image(hv=0x8001), "F") == "tinySA4_v1.4-345"


def test_check_image_uses_the_first_header_from_byte_64():
    two = bytearray(image())
    two[0x300:0x300 + 28] = fw.HEADER_MAGIC + struct.pack("<HHIIII", 1, 76, 4, fw.LOAD_ADDR, 4096, 0)
    assert fw.check_image(bytes(two), "F") == "tinySA4_v1.4-345"
    early = bytearray(image(at=0x1A0))
    early[60:68] = fw.HEADER_MAGIC                      # starts before byte 64: never a header
    assert fw.check_image(bytes(early), "F") == "tinySA4_v1.4-345"


def test_check_image_header_place_rules():
    none = bytes(4096)
    assert err(none) == "F.BIN is not a tinySA Ultra firmware file with an SD update header."
    assert err(image(at=0x1A2)) == "F.BIN is not a tinySA Ultra firmware file with an SD update header."
    assert err(image(at=60)) == "F.BIN is not a tinySA Ultra firmware file with an SD update header."
    assert fw.check_image(image(at=68), "F") == "tinySA4_v1.4-345"


def test_check_image_cut_off_header():
    whole = image(at=64, size=4096)
    assert err(whole[:64 + 75]) == "F.BIN is incomplete (header cut off)."
    cut = whole[:64 + 76]
    assert err(cut) == "F.BIN is incomplete (140 of 4096 bytes)."


def test_check_image_model_message():
    assert err(image(model=0x0407)) == "F.BIN is firmware for another tinySA model."
    assert err(image(model=5)) == "F.BIN is firmware for another tinySA model."
    assert fw.check_image(image()) == "tinySA4_v1.4-345"


def test_check_image_header_version_and_load_address():
    assert err(image(hv=0)) == "F.BIN has a header this app doesn't know."
    assert err(image(load=0x08000004)) == "F.BIN has a header this app doesn't know."


def test_check_image_size_and_trailer():
    assert err(image(size_field=5000)) == "F.BIN is incomplete (4096 of 5000 bytes)."
    assert err(image(size_field=0xFFFFFFF0)) == f"F.BIN is incomplete (4096 of {0xFFFFFFF0} bytes)."
    assert err(image(tmagic=0x11111111)) == "F.BIN is incomplete (end of image not found)."
    assert err(image(tsize=4095)) == "F.BIN is incomplete (end of image not found)."
    assert err(image(tmagic=0x11111111, tsize=4095)) == "F.BIN is incomplete (end of image not found)."
    assert err(image(tmagic=0xC44E4546)) == "F.BIN is incomplete (end of image not found)."


def test_check_image_default_name_and_model():
    with pytest.raises(FE) as e:
        fw.check_image(bytes(10))
    assert str(e.value) == "file is not a tinySA Ultra firmware file with an SD update header."
    with pytest.raises(FE) as e:
        fw.check_image(image(model=7))
    assert str(e.value) == "file is firmware for another tinySA model."


LISTING = '<a href="tinySA4_v1.4-9-gaaaaaaa.bin">x</a><a href="tinySA4_v1.10-1-gbbbbbbb.bin">x</a>'


def test_parse_listing_newest_full_url_and_message():
    r = fw.parse_listing(LISTING, "http://h/d/")
    assert r == fw.Release("tinySA4_v1.10-1-gbbbbbbb.bin", (1, 10, 1), "http://h/d/tinySA4_v1.10-1-gbbbbbbb.bin")
    assert fw.parse_listing(LISTING).url == fw.FIRMWARE_URL + "tinySA4_v1.10-1-gbbbbbbb.bin"
    with pytest.raises(FE) as e:
        fw.parse_listing("nothing")
    assert str(e.value) == "No firmware file found on the tinySA firmware page."


def test_latest_release_reads_the_page_with_bad_bytes_and_reports_no_network():
    asked = []

    def getter(url):
        asked.append(url)
        return b"\xff\xfe" + LISTING.encode()
    assert fw.latest_release("http://h/", getter).url == "http://h/tinySA4_v1.10-1-gbbbbbbb.bin"
    assert asked == ["http://h/"]
    assert fw.latest_release(getter=getter).url.startswith(fw.FIRMWARE_URL)
    assert asked[-1] == fw.FIRMWARE_URL

    def offline(url):
        raise OSError("down")
    with pytest.raises(FE) as e:
        fw.latest_release("http://h/", offline)
    assert str(e.value) == "Can't reach the firmware page (down). Check the internet connection."


def test_download_asks_with_two_minutes_and_checks_the_image():
    asked = []
    good = image()

    def getter(url, timeout):
        asked.append((url, timeout))
        return good
    rel = fw.Release("A.bin", (1, 4, 345), "http://h/A.bin")
    assert fw.download(rel, getter) == good
    assert asked == [("http://h/A.bin", 120)]
    with pytest.raises(FE) as e:
        fw.download(rel, lambda url, timeout: bytes(10))
    assert str(e.value) == "A.bin is not a tinySA Ultra firmware file with an SD update header."

    def offline(url, timeout):
        raise OSError("down")
    with pytest.raises(FE) as e:
        fw.download(rel, offline)
    assert str(e.value) == "Download failed (down). Check the internet connection."


def test_get_sends_the_user_agent_and_time_limit(monkeypatch):
    seen = {}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"body"

    def urlopen(req, timeout):
        seen["url"], seen["agent"], seen["timeout"] = req.full_url, req.get_header("User-agent"), timeout
        return Reply()
    monkeypatch.setattr(fw.urllib.request, "urlopen", urlopen)
    assert fw._get("http://h/x", 7) == b"body"
    assert seen == {"url": "http://h/x", "agent": "tinySA-Updater", "timeout": 7}
    fw._get("http://h/y")
    assert seen["timeout"] == 30
