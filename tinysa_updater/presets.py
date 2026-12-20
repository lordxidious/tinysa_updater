"""PRESETS: the five presets the app writes, how each is checked, and the commands that write it.

The tinySA has no command that sends a preset back, so the app keeps the set it last wrote in its own file.
Each preset starts from the defaults (main.c cmd_recall "defaults"), then sweep, rbw, attenuate and lna
(main.c cmd_sweep, sa_cmd.c cmd_rbw, cmd_attenuate, cmd_lna), then save {slot} (main.c cmd_save, SAVEAREA_MAX 5).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

SLOTS = [0, 1, 2, 3, 4]
SLOT_NAMES = ["STARTUP", "1", "2", "3", "4"]
MAX_HZ = 12_000_000_000          # the firmware sets its own top; the app reads back what the tinySA kept
RBW_KHZ = (0.2, 850.0)           # sa_cmd.c cmd_rbw (TINYSA4): 0.2..850 kHz or auto
ATTEN_DB = (0, 31)               # sa_cmd.c cmd_attenuate: 0..31 or auto
UNITS = {"HZ": 1, "KHZ": 1_000, "MHZ": 1_000_000, "GHZ": 1_000_000_000}

DEFAULT_ROWS = [
    {"start": "100 kHz", "stop": "800 MHz", "rbw": "AUTO", "atten": "AUTO", "lna": False},
    {"start": "30 MHz", "stop": "88 MHz", "rbw": "AUTO", "atten": "AUTO", "lna": False},
    {"start": "136 MHz", "stop": "174 MHz", "rbw": "AUTO", "atten": "AUTO", "lna": False},
    {"start": "400 MHz", "stop": "470 MHz", "rbw": "AUTO", "atten": "AUTO", "lna": False},
    {"start": "2400 MHz", "stop": "2500 MHz", "rbw": "AUTO", "atten": "AUTO", "lna": True},
]


class PresetError(ValueError):
    """A preset that cannot be written; the text says which one and why."""


@dataclass
class Preset:
    slot: int
    start_hz: int
    stop_hz: int
    rbw_khz: float | None        # None = AUTO
    atten_db: int | None         # None = AUTO
    lna: bool

    def commands(self) -> list[str]:
        rbw = "auto" if self.rbw_khz is None else f"{self.rbw_khz:g}"
        att = "auto" if self.atten_db is None else str(self.atten_db)
        return ["recall defaults", f"sweep {self.start_hz} {self.stop_hz}", f"rbw {rbw}",
                f"attenuate {att}", "lna on" if self.lna else "lna off"]


def parse_freq(text: str) -> int:
    """'100 kHz', '2.4 GHz', '88MHz' or a bare number (MHz) to Hz."""
    m = re.fullmatch(r"\s*([0-9]{1,12}(?:\.[0-9]{1,9})?)\s*([kKmMgG]?[hH][zZ])?\s*", str(text))
    if not m:
        raise ValueError
    unit = UNITS[(m.group(2) or "MHz").upper()]
    return round(float(m.group(1)) * unit)


def fmt_freq(hz: int) -> str:
    if hz >= 1_000_000:
        return f"{hz / 1_000_000:g} MHz"
    if hz >= 1_000:
        return f"{hz / 1_000:g} kHz"
    return f"{hz} Hz"


def check(slot: int, row: dict) -> Preset:
    name = "THE STARTUP PRESET" if slot == 0 else f"PRESET {slot}"
    try:
        start = parse_freq(row.get("start", ""))
    except ValueError:
        raise PresetError(f"{name}: START IS NOT A FREQUENCY.") from None
    try:
        stop = parse_freq(row.get("stop", ""))
    except ValueError:
        raise PresetError(f"{name}: STOP IS NOT A FREQUENCY.") from None
    if not start < stop <= MAX_HZ:
        raise PresetError(f"{name}: STOP MUST BE ABOVE START.")
    rbw_t = str(row.get("rbw", "")).strip().upper()
    rbw = None
    if rbw_t != "AUTO":
        try:
            rbw = float(re.sub(r"\s*KHZ$", "", rbw_t))
        except ValueError:
            rbw = -1.0
        if not RBW_KHZ[0] <= rbw <= RBW_KHZ[1]:
            raise PresetError(f"{name}: RBW IS AUTO OR 0.2 TO 850 kHz.")
    att_t = str(row.get("atten", "")).strip().upper()
    att = None
    if att_t != "AUTO":
        att_t = re.sub(r"\s*DB$", "", att_t)
        if not att_t.isdigit() or not ATTEN_DB[0] <= int(att_t) <= ATTEN_DB[1]:
            raise PresetError(f"{name}: ATTEN IS AUTO OR 0 TO 31 dB.")
        att = int(att_t)
    return Preset(slot, start, stop, rbw, att, bool(row.get("lna")))


def check_all(rows: list[dict]) -> list[Preset]:
    if len(rows) != len(SLOTS) or not all(isinstance(r, dict) for r in rows):
        raise PresetError("FIVE PRESETS ARE NEEDED.")
    return [check(s, r) for s, r in zip(SLOTS, rows, strict=True)]


def clean(rows) -> list[dict]:
    """Rows as the page shows them; anything missing or broken comes back as the default row."""
    out = []
    for i, d in enumerate(DEFAULT_ROWS):
        r = rows[i] if isinstance(rows, list) and i < len(rows) and isinstance(rows[i], dict) else {}
        out.append({k: (bool(r.get(k, v)) if k == "lna" else str(r.get(k, v))[:20]) for k, v in d.items()})
    return out


def save(path: Path, rows: list[dict]) -> None:
    check_all(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"app": "tinySA Updater", "presets": clean(rows)}, indent=1), encoding="utf-8")


def load(path: Path) -> list[dict]:
    """The rows in a presets file. Raises PresetError for a file that is not one."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PresetError("THAT FILE IS NOT A PRESETS FILE.") from None
    if not isinstance(data, dict) or not isinstance(data.get("presets"), list) or len(data["presets"]) != len(SLOTS):
        raise PresetError("THAT FILE IS NOT A PRESETS FILE.")
    return clean(data["presets"])
