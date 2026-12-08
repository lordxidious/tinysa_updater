"""The checklist boxes (install, one-time update, back up, restore): their steps, and the state the page draws.

A step is a dict: label, state (todo, now, done, fail), extra (the right column), pct (a percentage while data
moves), retry (the transfer stopped: the return mark and the percentage where it stopped), plug (KEEP PLUGGED IN:
"on" while the tinySA is there, "off" when it is gone), hints (bullets shown while the step runs) and status
(one bullet that stays, for TURN TINYSA OFF / ON).
"""

from __future__ import annotations

HINTS_UPDATE_MODE = [["off", "TURN TINYSA OFF"], ["", "HOLD JOG WHEEL IN"], ["on", "TURN ON"]]
# USB DRIVER: what to do in Zadig, each bullet turning green when the app sees it happen (see controller._driver)
HINTS_DRIVER = [["", "YES IN THE WINDOWS PROMPT"], ["", "PICK STM32 BOOTLOADER"], ["", "WINUSB IN THE DRIVER BOX"],
                ["", "PRESS INSTALL DRIVER"], ["", "ZADIG CLOSES BY ITSELF"]]

INSTALL = ["INSTALLED FIRMWARE", "FIRMWARE FILE", "USB DISK MODE", "COPY TO SD CARD", "FILE CHECK", "INSTALL",
           "CONFIRM VERSION"]
ONE_TIME = ["DOWNLOAD", "TOOLS", "INSTALLED FIRMWARE", "UPDATE MODE", "USB DRIVER (ONE TIME)", "INSTALL",
            "CONFIRM VERSION"]
BACKUP = ["INSTALLED FIRMWARE", "UPDATE MODE", "USB DRIVER", "BACKUP", "TURN TINYSA OFF", "TURN TINYSA ON",
          "CONFIRM VERSION"]
RESTORE = ["BACKUP FILE", "UPDATE MODE", "USB DRIVER", "RESTORE", "TURN TINYSA OFF", "TURN TINYSA ON",
           "CONFIRM VERSION"]

STEPS = {"install": INSTALL, "onetime": ONE_TIME, "backup": BACKUP, "restore": RESTORE}
HINTS = {"UPDATE MODE": HINTS_UPDATE_MODE, "USB DRIVER": HINTS_DRIVER, "USB DRIVER (ONE TIME)": HINTS_DRIVER}


def step(label: str) -> dict:
    return {"label": label, "state": "todo", "extra": "", "pct": "", "retry": False, "plug": "",
            "hints": [list(h) for h in HINTS.get(label, [])], "status": None}


def new(kind: str, title: str) -> dict:
    """A checklist waiting for the person to start it (phase confirm)."""
    return {"kind": kind, "title": title, "phase": "confirm", "done": False, "failed": False, "writing": False,
            "ask": "", "steps": [step(label) for label in STEPS[kind]]}


def find(check: dict, label: str) -> int:
    return [s["label"] for s in check["steps"]].index(label)


def set_step(check: dict, i: int, state: str | None = None, **fields) -> None:
    st = check["steps"][i]
    if state:
        st["state"] = state
    st.update(fields)


def fail_running(check: dict) -> None:
    """The job stopped: the step that was running is the one that failed; its percentage and return mark stay."""
    check["failed"], check["writing"] = True, False
    for st in check["steps"]:
        if st["state"] == "now":
            st["state"] = "fail"
            if st["pct"]:
                st["retry"] = True


def clock_parts(back: str) -> tuple[str, str]:
    """The clock the tinySA reports (20YY/MM/DD HH:MM:SS) as the popup shows it: 23:41:07 and SUN 2026-12-06."""
    from datetime import datetime
    try:
        t = datetime.strptime(back.strip(), "%Y/%m/%d %H:%M:%S")
    except ValueError:
        return back.strip(), ""
    days = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]          # not %a: that follows the PC's language
    return t.strftime("%H:%M:%S"), f"{days[t.weekday()]} {t:%Y-%m-%d}"
