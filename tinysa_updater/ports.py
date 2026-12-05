"""Find the tinySA serial port.

USB IDs from the firmware (usbcfg.c): VID 0x1781 PID 0x0A44 since V1.4-273,
VID 0x0483 PID 0x5740 before that.
"""

from __future__ import annotations

from dataclasses import dataclass

TINYSA_IDS = {(0x1781, 0x0A44), (0x0483, 0x5740)}


@dataclass(frozen=True)
class PortInfo:
    device: str          # "COM7"
    description: str


def list_tinysa_ports(lister=None) -> list[PortInfo]:
    """Ports whose USB IDs belong to a tinySA. lister: injectable for tests."""
    if lister is None:
        from serial.tools import list_ports
        lister = list_ports.comports
    found = []
    for p in lister():
        if (p.vid, p.pid) in TINYSA_IDS:
            found.append(PortInfo(p.device, p.description or ""))
    return sorted(found, key=lambda p: p.device)


def open_serial(device: str):
    """Open the tinySA port. Raises OSError with a plain message when it is in use."""
    import serial
    try:
        return serial.Serial(device, baudrate=115200, timeout=0.2, write_timeout=5)
    except serial.SerialException as e:
        text = str(e)
        if "Access is denied" in text or "PermissionError" in text or "busy" in text.lower():
            raise OSError(f"{device} is in use by another program. Close tinySA-App or any "
                          f"other program using the tinySA, then try again.") from e
        raise OSError(f"Can't open {device}: {text}") from e
