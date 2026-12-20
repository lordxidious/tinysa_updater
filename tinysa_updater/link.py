"""Console link to the tinySA over its USB serial port.

Protocol (tinySA firmware main.c, VNAShell_readLine / VNAShell_executeLine):
  - the PC sends a command line ending in "\\r"
  - the tinySA echoes the typed characters, then "\\r\\n"
  - then the reply, then the prompt "ch> "
  - "ui on\\r\\n" can come in front of a text reply, never in front of binary data
"""

from __future__ import annotations

import time

PROMPT = b"ch> "
NEWLINE = b"\r\n"
UI_ON_NOTICE = "ui on"
MAX_LINE = 47          # VNA_SHELL_MAX_LENGTH 48 including the terminating zero


class LinkError(Exception):
    """The tinySA did not answer as expected."""


# Replies the tinySA gives instead of running a command (main.c VNAShell_executeLine)
REFUSALS = {
    "keypad active": "A keypad is open on the tinySA screen. Close it, then try again.",
    "usb disk mode active": "The tinySA is in USB DISK mode. Touch its screen to leave it, then try again.",
    "firmware update active": "The tinySA is installing firmware. Wait until it restarts.",
    "Command timeout": "The tinySA did not finish the command in time. Try again.",
}


class Link:
    """Wraps a byte stream with read(n) / write(b) / close(), such as serial.Serial."""

    def __init__(self, stream, timeout: float = 25.0):
        self.stream = stream
        self.timeout = timeout

    # ---- low level -------------------------------------------------------------------

    def _read_exact(self, n: int, timeout: float | None = None) -> bytes:
        deadline = time.monotonic() + (timeout or self.timeout)
        buf = bytearray()
        while len(buf) < n:
            chunk = self.stream.read(n - len(buf))
            if chunk:
                buf += chunk
            if len(buf) < n and time.monotonic() > deadline:
                raise LinkError(f"no reply from the tinySA ({len(buf)} of {n} bytes)")
        return bytes(buf)

    def _read_until(self, marker: bytes, timeout: float | None = None) -> bytes:
        deadline = time.monotonic() + (timeout or self.timeout)
        buf = bytearray()
        while not buf.endswith(marker):
            chunk = self.stream.read(1)
            if chunk:
                buf += chunk
            if not buf.endswith(marker) and time.monotonic() > deadline:
                raise LinkError("no reply from the tinySA")
        return bytes(buf)

    def _send_line(self, line: str) -> None:
        if len(line) > MAX_LINE:
            raise LinkError(f"command too long for the tinySA ({len(line)} > {MAX_LINE} characters)")
        self.stream.write(line.encode("ascii") + b"\r")
        echo = self._read_until(NEWLINE)
        # The echo can be preceded by leftovers; it must end with the command itself.
        if not echo[:-2].endswith(line.encode("ascii")):
            raise LinkError(f"unexpected echo from the tinySA: {echo!r}")

    # ---- public ----------------------------------------------------------------------

    def sync(self) -> None:
        """Clear anything pending and wait for a fresh prompt."""
        self.stream.write(b"\r")
        self._read_until(PROMPT, timeout=5.0)
        # A second empty line proves the prompt is current, not a leftover.
        self.stream.write(b"\r")
        self._read_until(PROMPT, timeout=5.0)

    def command(self, line: str, timeout: float | None = None) -> list[str]:
        """Run a text command and return its reply lines (prompt and "ui on" removed)."""
        self._send_line(line)
        raw = self._read_until(PROMPT, timeout)[: -len(PROMPT)]
        text = raw.decode("ascii", errors="replace")
        lines = [ln for ln in text.split("\r\n") if ln and ln != UI_ON_NOTICE]
        for ln in lines:
            if ln in REFUSALS:
                raise LinkError(REFUSALS[ln])
        return lines

    def command_no_prompt(self, line: str, expect: str, timeout: float | None = None) -> list[str]:
        """Run a command after which the tinySA restarts: ends at `expect`, no prompt follows.

        If the prompt comes instead, the command failed; its reply lines are in the error.
        """
        self._send_line(line)
        want = expect.encode("ascii") + NEWLINE
        deadline = time.monotonic() + (timeout or self.timeout)
        buf = bytearray()
        while True:
            chunk = self.stream.read(1)
            if chunk:
                buf += chunk
                if buf.endswith(want):
                    return buf.decode("ascii", errors="replace").split("\r\n")
                if buf.endswith(PROMPT):
                    text = buf[: -len(PROMPT)].decode("ascii", errors="replace")
                    lines = [ln for ln in text.split("\r\n") if ln and ln != UI_ON_NOTICE]
                    raise LinkError(" / ".join(lines) or "the tinySA refused the command")
            if time.monotonic() > deadline:
                raise LinkError("no reply from the tinySA")

    def command_binary(self, line: str, expected_size: int, progress=None,
                       timeout: float | None = None) -> bytes:
        """Run sd_read: 4-byte little-endian size, the file data, then the prompt.

        expected_size comes from sd_list; a size header that differs means the tinySA
        sent an error text instead of data.
        """
        self._send_line(line)
        head = self._read_exact(4, timeout)
        size = int.from_bytes(head, "little")
        if size != expected_size:
            rest = self._read_until(PROMPT, timeout)[: -len(PROMPT)]
            msg = (head + rest).decode("ascii", errors="replace").strip()
            raise LinkError(msg or "the tinySA did not send the file")
        data = bytearray()
        while len(data) < size:
            data += self._read_exact(min(4096, size - len(data)), timeout)
            if progress:
                progress(len(data), size)
        self._read_until(PROMPT, timeout)
        return bytes(data)

    def close(self) -> None:
        try:
            self.stream.close()
        except Exception:
            pass
