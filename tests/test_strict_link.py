"""Exact checks of the console link: what is sent, what is read, the messages and the time limits."""

import pytest

from tinysa_updater import link as link_mod
from tinysa_updater.link import MAX_LINE, PROMPT, Link, LinkError


class Script:
    """A port that answers with fixed bytes, a few at a time, and records every read size and write."""

    def __init__(self, data=b"", step=None):
        self.data = bytearray(data)
        self.step = step
        self.sizes = []
        self.sent = bytearray()
        self.closed = False

    def read(self, n=1):
        self.sizes.append(n)
        take = n if self.step is None else min(n, self.step)
        out = bytes(self.data[:take])
        del self.data[:take]
        return out

    def write(self, b):
        self.sent += b
        return len(b)

    def close(self):
        self.closed = True


class Clock:
    """time.monotonic that moves one second each time it is read."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 1.0
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(link_mod.time, "monotonic", c)
    return c


def echo(cmd):
    return cmd.encode("ascii") + b"\r\n"


def test_default_time_limit_is_25_seconds():
    assert Link(Script()).timeout == 25.0


def test_command_sends_the_line_and_returns_clean_lines():
    s = Script(echo("info") + b"ui on\r\nfirst\r\n\r\ncaf\xc3\xa9\r\nlast\r\n" + PROMPT, step=3)
    assert Link(s).command("info") == ["first", "caf\ufffd\ufffd", "last"]
    assert bytes(s.sent) == b"info\r"
    assert set(s.sizes) == {1}
    assert s.data == b""


def test_command_with_a_ui_on_only_reply_is_empty():
    s = Script(echo("x") + b"ui on\r\n" + PROMPT)
    assert Link(s).command("x") == []


def test_every_refusal_has_its_own_message():
    for reply, msg in link_mod.REFUSALS.items():
        s = Script(echo("a") + reply.encode() + b"\r\n" + PROMPT)
        with pytest.raises(LinkError) as e:
            Link(s).command("a")
        assert str(e.value) == msg


def test_line_length_limit_is_exactly_the_tinysa_one():
    ok = "a" * MAX_LINE
    s = Script(echo(ok) + PROMPT)
    assert Link(s).command(ok) == []
    with pytest.raises(LinkError) as e:
        Link(Script()).command("a" * (MAX_LINE + 1))
    assert str(e.value) == f"command too long for the tinySA ({MAX_LINE + 1} > {MAX_LINE} characters)"


def test_echo_after_leftovers_is_accepted_and_a_wrong_echo_is_reported():
    s = Script(b"junk" + echo("vbat") + b"4100 mV\r\n" + PROMPT)
    assert Link(s).command("vbat") == ["4100 mV"]
    s = Script(b"vbaX\r\n" + PROMPT)
    with pytest.raises(LinkError) as e:
        Link(s).command("vbat")
    assert str(e.value) == "unexpected echo from the tinySA: b'vbaX\\r\\n'"


def test_sync_sends_two_empty_lines_and_waits_for_two_prompts():
    s = Script(b"old" + PROMPT + PROMPT + b"extra")
    Link(s).sync()
    assert bytes(s.sent) == b"\r\r"
    assert s.data == b"extra"


def test_sync_waits_five_seconds_for_each_prompt(clock):
    s = Script()
    with pytest.raises(LinkError) as e:
        Link(s, timeout=1000).sync()
    assert str(e.value) == "no reply from the tinySA"
    assert len(s.sizes) == 6           # the clock moves 1 s per reading: 5 s allow 6 reads


def test_sync_waits_five_seconds_for_the_second_prompt(clock):
    s = Script(PROMPT)
    with pytest.raises(LinkError):
        Link(s, timeout=1000).sync()
    assert len(s.sizes) == len(PROMPT) + 6


def test_read_until_stops_after_its_own_time_limit(clock):
    s = Script(echo("a"))
    with pytest.raises(LinkError) as e:
        Link(s, timeout=1000).command("a", timeout=3)
    assert str(e.value) == "no reply from the tinySA"
    assert len(s.sizes) - len(echo("a")) == 4


def test_read_until_uses_the_link_time_limit_by_default(clock):
    s = Script()
    with pytest.raises(LinkError):
        Link(s, timeout=4).command("a")
    assert len(s.sizes) == 5


def test_read_until_stops_on_endless_data(clock):
    s = Script(b"x" * 100)
    with pytest.raises(LinkError):
        Link(s, timeout=5).command("a")
    assert len(s.sizes) == 6


def test_binary_read_asks_for_what_is_missing_and_reports_progress():
    data = bytes(range(256)) * 40          # 10240 bytes: three blocks of at most 4096
    s = Script(echo("sd_read A") + len(data).to_bytes(4, "little") + data + PROMPT + b"rest", step=1000)
    seen = []
    out = Link(s).command_binary("sd_read A", len(data), lambda got, n: seen.append((got, n)))
    assert out == data
    assert seen == [(4096, 10240), (8192, 10240), (10240, 10240)]
    assert s.data == b"rest"


def test_binary_read_asks_exactly_for_the_missing_bytes():
    s = Script(echo("r") + (6).to_bytes(4, "little") + b"abcdef" + PROMPT, step=2)
    assert Link(s).command_binary("r", 6) == b"abcdef"
    sizes = s.sizes[len(echo("r")):]
    assert sizes[:5] == [4, 2, 6, 4, 2]


def test_binary_read_with_a_different_size_reports_the_text():
    s = Script(echo("r") + b"err: no file\r\n" + PROMPT)
    with pytest.raises(LinkError) as e:
        Link(s).command_binary("r", 99)
    assert str(e.value) == "err: no file"
    s = Script(echo("r") + b"\xc3\xa9 x\r\n" + PROMPT)
    with pytest.raises(LinkError) as e:
        Link(s).command_binary("r", 99)
    assert str(e.value) == "\ufffd\ufffd x"


def test_binary_read_with_no_text_says_no_file():
    s = Script(echo("r") + b"    " + PROMPT)
    with pytest.raises(LinkError) as e:
        Link(s).command_binary("r", 99)
    assert str(e.value) == "the tinySA did not send the file"


def test_binary_read_keeps_its_own_time_limit(clock):
    s = Script(echo("r"))
    with pytest.raises(LinkError) as e:
        Link(s, timeout=1000).command_binary("r", 4, timeout=3)
    assert str(e.value) == "no reply from the tinySA (0 of 4 bytes)"
    assert len(s.sizes) - len(echo("r")) == 4


def test_binary_read_time_limit_on_the_data_and_the_prompt(clock):
    s = Script(echo("r") + (2).to_bytes(4, "little") + b"a")
    with pytest.raises(LinkError) as e:
        Link(s, timeout=1000).command_binary("r", 2, timeout=3)
    assert str(e.value) == "no reply from the tinySA (1 of 2 bytes)"
    assert len(s.sizes) < 30
    s = Script(echo("r") + (2).to_bytes(4, "little") + b"ab")
    with pytest.raises(LinkError):
        Link(s, timeout=1000).command_binary("r", 2, timeout=3)
    assert len(s.sizes) < 30
    s = Script(echo("r") + b"zzzz")
    with pytest.raises(LinkError):
        Link(s, timeout=1000).command_binary("r", 2, timeout=3)
    assert len(s.sizes) < 30


def test_command_no_prompt_ends_at_the_expected_line():
    s = Script(echo("reset dfu") + b"ui on\r\ncaf\xc3\xa9\r\nbye\r\nafter", step=2)
    lines = Link(s).command_no_prompt("reset dfu", "bye")
    assert lines == ["ui on", "caf\ufffd\ufffd", "bye", ""]
    assert s.data == b"after"
    assert set(s.sizes[len(echo("reset dfu")):]) == {1}


def test_command_no_prompt_reports_the_reply_when_the_prompt_comes():
    s = Script(echo("f") + b"ui on\r\n\r\nerror: bad\r\nmore \xc3\xa9\r\n" + PROMPT)
    with pytest.raises(LinkError) as e:
        Link(s).command_no_prompt("f", "done")
    assert str(e.value) == "error: bad / more \ufffd\ufffd"
    s = Script(echo("f") + b"ui on\r\n" + PROMPT)
    with pytest.raises(LinkError) as e:
        Link(s).command_no_prompt("f", "done")
    assert str(e.value) == "the tinySA refused the command"


def test_command_no_prompt_time_limits(clock):
    s = Script(echo("f"))
    with pytest.raises(LinkError) as e:
        Link(s, timeout=1000).command_no_prompt("f", "done", timeout=3)
    assert str(e.value) == "no reply from the tinySA"
    assert len(s.sizes) - len(echo("f")) == 4
    s = Script(echo("f"))
    with pytest.raises(LinkError):
        Link(s, timeout=4).command_no_prompt("f", "done")
    assert len(s.sizes) - len(echo("f")) == 5
    s = Script(echo("f") + b"x" * 50)
    with pytest.raises(LinkError):
        Link(s, timeout=1000).command_no_prompt("f", "done", timeout=3)
    assert len(s.sizes) - len(echo("f")) == 4


def test_close_closes_and_ignores_errors():
    s = Script()
    Link(s).close()
    assert s.closed

    class Bad:
        def close(self):
            raise OSError("gone")
    Link(Bad()).close()
