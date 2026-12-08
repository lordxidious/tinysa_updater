"""The window's page driven like a user would, in a real browser engine, wired to the real controller
and the simulated tinySA: connect, tick files, copy, update, unplug, old firmware.

Engine: Microsoft Edge on Windows (the same engine as the app window, WebView2), Chrome elsewhere.
Set TSA_SHOTS=<folder> to save a picture of each screen.
"""

import os
import shutil
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_jobs_e2e import World  # noqa: E402

from tinysa_updater.ui import controller as ctl  # noqa: E402
from tinysa_updater.ui.window import PIN, Bridge, page_path  # noqa: E402

SHOTS = os.environ.get("TSA_SHOTS")
METHODS = [m for m in dir(Bridge) if not m.startswith("_")]


def _launch(p):
    if sys.platform == "win32":
        return p.chromium.launch(channel="msedge")
    exe = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("msedge")
    if not exe:
        pytest.skip("no Chrome or Edge on this machine")
    return p.chromium.launch(executable_path=exe, args=["--no-sandbox"])


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b = _launch(p)
        yield b
        b.close()


def open_page(browser, world, tmp_path, scheme="dark"):
    c = ctl.Controller(env=world.env(), folder=tmp_path / "Documents" / "tinySA", watch=False)
    bridge = Bridge(c)
    page = browser.new_page(viewport={"width": PIN[0], "height": PIN[1]}, color_scheme=scheme)
    page.expose_function("__py", lambda name, *a: getattr(bridge, name)(*a))
    stub = "window.pywebview={api:{%s}};" % ",".join(
        f"{m}:(...a)=>window.__py('{m}',...a)" for m in METHODS)
    page.add_init_script(stub)
    page.goto(page_path().as_uri())
    return c, page


def until(page, c, cond, limit=10.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        c.wait()
        page.wait_for_timeout(300)          # the page polls every 250 ms
        if cond():
            return
    raise AssertionError("the page did not reach the expected state")


def fits(page):
    """Nothing is cut off, wrapped onto two lines or scrolls sideways at the pinned size."""
    bad = page.evaluate("""() => {
      const out = [];
      if (document.documentElement.scrollWidth > innerWidth || document.documentElement.scrollHeight > innerHeight)
        out.push('page scrolls');
      for (const e of document.querySelectorAll('header *, .bar *, .foot *, button, .ovl.show .box *')) {
        const r = e.getBoundingClientRect();
        if (!r.width || getComputedStyle(e).display === 'none') continue;
        if (e.closest('.liclist, .lictext') && !e.matches('.liclist, .lictext')) continue;   // scrolls in its box
        if (r.right > innerWidth + 0.5 || r.bottom > innerHeight + 0.5) out.push('outside: ' + (e.id || e.textContent.trim()));
        if (e.tagName === 'BUTTON' && r.height > 32) out.push('wrapped: ' + e.textContent.trim());
      }
      return out;
    }""")
    assert not bad, bad


def shot(page, name):
    if SHOTS:
        page.wait_for_timeout(400)                  # let the progress bar finish moving
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path, version="tinySA4_v1.4-300-gabc1234", battery_mv=4020)
    (w.card / "SA_250412_211000.csv").write_bytes(b"f,l\r\n" * 2800)
    (w.card / "SA_250412_211400.csv").write_bytes(b"f,l\r\n" * 2800)
    (w.card / "SA_250412_211500.bmp").write_bytes(b"\0" * 307254)
    (w.card / "FIELD SITE 3.csv").write_bytes(b"f,l\r\n" * 900)
    return w


def test_connect_copy_update(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    c.tick()                                                  # the port watcher finds COM7 by itself
    until(page, c, lambda: page.text_content("#latest") == "v1.4-345")
    assert page.text_content("#model") == "TINYSA Ultra+"
    assert page.text_content("#zs") == "ZS407"
    assert page.text_content("#installed") == "v1.4-300"
    assert page.locator("#rows tr").count() == 4
    fits(page)
    # every button in the SD card bar and the folder bar is one width, and every side-panel button is another
    widths = "els => els.map(e => Math.round(e.getBoundingClientRect().width))"
    bar = page.eval_on_selector_all(".cmd button", widths)
    assert len(bar) == 4 and len(set(bar)) == 1, bar
    side = page.eval_on_selector_all(".side .acts button", widths)
    assert len(side) == 8 and len(set(side)) == 1, side
    squeezed = page.eval_on_selector_all(".side .sep, .side .bat",
                                         "els => els.filter(e => e.getBoundingClientRect().height < 1).length")
    assert squeezed == 0                                         # every divider and the battery bar still show
    assert page.evaluate("document.querySelector('.side .links').getBoundingClientRect().bottom <= "
                         "document.querySelector('.side').getBoundingClientRect().bottom - 16")   # inside the panel
    assert page.evaluate("document.querySelector('.side .links').getBoundingClientRect().top - "
                         "document.getElementById('bReset').getBoundingClientRect().bottom") >= 20   # not crowded
    for sel in ("#bCopySel", "#bCopyAll", "#bDelete", "#bRefresh", "#bUpdate", "#bCheck", "#bConnect", "#bClock", "#bTouch",
                "#bPresets", "#bUltra", "#bReset",
                "#bFolder", "#bOpen"):
        assert page.eval_on_selector(sel, "e => e.scrollWidth <= e.clientWidth"), sel
    shot(page, "1_connected")

    # the refresh button sits beside LATEST FIRMWARE, on the same line, and looks up the newest firmware again
    assert page.evaluate("""(() => { const b = document.getElementById('bCheck').getBoundingClientRect(),
        r = document.getElementById('latest').closest('.row').getBoundingClientRect(),
        v = document.getElementById('latest').getBoundingClientRect();
        return b.top >= r.top - 1 && b.bottom <= r.bottom + 1 && b.left >= v.right && b.right <= r.right + 1; })()""")
    looked = []
    newest = c.env.latest_release
    c.env.latest_release = lambda: looked.append(1) or newest()
    page.click("#bCheck", position={"x": 9, "y": 13})             # a touchpad click a little off-center
    until(page, c, lambda: looked and not c.busy and page.locator("#bCheck").is_enabled())
    c.env.latest_release = newest

    # tick two rows by clicking a little off-center, as a touchpad click lands
    rows = page.locator("#rows tr")
    for i in (0, 1):
        rows.nth(i).click(position={"x": 200, "y": 19})              # 3 px below the middle of a 32 px row
    page.wait_for_timeout(100)
    assert page.text_content("#bCopySel") == "COPY"
    assert "2 SELECTED" in page.text_content("#count")
    page.click("#bCopySel")
    until(page, c, lambda: not c.busy and page.text_content("#status") == "")
    saved = sorted(p.name for p in (tmp_path / "Documents" / "tinySA").iterdir())
    assert saved == ["FIELD SITE 3.csv", "SA_250412_211000.csv"]
    fits(page)
    shot(page, "2_files_copied")

    page.click("#bUpdate")
    page.wait_for_selector("#onetime.show")
    assert page.text_content("#oTitle") == "INSTALL V1.4-345?"
    assert page.locator("#oSteps .step").all_text_contents()[:2] == ["\u2713INSTALLED FIRMWAREV1.4-300",
                                                                    "\u2713FIRMWARE FILEV1.4-345"]
    assert page.locator("#oButtons button").all_text_contents() == ["CANCEL", "INSTALL"]
    fits(page)
    shot(page, "3_confirm_update")
    page.click("#oGo")
    until(page, c, lambda: "345" in page.text_content("#installed") and not c.busy, limit=20)
    assert page.text_content("#installed") == "v1.4-345"
    assert page.locator("#oSteps .step.done").count() == 7
    assert page.text_content("#oSteps .step:nth-child(4) .x") == "100%"       # COPY TO SD CARD
    assert page.text_content("#oSteps .step:last-child .x") == "V1.4-345"
    assert page.text_content("#status") == ""
    fits(page)
    shot(page, "4_update_done")
    page.click("#oNo")                                                        # CLOSE
    until(page, c, lambda: not page.is_visible("#onetime .box"))

    world.unplugged = True
    c.tick()
    until(page, c, lambda: page.text_content("#conn") == "NOT CONNECTED")
    assert page.text_content("#status").strip() == ""
    fits(page)
    shot(page, "5_unplugged")
    c.stop()


class FakeZadig:
    """Zadig after Yes in the Windows prompt: open for a moment, then it closes itself (exit_on_success)."""

    def __init__(self, open_polls=1):
        self.open_polls = open_polls

    def running(self):
        self.open_polls -= 1
        return self.open_polls >= 0


class FakeDfu:
    """The tinySA in update mode, as dfu-util and Windows would show it."""

    def __init__(self, world, rel_text):
        self.world, self.rel_text = world, rel_text
        self.polls, self.driver, self.flashed, self.zadig = 0, False, False, 0
        self.zadig_proc = None

    def in_update_mode(self):
        self.polls += 1
        return self.polls > 3                     # the jog wheel step takes a moment

    def list_dfu(self):
        if self.in_update_mode() and self.driver and not self.flashed:
            return ('Found DFU: [0483:df11] ver=2200, devnum=5, cfg=1, intf=0, alt=0, '
                    'name="@Internal Flash  /0x08000000/128*0002Kg"')
        return "dfu-util 0.9\n"

    def driverless_present(self):
        return self.polls > 3 and not self.driver

    def other_driver_present(self):
        return False

    def start_zadig(self, zadig):
        self.zadig += 1
        self.driver = True
        return self.zadig_proc or FakeZadig()

    def flash(self, image, progress=None):
        assert image.read_bytes() == self.world.fw
        for pct in (10, 55, 100):
            if progress:
                progress(pct, 100)
        self.flashed = True
        self.world.sim.sd_update = True
        self.world.sim.in_dfu = False                      # :leave: out of update mode
        self.world.sim.restarted_with = self.rel_text     # the new firmware starts after :leave
        return 74, "Download\t[=========================] 100%\nFile downloaded successfully\nError during download get_status"


def test_old_firmware_one_time_update(browser, tmp_path, monkeypatch):
    from tinysa_updater import dfu
    tools = {n: (u, dfu.sha256(n.encode())) for n, (u, _h) in dfu.TOOLS.items()}
    monkeypatch.setattr(dfu, "TOOLS", tools)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local app data"))
    w = World(tmp_path, version="tinySA4_v1.4-200-gabc1234", sd_update=False)
    c, page = open_page(browser, w, tmp_path)
    c.tools_getter = lambda url, timeout=0: next(n for n, (u, _h) in tools.items() if u == url).encode()
    fake = FakeDfu(w, "tinySA4_v1.4-345-gf38c7d7")
    c.dfu_runner = fake
    c.connect("COM7")
    until(page, c, lambda: "TOO OLD" in page.text_content("#status"))
    shot(page, "6_old_firmware")
    page.click("#bUpdate")
    page.wait_for_selector("#onetime.show")
    assert page.text_content("#oTitle") == "ONE-TIME UPDATE TO V1.4-345"
    assert page.locator("#oButtons button").all_text_contents() == ["CANCEL", "START"]
    page.click("#oGo")
    until(page, c, lambda: page.is_visible("#oZadig"), limit=15)
    assert page.locator("#oButtons button").all_text_contents() == ["CANCEL", "OPEN ZADIG"] and fake.zadig == 0
    fits(page)
    shot(page, "32_zadig_asks_first")
    page.click("#oZadig")
    until(page, c, lambda: "345" in page.text_content("#installed") and not c.busy, limit=20)
    assert fake.zadig == 1 and fake.flashed
    assert page.text_content("#installed") == "v1.4-345"
    assert page.locator("#oSteps .step.done").count() == 7
    assert page.text_content("#oSteps .step:nth-child(3) .x") == "V1.4-200"      # INSTALLED FIRMWARE
    fits(page)
    shot(page, "7_one_time_done")
    page.click("#oNo")
    until(page, c, lambda: not page.is_visible("#onetime .box"))
    assert (tmp_path / "local app data" / "tinySA Updater" / "cache" / "zadig.ini").is_file()
    c.stop()


def test_one_time_update_waiting_and_cancel(browser, tmp_path, monkeypatch):
    from tinysa_updater import dfu
    tools = {n: (u, dfu.sha256(n.encode())) for n, (u, _h) in dfu.TOOLS.items()}
    monkeypatch.setattr(dfu, "TOOLS", tools)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    w = World(tmp_path, version="tinySA4_v1.4-200-gabc1234", sd_update=False)
    c, page = open_page(browser, w, tmp_path)
    c.tools_getter = lambda url, timeout=0: next(n for n, (u, _h) in tools.items() if u == url).encode()
    fake = FakeDfu(w, "tinySA4_v1.4-345-gf38c7d7")
    fake.in_update_mode = lambda: False               # the jog wheel step never happens
    c.dfu_runner = fake
    c.env.sleep = lambda s: time.sleep(0.05)
    c.connect("COM7")
    until(page, c, lambda: "TOO OLD" in page.text_content("#status"))
    c.update_target()
    c.start()
    page.wait_for_timeout(800)
    assert page.locator("#oSteps .hint .bl").all_text_contents() == ["TURN TINYSA OFF", "HOLD JOG WHEEL IN", "TURN ON"]
    assert page.locator("#oSteps .hint .bl.off").count() == 1 and page.locator("#oSteps .hint .bl.on").count() == 1
    fits(page)
    shot(page, "8_one_time_waiting")
    page.click("#oNo")
    until(page, c, lambda: "CANCELED" in page.text_content("#status"))
    assert not fake.flashed
    page.click("#oNo")                                  # now CLOSE
    until(page, c, lambda: not page.is_visible("#onetime .box"))
    c.stop()


def test_delete_selected(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    rows = page.locator("#rows tr")
    for i in (0, 1):
        rows.nth(i).click(position={"x": 300, "y": 13})              # 3 px above the middle of a 32 px row
    page.wait_for_timeout(100)
    assert page.text_content("#bDelete") == "DELETE"
    page.click("#bDelete")
    page.wait_for_selector("#delbox.show")
    assert page.text_content("#dTitle") == "DELETE 2 FILES?"
    fits(page)
    shot(page, "10_delete_confirm")
    page.click("#dNo")                                           # cancel deletes nothing
    page.wait_for_timeout(300)
    assert len(list(world.card.iterdir())) == 4
    page.click("#bDelete")
    page.click("#dYes")
    until(page, c, lambda: page.locator("#rows tr").count() == 2 and not c.busy)
    assert sorted(p.name for p in world.card.iterdir()) == ["SA_250412_211400.csv", "SA_250412_211500.bmp"]
    assert page.locator("#rows tr").count() == 2
    assert page.text_content("#bDelete") == "DELETE"
    fits(page)
    shot(page, "11_deleted")
    c.stop()


def test_reset_to_factory_defaults(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    page.click("#bReset")
    page.wait_for_selector("#resetbox.show")
    fits(page)
    shot(page, "12_reset_box")
    page.click("#rNo")                                           # cancel sends nothing
    page.wait_for_timeout(300)
    assert "recall defaults" not in world.sim.log
    page.click("#bReset")
    page.click("#rPresets")
    page.click("#rYes")
    until(page, c, lambda: not c.busy and world.sim.saved.get(4) == "defaults")
    assert world.sim.saved == {i: "defaults" for i in range(5)}
    assert len(list(world.card.iterdir())) == 4                  # files kept: that box was not ticked
    page.click("#bReset")
    page.click("#rFiles")
    page.click("#rYes")
    until(page, c, lambda: not c.busy and not list(world.card.iterdir()))
    assert page.text_content("#status") == ""
    assert list(world.card.iterdir()) == []
    assert world.sim.log.index("recall defaults") < world.sim.log.index("save 0")
    fits(page)
    shot(page, "13_reset_done")
    c.stop()


def test_light_mode_and_many_files(browser, world, tmp_path):
    for i in range(40):
        (world.card / f"SA_2504{i:02d}_120000.csv").write_bytes(b"x" * (i + 1) * 100)
    (world.card / ("L" * 28 + ".csv")).write_bytes(b"x")    # a 32-character name, the longest the tinySA keeps
    c, page = open_page(browser, world, tmp_path, scheme="light")
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 45)
    fits(page)                                                 # only the file list scrolls
    assert page.evaluate("document.getElementById('tbl').scrollHeight > document.getElementById('tbl').clientHeight")
    long_cell = page.locator("#rows td.name", has_text="L" * 28)
    assert long_cell.evaluate("e => e.scrollWidth <= e.clientWidth")    # the longest name is not cut off
    shot(page, "9_light_many_files")
    c.stop()


def test_set_clock_and_calibrate_touch(browser, world, tmp_path):
    from datetime import datetime
    c, page = open_page(browser, world, tmp_path)
    c.now = lambda: datetime(2026, 12, 5, 9, 7, 42)
    for b in ("#bClock", "#bTouch", "#bPresets"):                 # nothing to set before the tinySA is connected
        assert page.locator(b).is_disabled()
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    page.click("#bClock")
    until(page, c, lambda: page.is_visible("#clockbox .box"))
    assert page.text_content("#clkTime") == "09:07:42" and page.text_content("#clkDate") == "SAT 2026-12-05"
    assert page.text_content("#status") == ""
    assert world.sim.clock == (26, 12, 5, 9, 7, 42)
    fits(page)
    shot(page, "14_clock")
    page.click("#clkClose")
    until(page, c, lambda: not page.is_visible("#clockbox .box"))
    page.click("#bTouch")
    until(page, c, lambda: not c.busy and world.sim.touch_done)
    assert world.sim.touch_done and world.sim.config_saved == 1
    fits(page)
    shot(page, "14_touch")
    c.stop()


def test_presets_box_write_and_checks(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    c.presets_file = tmp_path / "presets.json"
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    page.click("#bPresets")
    page.wait_for_selector("#presetbox.show")
    assert page.locator("#pRows tr").count() == 5
    assert page.locator("#pRows tr").nth(4).locator("input").nth(0).input_value() == "2400 MHz"
    fits(page)
    shot(page, "15_presets_box")
    stop2 = page.locator("#pRows tr").nth(2).locator("input").nth(1)
    stop2.fill("100 MHz")                                         # below its start: refused, nothing sent
    page.click("#pYes")
    until(page, c, lambda: "PRESET 2: STOP MUST BE ABOVE START" in page.text_content("#pMsg"))
    assert page.locator("#presetbox.show").count() == 1
    assert "save 2" not in world.sim.log
    stop2.fill("174 MHz")
    page.locator("#pRows tr").nth(1).locator("input").nth(2).fill("3 kHz")
    page.click("#pYes")
    until(page, c, lambda: not c.busy and world.sim.log[-1] == "recall 0")
    assert page.locator("#presetbox.show").count() == 0
    assert world.sim.saved[1]["rbw"] == "3" and world.sim.saved[4]["lna"] == "on"
    assert world.sim.saved[0]["start"] == 100_000 and world.sim.saved[3]["stop"] == 470_000_000
    assert world.sim.log[-1] == "recall 0"                         # back on the startup preset
    page.click("#bPresets")                                         # the set written comes back next time
    page.wait_for_selector("#presetbox.show")
    assert page.locator("#pRows tr").nth(1).locator("input").nth(2).input_value() == "3 kHz"
    page.click("#pNo")
    world.sim.max_hz = 900_000_000                                  # Ultra mode off on the tinySA
    page.click("#bPresets")
    page.click("#pYes")
    until(page, c, lambda: page.text_content("#status") == "PRESET 4 STOP LIMITED TO 900 MHZ. TURN ON ULTRA MODE.")
    fits(page)
    shot(page, "16_presets_ultra_off")
    c.stop()


def test_ultra_mode_warning_and_turn_on(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    assert page.locator("#bUltra").is_disabled()                    # nothing to turn on before the tinySA is connected
    world.sim.max_hz = 900_000_000                                  # Ultra mode off on the tinySA
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    page.click("#bUltra")
    page.wait_for_selector("#ultrabox.show")
    assert page.locator("#uYes").is_disabled() and not page.locator("#uOk").is_checked()
    assert "LO LEAKAGE" in page.text_content("#ultrabox")
    fits(page)
    shot(page, "18_ultra_box")
    page.click("#uNo")                                              # cancel sends nothing
    assert page.locator("#ultrabox.show").count() == 0 and "ultra on" not in world.sim.log
    page.click("#bUltra")                                           # the box opens unticked again
    assert page.locator("#uYes").is_disabled() and not page.locator("#uOk").is_checked()
    page.click("#uOk")
    assert page.locator("#uYes").is_enabled()
    page.click("#uYes")
    until(page, c, lambda: not c.busy and world.sim.config_saved == 1)
    assert page.locator("#ultrabox.show").count() == 0
    assert world.sim.max_hz > 6_000_000_000 and world.sim.config_saved == 1
    fits(page)
    shot(page, "19_ultra_on")
    c.stop()


def test_licenses_window_and_project_link(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    opened = []
    c.open_project = lambda: opened.append(1)
    from tinysa_updater import licenses
    c.licenses = lambda: licenses.view("win32")                     # every row the Windows app lists
    until(page, c, lambda: page.text_content("#ver").startswith("TINYSA UPDATER 1.0"))
    page.click("#ver")
    page.wait_for_timeout(300)
    assert opened == [1]
    page.click("#licLink")
    page.wait_for_selector("#licbox.show")
    rows = page.locator("#licRows tr")
    assert rows.count() >= 12
    assert rows.nth(0).get_attribute("aria-selected") == "true"
    assert "Copyright © 2026 David Fisk and contributors" in page.text_content("#licText")
    assert "GNU GENERAL PUBLIC LICENSE" in page.text_content("#licText")
    fits(page)
    shot(page, "17_licenses")
    page.locator("#licRows tr", has_text="Zadig").click()
    assert page.text_content("#licText").startswith("Zadig 2.9")
    for i in range(rows.count()):                                   # every part has its text
        rows.nth(i).click()
        assert "MISSING" not in page.text_content("#licText")
    page.click("#licClose")
    assert page.locator("#licbox.show").count() == 0
    c.stop()


# ---- 1.0.12: BACKUP, RESTORE, update mode and a transfer that is unplugged -----------------------

def backup_page(browser, world, tmp_path, monkeypatch):
    from test_backup_e2e import FakeBackupDfu

    from tinysa_updater import dfu
    tools = {n: (u, dfu.sha256(n.encode())) for n, (u, _h) in dfu.TOOLS.items()}
    monkeypatch.setattr(dfu, "TOOLS", tools)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    c, page = open_page(browser, world, tmp_path)
    c.tools_getter = lambda url, timeout=0: next(n for n, (u, _h) in tools.items() if u == url).encode()
    fake = FakeBackupDfu(world)
    c.dfu_runner = fake
    c.env.sleep = lambda s: time.sleep(0.02)
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    return c, page, fake


def box_size(page):
    return page.eval_on_selector("#onetime .box", "e => [Math.round(e.offsetWidth), Math.round(e.offsetHeight)]")


def test_backup_box_unplugged_and_done(browser, world, tmp_path, monkeypatch):
    c, page, fake = backup_page(browser, world, tmp_path, monkeypatch)
    page.click("#bBackup")
    page.wait_for_selector("#onetime.show")
    assert page.text_content("#oTitle") == "BACK UP TINYSA?"
    assert page.locator("#oButtons button").all_text_contents() == ["CANCEL", "RESTORE", "BACKUP"]
    assert page.text_content("#oSteps .step:first-child") == "✓INSTALLED FIRMWAREV1.4-300"
    size = box_size(page)
    fits(page)
    shot(page, "29_backup_box")
    page.click("#oNo")
    until(page, c, lambda: not page.is_visible("#onetime .box"))
    page.click("#bUpdate")                                     # every checklist box is one size
    page.wait_for_selector("#onetime.show")
    assert box_size(page) == size == [500, size[1]]
    page.click("#oNo")
    until(page, c, lambda: not page.is_visible("#onetime .box"))

    fake.upload_results, fake.hold = [(74, 1000, True)], True
    page.click("#bBackup")
    page.click("#oGo")
    until(page, c, lambda: page.locator("#oSteps .step .rt").count() == 1, limit=20)
    assert page.text_content("#oSteps .step:nth-child(4) .x") == "↻45%"
    assert page.locator("#oSteps .hint .bl.off").all_text_contents() == ["KEEP PLUGGED IN"]
    assert page.locator("#oButtons button").all_text_contents() == ["CANCEL"]
    fits(page)
    shot(page, "31_backup_unplugged")
    fake.hold = False
    until(page, c, lambda: not c.busy and page.locator("#oSteps .step.done").count() == 7, limit=20)
    assert page.text_content("#oSteps .step:nth-child(4) .x") == "V1.4-300"
    assert page.locator("#oSteps .hint .bl.on").all_text_contents() == ["CONNECTED"]
    assert page.text_content("#status") == ""
    fits(page)
    shot(page, "21_backup_done")
    page.click("#oNo")
    until(page, c, lambda: not page.is_visible("#onetime .box"))
    c.stop()


def test_restore_box_and_a_failed_restore(browser, world, tmp_path, monkeypatch):
    from test_backup_e2e import make_backup
    c, page, fake = backup_page(browser, world, tmp_path, monkeypatch)
    p = make_backup(tmp_path / "picked")
    c.pick_backup = lambda: p
    page.click("#bBackup")
    page.click("#oOther")                                      # RESTORE: pick a backup
    until(page, c, lambda: page.text_content("#oTitle") == "RESTORE BACKUP?")
    assert page.locator("#oButtons button").all_text_contents() == ["OTHER FILE", "CANCEL", "RESTORE"]
    assert page.text_content("#oSteps .step:first-child") == "✓BACKUP FILEV1.4-300"
    fits(page)
    shot(page, "26_restore_box")
    fake.flash_results = [(1, False)]
    page.click("#oGo")
    until(page, c, lambda: not c.busy and page.locator("#oSteps .step.fail").count() == 1, limit=20)
    assert page.text_content("#oSteps .step.fail") == "✕RESTORE↻55%"
    assert page.locator("#oSteps .hint .bl.on").all_text_contents() == ["KEEP PLUGGED IN"]
    assert page.locator("#status.err").count() == 1
    fits(page)
    shot(page, "32_restore_failed")
    c.stop()


def test_update_mode_header(browser, world, tmp_path, monkeypatch):
    c, page, fake = backup_page(browser, world, tmp_path, monkeypatch)
    with c.lock:
        c.session.close()
        c.session, c.files = None, []
    world.sim.in_dfu = True
    c._dfu_seen = 0
    c.tick()
    until(page, c, lambda: page.text_content("#conn") == "UPDATE MODE")
    assert "dfu" in page.get_attribute("#dot", "class")
    assert page.locator("#bUpdate").is_enabled() and page.locator("#bBackup").is_enabled()
    for b in ("#bClock", "#bTouch", "#bPresets", "#bUltra", "#bReset"):
        assert page.locator(b).is_disabled()
    assert page.text_content("#status") == ""
    fits(page)
    shot(page, "25_update_mode")
    c.stop()


def test_install_copy_unplugged_then_back(browser, world, tmp_path):
    from tinysa_updater import jobs
    drive = tmp_path / "drive"
    world.wait_for_drive = lambda before, timeout: (drive.mkdir(exist_ok=True), str(drive) + "/")[1]
    c, page = open_page(browser, world, tmp_path)
    c.env.sleep = lambda s: time.sleep(0.02)
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    real, calls = jobs._write_verified, []

    def write(path, data, progress=None):
        calls.append(1)
        if len(calls) == 1:
            progress(len(data) // 2, len(data))
            drive.rmdir()
            world.unplugged = True
            raise jobs.JobError("Can't write to the SD card.")
        real(path, data, progress)
        (world.card / path.name).write_bytes(path.read_bytes())
    jobs._write_verified = write
    try:
        page.click("#bUpdate")
        page.click("#oGo")
        until(page, c, lambda: page.locator("#oSteps .step .rt").count() == 1, limit=20)
        assert page.text_content("#oSteps .step:nth-child(4)") == "●COPY TO SD CARD↻50%"
        assert page.locator("#oSteps .hint .bl.off").all_text_contents() == ["KEEP PLUGGED IN"]
        fits(page)
        shot(page, "33_install_unplugged")
        world.unplugged = False
        until(page, c, lambda: not c.busy and page.locator("#oSteps .step.done").count() == 7, limit=30)
    finally:
        jobs._write_verified = real
    assert page.text_content("#installed") == "v1.4-345" and len(calls) == 2
    c.stop()
